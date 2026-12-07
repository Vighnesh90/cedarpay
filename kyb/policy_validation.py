"""Deterministic policy checks displayed in Evaluation Lab, with no provider calls."""

from functools import lru_cache

from kyb.agents import AddressVerification, SemanticMatching, StageResult, identify_document, validation_input
from kyb.cedarmatch import run_hybrid
from kyb.core import decision, ingest, policy_reference_date, read_json
from kyb.demo.execution import archived_run, validation_report
from kyb.demo_replay import restore_stages
from kyb.submission_validation import load_panel, specimen_pdf


@lru_cache(maxsize=1)
def decision_rule_validation():
    panel = load_panel(historical=True)
    policy = {**read_json("policies"), "reference_date": panel["reference_date"]}
    archive = validation_report()
    results = []

    def inputs(case_id):
        case = panel["cases"][case_id]
        run = archived_run(archive, "validation", case_id)
        profile = case["profile"].copy()
        document = ingest(profile["file"], case["source"])
        return profile, document, restore_stages(run["stages"]), run["address"]

    def check(label, expected, profile, document, stages, address):
        actual, reason = decision(policy, profile, document, stages, address)
        results.append({"case": label, "expected": expected, "observed": actual, "reason": reason})

    def match(profile, document, stages, lookup=None, semantic=None):
        context = validation_input(policy, profile, stages["extraction"].output, document, lookup)

        def respond(_):
            if not semantic:
                raise AssertionError("Unexpected model comparison in a deterministic policy fixture.")
            return StageResult(output=SemanticMatching(fields=[{
                "field": semantic, "outcome": "Match", "explanation": "The approved evidence shows equivalent wording.",
                "failure_reason": None,
            }]))

        stages["validation"] = run_hybrid(context, document, policy_reference_date(policy), respond)

    check("Eligible document, LOW risk and matching evidence", "verified", *inputs("CP-V201"))
    check("Grounded reordered address comparison", "verified", *inputs("CP-V203"))
    check("Expired document", "resubmit", *inputs("CP-V207"))
    check("HIGH visual risk requests replacement", "resubmit", *inputs("CP-V206"))

    profile, document, stages, address = inputs("CP-V206")
    stages.pop("extraction")
    profile["country"] = "CA"
    check("HIGH risk takes precedence over missing analysis and jurisdiction", "resubmit", profile, document, stages, address)

    for risk, label in (("UNABLE_TO_ASSESS", "Inconclusive visual risk"), (None, "Unavailable visual assessment")):
        profile, document, stages, address = inputs("CP-V201")
        if risk:
            stages["cedar_guard"].output.visual_tampering.risk_level = risk
        else:
            stages.pop("cedar_guard")
        check(label, "review", profile, document, stages, address)

    for kind, heading, expiry, label in (
        ("other", "Retail purchase receipt", None, "Ineligible document precedes missing expiry"),
        ("registration_certificate", "Registration certificate", None, "Required expiry is missing"),
    ):
        profile, _, stages, address = inputs("CP-V201")
        case = panel["cases"]["CP-V201"]
        doc = ingest("offline-policy-fixture.pdf", specimen_pdf({
            **case, "specimen": {**case["specimen"], "heading": heading, "expiry_date": expiry},
        }))
        reading = stages["extraction"].output
        reading.document_kind, reading.document_heading = kind, heading
        reading.heading_evidence.snippet = heading
        for citation in reading.classification_evidence:
            citation.snippet = heading
        next(field for field in reading.fields if field.name == "expiry_date").value = None
        stages["identification"] = identify_document(policy, profile, doc, reading)
        expected = "resubmit" if kind == "other" else "more_evidence"
        check(label, expected, profile, doc, stages, address)

    profile, document, stages, address = inputs("CP-V201")
    extraction = stages["extraction"].output
    field = next(field for field in extraction.fields if field.name == "address")
    field.value, field.certainty, field.evidence = None, "unreadable", None
    check("Unreadable address cannot authorize public lookup", "review", profile, document, stages, address)

    profile, document, stages, address = inputs("CP-V201")
    profile["address"] = f'999 {profile["address"].split(" ", 1)[1]}'
    match(profile, document, stages)
    check("Confirmed address mismatch", "more_evidence", profile, document, stages, address)

    profile, document, stages, address = inputs("CP-V201")
    profile["legal_name"] = profile["legal_name"].replace(" LLC", " L.L.C.")
    match(profile, document, stages, semantic="legal_name")
    check("Grounded business name wording confirmed equivalent", "verified", profile, document, stages, address)

    profile, document, stages, address = inputs("CP-V201")
    stages.pop("validation")
    check("Unavailable required analysis", "error", profile, document, stages, address)

    profile, document, stages, address = inputs("CP-V201")
    row = next(row for row in stages["validation"].output.fields if row.name == "registration_number")
    row.observed = "CS-00000"
    check("Unbound comparison prevents final approval", "review", profile, document, stages, address)

    check("Completed hosted search found no reliable address", "more_evidence", *inputs("CP-V205"))
    for label in ("Only poor-quality sources", "Credibility of sources is unclear", "Address type is ambiguous"):
        profile, document, stages, address = inputs("CP-V205")
        no_evidence = label.startswith("Only")
        if no_evidence:
            address = {**address, "discovery": {"status": "FOUND"},
                       "evidence": [{"quality": "LOW_QUALITY", "support": "supports"}]}
        else:
            address = {**address, "routing": "review", "status": "unavailable",
                       "discovery": {"status": "AMBIGUOUS" if "type" in label else "FOUND"},
                       "evidence": [{"quality": "UNKNOWN", "support": "inconclusive"}]}
            stages["address_verification"].output.status = "unavailable"
        stages["address_verification"].tool_result = address
        check(label, "more_evidence" if no_evidence else "review", profile, document, stages, address)

    profile, document, stages, address = inputs("CP-V205")
    accepted = {**address, "routing": "match", "status": "found", "trusted": True, "address": profile["address"]}
    lookup = StageResult(output=AddressVerification(status="found", address=profile["address"],
                                                    rationale="The independent source fixture supports the location."),
                         tool_result=accepted)
    stages["address_verification"] = lookup
    match(profile, document, stages, lookup)
    check("Credible matching lookup can continue to approval", "verified", profile, document, stages, accepted)
    check("Lookup receipt disagreement requires review", "review", profile, document, stages, {**accepted, "trusted": False})
    return results
