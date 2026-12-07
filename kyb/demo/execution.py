"""Read genuine receipts and observe live KYB execution without changing its policy or routes."""

import hashlib
import json
import logging
import os
import time
from datetime import datetime
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
from uuid import uuid4

from openai import OpenAI
from pydantic import ValidationError

from kyb.agents import estimate, investigate, redact, routing_settings, run_stage
from kyb.core import DECISION_ENGINE, apply_result, decision, policy_reference_date, read_json, record_event
from kyb.demo_replay import STAGE_TYPES, VALIDATION_RECEIPT, restore_stages
from kyb.evaluate import corpus_fingerprint, workflow_fingerprint
from kyb.submission_results import EVALUATIONS, load_report, locate_report
from kyb.submission_smoke import BudgetedResponses
from kyb.submission_validation import PANEL, PUBLIC_REFERENCE_CASE, load_panel, panel_policy
from kyb.demo.state import (LIVE, POLICY, PROFILES, RECORDED, SCENARIOS, VALIDATION, fixture_intake, now,
                            scenario_profile)

logger = logging.getLogger(__name__)
PUBLIC_REFERENCE_LIVE_BLOCKER = (
    "Use Recorded Execution for the Columbia Sportswear benchmark. The archived lookup used an "
    "evaluation-only registry rule."
)

STAGE_ORDER = ("extraction", "cedar_guard", "identification", "address_verification", "validation", "decision")
STAGE_TITLES = {
    "extraction": "CedarLens",
    "cedar_guard": "CedarGuard",
    "identification": "Eligibility",
    "address_verification": "CedarLocate",
    "validation": "CedarMatch",
    "decision": DECISION_ENGINE,
}



@lru_cache(maxsize=3)
def smoke_report(panel):
    """Bind archived decisions to the corpus hash formed at evaluation time."""
    path = EVALUATIONS / "submission-smoke" / f"{panel}.json"
    try:
        contents = path.read_bytes()
        report = json.loads(contents)
        provider_scenarios = read_json("provider_scenarios")
        source_records = {}
        for row in report["rows"]:
            scenario_id = row["id"]
            source_records[scenario_id] = {
                "document_sha256": row["document_sha256"],
                "profile": scenario_profile(scenario_id) if panel == "semantic" else PROFILES[scenario_id],
                "label": row["expected"],
                "provider_scenario": provider_scenarios.get(scenario_id),
            }
        policy = {**read_json("policies_v2_1"), "reference_date": report["reference_date"]}
        if corpus_fingerprint(policy, source_records) != report["corpus_sha256"]:
            return None
        return report, hashlib.sha256(contents).hexdigest()
    except (OSError, ValueError, TypeError, KeyError):
        return None


@lru_cache(maxsize=2)
def validation_report(*, followup=False):
    """Check the revision's recorded inputs against the frozen manifest and corpus digest."""
    try:
        source = PANEL / "live-2026-12-07-hosted-followup.json" if followup else VALIDATION_RECEIPT
        contents = source.read_bytes()
        report = json.loads(contents)
        panel = load_panel(historical=True)
        if report["dataset"] != {"version": panel["version"], "sha256": panel["sha256"]}:
            return None
        records = {}
        for row in report["rows"]:
            rid = row["id"]
            case = panel["cases"][rid]
            expected_digest = hashlib.sha256(case["source"]).hexdigest()
            if row["document_sha256"] != expected_digest:
                return None
            records[rid] = {"document_sha256": expected_digest, "profile": case["profile"],
                            "label": case["label"], "address_mode": case["address_mode"], "policy": case["policy"],
                            "provider_scenario": None}
        policy = {**read_json("policies_v2_1"), "reference_date": report["reference_date"]}
        if corpus_fingerprint(policy, records) != report["corpus_sha256"]:
            return None
        return report, hashlib.sha256(contents).hexdigest()
    except (OSError, ValueError, TypeError, KeyError):
        return None


def archived_run(report_info, panel, scenario_id):
    if not report_info:
        return None
    report, digest = report_info
    row = next((row for row in report["rows"] if row["id"] == scenario_id), None)
    if not row or row["actual"] not in {"verified", "review", "more_evidence", "resubmit", "rejected", "error"}:
        return None
    stages = {key: validate_recorded_stage(key, value) for key, value in as_mapping(row.get("stages")).items()
              if key in STAGE_TYPES}
    return {**row, "stages": stages, "mode": RECORDED, "id": f"{panel}/{scenario_id}/{digest[:10]}",
            "timestamp": report["timestamp"], "policy_version": row.get("policy_version", report["policy_version"]),
            "workflow_sha256": report["workflow_sha256"], "address_mode": report["address_mode"],
            "models": report["models"], "reasoning": report["reasoning"]}


