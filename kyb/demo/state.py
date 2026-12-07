"""Shared intake and independent, versioned case records for the two workflows."""

import hashlib
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from kyb.core import ADDRESS_REPLACEMENT_REASONS, ROOT, Document, ingest, new_case, read_json, record_event
from kyb.submission_validation import PANEL, PUBLIC_REFERENCE_CASE, panel_manifest

BEFORE = "Before agent implementation"
AFTER = "After agent implementation"
WORKFLOWS = (BEFORE, AFTER)
RECORDED = "Recorded execution"
LIVE = "Live execution"
REVIEWER = "Alex Rivera"
POLICY = read_json("policies")
VALIDATION = "submission-validation-v2"
VALIDATION_CASES = {row["id"]: row for row in panel_manifest()["cases"] if row["id"] != PUBLIC_REFERENCE_CASE}
PROFILES = {profile["account_id"]: profile for profile in read_json("profiles")}
PROFILES.update({key: value["profile"] for key, value in VALIDATION_CASES.items()})
FIELDS = {
    "legal_name": "Legal business name",
    "registration_number": "Registration number",
    "address": "Registered business address",
    "expiry_date": "Document expiry date",
}
SOURCE_FIELDS = {**FIELDS, "issuing_authority": "Issuing authority", "issue_date": "Issue date"}
SGT = ZoneInfo("Asia/Singapore")
VERIFIED = {"verified", "human_verified"}
REPLACEABLE = {"resubmit", "more_evidence", "error"}
ADDRESS_EVIDENCE = "business_address"
DOCUMENT_EVIDENCE = "supporting_document"
REPLACEMENT_REASONS = {
    DOCUMENT_EVIDENCE: "Another document issue",
    ADDRESS_EVIDENCE: "Business address could not be established",
}

@dataclass(frozen=True)
class Scenario:
    name: str
    panel: str | None
    address: str | None = None
    language: str = "English"


SCENARIOS = {
    "CP-V202": Scenario("Spanish address evidence", VALIDATION, language="Spanish"),
    "CP-V203": Scenario("Reordered street address", VALIDATION),
    "CP-V205": Scenario("Missing street address", VALIDATION),
    "CP-V206": Scenario("Altered registration", VALIDATION),
    "CP-V207": Scenario("Expired document", VALIDATION),
    "CP-V201": Scenario("Matching US registration", VALIDATION),
    "CP-K121": Scenario("Missing address · demo registry", "hosted"),
    "CP-K102": Scenario("Reordered address · historical smoke", "semantic", "Lantern Avenue 410, Portland, OR 97205"),
    "CP-K103": Scenario("Spanish document · historical smoke", "scored", language="Spanish"),
    "CP-K104": Scenario("Conflicting registrations", "scored"),
    "CP-K111": Scenario("Expired document · historical smoke", "scored"),
    "CP-K123": Scenario("Address evidence unavailable", "scored"),
    "CP-K126": Scenario("Altered registration · historical smoke", "scored"),
    "CP-K129": Scenario("Unreadable image", "scored"),
    "CP-K106": Scenario("Unsupported document", None),
}


def scenario_profile(scenario_id):
    profile = PROFILES[scenario_id].copy()
    if scenario_id == "CP-V206":
        # Demo submission matches the visible altered certificate. Evaluation profiles stay frozen.
        profile["registration_number"] = "CS-75268"
    if override := SCENARIOS[scenario_id].address:
        profile["address"] = override
    return profile


def now():
    return datetime.now(timezone.utc)


def local_time(instant, *, date_only=False):
    if isinstance(instant, str):
        instant = datetime.fromisoformat(instant)
    return instant.astimezone(SGT).strftime("%d %b %Y" if date_only else "%d %b %Y, %H:%M:%S SGT")


def duration(seconds):
    if seconds is None:
        return "—"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes = int(seconds) // 60
    if minutes < 60:
        return f"{minutes}m {int(seconds) % 60}s"
    return f"{minutes // 60}h {minutes % 60}m"


@dataclass(frozen=True)
class Intake:
    profile: dict
    document: Document
    source_hash: str
    original_image: bytes | None = None
    original_mime: str | None = None

    def same_evidence(self, other):
        return self.profile == other.profile and self.source_hash == other.source_hash

    def with_details(self, values):
        return replace(self, profile={**self.profile, **validate_details(values)})

    def with_document(self, filename, data):
        return ingest_intake(self.profile, filename, data)


def ingest_intake(profile, filename, data):
    doc = ingest(filename, data)
    is_image = doc.mime != "application/pdf"
    mime = ("image/png" if data.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg") if is_image else doc.mime
    return Intake(profile.copy(), doc, hashlib.sha256(data).hexdigest(), data if is_image else None, mime)


def validate_details(values):
    fields = {name: values.get(name, "").strip() for name in FIELDS}
    if not all(fields.values()) or any(len(value) > 240 for value in fields.values()):
        raise ValueError("Enter all four business details, using no more than 240 characters per field.")
    try:
        fields["expiry_date"] = date.fromisoformat(fields["expiry_date"]).isoformat()
    except ValueError as exc:
        raise ValueError("Enter the document expiry as YYYY-MM-DD.") from exc
    return fields


@lru_cache(maxsize=len(SCENARIOS))
def fixture_intake(scenario_id):
    profile = scenario_profile(scenario_id)
    directory = PANEL / "documents" if scenario_id in VALIDATION_CASES else ROOT / "data" / "documents"
    data = (directory / profile["file"]).read_bytes()
    return ingest_intake(profile, profile["file"], data)


@dataclass
class Case:
    scenario_id: str
    workflow: str
    intake: Intake
    revision: int
    submitted: datetime = field(default_factory=now)
    record: dict = field(init=False)
    assignee: str | None = None
    reviewer_opened: datetime | None = None
    reviewer_decided: datetime | None = None
    resolved: datetime | None = None
    checks: dict = field(default_factory=dict)
    reviews: list = field(default_factory=list)
    registry: dict | None = None
    execution: str | None = None
    run: dict | None = None
    events: list = field(default_factory=list)
    job: object | None = None

    def __post_init__(self):
        self.record = new_case(self.intake.profile, self.intake.document)
        self.record["history"][-1]["action"] = "Submitted business evidence"

    @property
    def id(self):
        track = "M" if self.workflow == BEFORE else "A"
        return f"{self.scenario_id}-{track}{self.revision:02d}"

    @property
    def outcome(self):
        return self.record["outcome"]

    @property
    def active(self):
        return self.outcome in VERIFIED

    @property
    def replacement_reason(self):
        if self.reviews and self.reviews[-1]["outcome"] == self.outcome == "resubmit":
            return self.reviews[-1].get("replacement_reason") or DOCUMENT_EVIDENCE
        decision = self.record.get("decision") or {}
        if decision.get("outcome") == self.outcome and decision.get("reason") in ADDRESS_REPLACEMENT_REASONS:
            return ADDRESS_EVIDENCE
        return DOCUMENT_EVIDENCE

    @property
    def verification_seconds(self):
        return self.run["latency_ms"] / 1000 if self.run and self.run.get("latency_ms") is not None else None

    @property
    def queue_age(self):
        if self.outcome in VERIFIED | REPLACEABLE | {"rejected"}:
            return None
        return max(0, (now() - self.submitted).total_seconds())

    def assign(self):
        if self.assignee is None:
            self.assignee = REVIEWER
            record_event(self.record, REVIEWER, "Assigned case to self")


@dataclass
class DemoSession:
    drafts: dict = field(default_factory=dict)
    documents: dict = field(default_factory=dict)
    cases: dict = field(default_factory=dict)
    editing: set = field(default_factory=set)
    pages: dict = field(default_factory=dict)

    def draft(self, scenario_id):
        if scenario_id not in self.drafts:
            self.drafts[scenario_id] = fixture_intake(scenario_id)
        return self.drafts[scenario_id]

    def latest(self, scenario_id, workflow):
        history = self.cases.get((scenario_id, workflow))
        return history[-1] if history else None

    def submit(self, scenario_id, workflow, *, intake=None):
        key = (scenario_id, workflow)
        history = self.cases.setdefault(key, [])
        if history and (key not in self.editing or history[-1].outcome not in REPLACEABLE):
            raise ValueError("This submission is already on file.")
        case = Case(scenario_id, workflow, intake or self.draft(scenario_id), len(history) + 1)
        history.append(case)
        if len(history) > 1:
            record_event(history[-2].record, "Merchant", f"Replacement received as {case.id}")
        self.editing.discard(key)
        return case

    def in_workflow(self, workflow):
        return [history[-1] for (scenario, mode), history in self.cases.items()
                if mode == workflow and scenario in SCENARIOS and history]

    def running_cases(self):
        return [case for history in self.cases.values() for case in history if case.job is not None]