def recorded_run(scenario_id, intake):
    panel = SCENARIOS[scenario_id].panel
    if not panel or not intake.same_evidence(fixture_intake(scenario_id)):
        return None
    info = validation_report() if panel == VALIDATION else smoke_report(panel)
    run = archived_run(info, panel, scenario_id)
    return run if run and intake.source_hash == run["document_sha256"] else None


def public_reference_run(*, followup=False):
    panel = f"{VALIDATION}-hosted-follow-up" if followup else VALIDATION
    return archived_run(validation_report(followup=followup), panel, PUBLIC_REFERENCE_CASE)


def validate_recorded_stage(key, raw):
    stage = as_mapping(raw)
    if stage.get("output") is None:
        return stage
    try:
        STAGE_TYPES[key].model_validate(stage["output"], strict=True)
    except ValidationError:
        return {**stage, "output": None, "error": "The archived output does not match the stage contract."}
    return stage


def recheck_recorded_policy(case, run, policy):
    """Run today's sandbox decision policy over the original bound evidence, with no inference."""
    if (run["document_sha256"] != case.intake.source_hash
            or not case.intake.same_evidence(fixture_intake(case.scenario_id))
            or as_mapping(run["stages"].get("decision", {}).get("output")).get("disposition") != run["actual"]):
        return "review", "The archived decision could not be bound to the current submission.", {}
    typed = restore_stages(run["stages"])
    outcome, reason = decision(policy, case.intake.profile, case.intake.document, typed, run["address"])
    return outcome, reason, typed


def apply_recording(case, run):
    case.execution = RECORDED
    case.run = run
    if run is None:
        case.record["outcome"] = "review"
        record_event(case.record, "Risk Operations", "Routed to review without an applicable recording")
        return
    outcome = run["actual"]
    case.resolved = now()
    record_event(case.record, RECORDED, f"Opened {run['id']} · {outcome}")
    policy = POLICY
    if case.scenario_id == PUBLIC_REFERENCE_CASE:
        policy = panel_policy(PUBLIC_REFERENCE_CASE, policy_reference_date(POLICY).isoformat())
    try:
        current, reason, stages = recheck_recorded_policy(case, run, policy)
        if current == "verified" and policy is not POLICY:
            # An evaluation-only rule cannot authorize merchant payments.
            policy = POLICY
            current, reason, stages = recheck_recorded_policy(case, run, policy)
    except (ValidationError, KeyError, TypeError, ValueError):
        current, reason, stages = "review", "The archived evidence could not be evaluated under current policy.", {}
    case.run = {**run, "replay_policy": {"outcome": current, "reason": reason, "policy_version": policy["version"],
                                       "workflow_sha256": workflow_fingerprint()}}
    if current == "verified" and outcome != "verified":
        case.record["outcome"] = outcome
        record_event(case.record, DECISION_ENGINE, "The archived submission has no original approval.")
        return
    apply_result(case.record, {"outcome": current, "reason": reason, "stages": stages}, policy)


def live_blocker(scenario_id=None):
    if scenario_id == PUBLIC_REFERENCE_CASE:
        return PUBLIC_REFERENCE_LIVE_BLOCKER
    models, _ = routing_settings()
    if os.getenv("CEDARPAY_DEMO_LIVE") != "1":
        return "Enable live demo submissions with CEDARPAY_DEMO_LIVE=1 when starting the server."
    if not os.getenv("OPENAI_API_KEY", "").strip():
        return "Set OPENAI_API_KEY in the demo server environment."
    if any(estimate(model, {"input": 0, "cached": 0, "output": 0}) is None for model in models.values()):
        return "A configured model has no pricing entry for the demo budget check."
    return None


def live_ready():
    return live_blocker() is None


def stage_data(stage):
    return {"output": redact(stage.output.model_dump(mode="json")) if stage.output is not None else None,
            "error": stage.error, "exchanges": stage.exchanges, "latency_ms": stage.latency_ms,
            "estimated_cost": stage.estimated_cost, "tool_result": redact(stage.tool_result)}


@dataclass
class LiveJob:
    started: float = field(default_factory=time.monotonic)
    created: datetime = field(default_factory=now)
    id: str = field(default_factory=lambda: f"live/{uuid4().hex[:12]}")
    queue: SimpleQueue = field(default_factory=SimpleQueue)

    def send(self, stage, state, data=None):
        self.queue.put({"stage": stage, "state": state, "data": data,
                        "at_ms": round(1000 * (time.monotonic() - self.started))})

    def elapsed(self):
        return time.monotonic() - self.started


def start_live(case):
    if case.scenario_id == PUBLIC_REFERENCE_CASE:
        raise ValueError(PUBLIC_REFERENCE_LIVE_BLOCKER)
    if not live_ready():
        raise ValueError("Live execution needs an enabled demo environment, a key and priced model routes.")
    if case.job or case.execution:
        raise ValueError("This submission already has an execution.")
    job = LiveJob()
    case.job = job
    case.execution = LIVE
    models, efforts = routing_settings()

    def observed_stage(name, *args, **kwargs):
        job.send(name, "started")
        try:
            return run_stage(name, *args, **kwargs)
        finally:
            job.send(name, "returned")

    def finding(name, result, reason=None):
        if result is None:
            job.send(name, "skipped", reason)
        else:
            job.send(name, "completed", stage_data(result))

    def worker():
        try:
            with OpenAI(timeout=30, max_retries=0) as sdk:
                client = BudgetedResponses(sdk)
                result = investigate(
                    case.intake.document, case.intake.profile, POLICY, models=models, efforts=efforts,
                    client=client, stage_runner=observed_stage, on_finding=finding,
                )
            job.send(None, "finished", (result, client.totals()))
        except Exception as error:
            # Avoid putting provider payloads or credentials into merchant-facing state.
            logger.warning("Live demo execution %s stopped (%s)", job.id, type(error).__name__)
            job.send(None, "failed")

    try:
        Thread(target=worker, name="cedarpay-verification", daemon=True).start()
    except RuntimeError:
        job.send(None, "failed")


def poll_live(case):
    """Apply queue events on Streamlit's session thread. Returns true on terminal state."""
    job = case.job
    if job is None:
        return False
    while True:
        try:
            event = job.queue.get_nowait()
        except Empty:
            return False
        if event["stage"]:
            case.events.append(event)
            continue
        if event["state"] == "finished":
            result, spend = event["data"]
        else:
            result = {"stages": {}, "outcome": "error", "reason": "The verification service stopped unexpectedly.",
                      "latency_ms": event["at_ms"], "estimated_cost": None, "policy_version": POLICY["version"]}
            spend = None
        apply_result(case.record, result, POLICY)
        findings = {name: stage_data(stage) for name, stage in result["stages"].items()}
        if event["state"] == "failed":
            findings = stages_for(case)
            for stage in {item["stage"] for item in case.events if item["state"] == "started"} - findings.keys():
                findings[stage] = {"output": None, "error": "Execution stopped before the stage produced a result."}
        case.run = {
            "id": job.id, "timestamp": job.created.isoformat(), "mode": LIVE, "actual": result["outcome"],
            "reason": result["reason"], "policy_version": result["policy_version"],
            "estimated_cost": result["estimated_cost"], "latency_ms": result["latency_ms"],
            "parallel_execution": result.get("parallel_execution"), "budget": spend,
            "workflow_sha256": workflow_fingerprint(), "address_mode": "Policy-gated Responses API web search",
            "stages": findings,
        }
        case.resolved = now()
        case.job = None
        return True


def as_mapping(value):
    return value if isinstance(value, dict) else {}


def stages_for(case):
    if case.run:
        return as_mapping(case.run.get("stages"))
    return {event["stage"]: event["data"] for event in case.events if event["state"] == "completed"}


def web_calls(exchanges):
    return [item for exchange in exchanges
            for item in (as_mapping(exchange.get("response")).get("output") or ())
            if as_mapping(item).get("type") == "web_search_call"]


@lru_cache(maxsize=1)
def benchmark_search():
    report = locate_report()
    route = report["recommendation"]
    configuration = next(config for config in report["configurations"]
                         if all(config[key] == route[key] for key in ("model", "reasoning")))
    raw = load_report(Path("cedarlocate-v1") / "2026-12-07-development-v1-raw.json")
    rows = {row["case_id"]: row for row in configuration["rows"]}
    return rows, raw["started_at"], report["manifest_sha256"], route
