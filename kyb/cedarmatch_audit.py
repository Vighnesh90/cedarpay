"""Validate CedarMatch's frozen v0.3 panel offline against the production evidence gate."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from kyb.agents import Agent1Field, cedarmatch_contract
from kyb.cedarmatch import PASS_STATES, grounded_excerpt, route_field
from kyb.core import ROOT, compare, ingest
from kyb.phase1_eval import MODELS

PANEL = ROOT / "data" / "evaluations" / "cedarmatch-ambiguous-v0.3.json"
FIELDS = {"business_name": "legal_name", "registered_business_address": "address"}


def audit(*, reserved=False, snapshot_dir=None):
    raw = PANEL.read_bytes()
    panel = json.loads(raw)
    if panel["dataset_version"] != "cedarpay-cedarmatch-ambiguous-v0.3.0":
        raise ValueError("CedarMatch requires the approved v0.3 dataset.")
    cases = panel["cases"]
    if len(cases) != 24 or len({row["case_id"] for row in cases}) != 24:
        raise ValueError("The supplied panel must contain 24 distinct cases.")
    expected_grid = Counter({(field, outcome): 6 for field in FIELDS for outcome in ("match", "mismatch")})
    if Counter((row["field"], row["expected_outcome"]) for row in cases) != expected_grid:
        raise ValueError("The supplied field and label balance has changed.")
    development = [row for row in cases if row["split"] == "model_comparison"]
    holdout = [row for row in cases if row["split"] == "holdout"]
    if len(development) != 18 or len(holdout) != 6 or (
        {row["source_company_group"] for row in development} & {row["source_company_group"] for row in holdout}
    ):
        raise ValueError("The supplied comparison and holdout split has changed.")

    rows = []
    for case in holdout if reserved else development:
        field = FIELDS[case["field"]]
        observed, submitted, excerpt = (case[key] for key in ("document_value", "merchant_submitted_value", "supporting_evidence"))
        provenance = case["provenance"]
        source = panel["sources"].get(provenance.get("source_id"))
        verified_excerpt = None
        if source is None:
            support_error = "Authored excerpt has no source document and captured CedarLens citation."
        else:
            snapshot = Path(source["snapshot"])
            snapshot = snapshot_dir / snapshot.name if snapshot_dir else PANEL.parent / snapshot
            try:
                contents = snapshot.read_bytes()
            except FileNotFoundError:
                support_error = "The pinned source snapshot is unavailable. Retrieve the exact snapshot to check its page."
            else:
                if hashlib.sha256(contents).hexdigest() != source["snapshot_sha256"]:
                    raise ValueError(f"The source fingerprint differs for {case['case_id']}.")
                document = ingest(snapshot.name, contents)
                page = provenance["snapshot_page"]
                item = Agent1Field(name=field, value=observed, normalized=None, certainty="readable", alternatives=[],
                                   translation=None, evidence={"page": page, "snippet": excerpt})
                verified_excerpt = grounded_excerpt(item, document)
                support_error = (None if verified_excerpt else
                                 "The frozen page cannot corroborate the complete extracted field through the application evidence gate.")
        authored_route, _ = route_field(field, observed, submitted, excerpt)
        live_route, reason = route_field(field, observed, submitted, verified_excerpt)
        rows.append({"case_id": case["case_id"], "field": field, "expected": case["expected_outcome"],
                     "python": "match" if compare(field, observed, submitted) in PASS_STATES else "mismatch",
                     "route_with_authored_excerpt": authored_route, "grounded_route": live_route,
                     "routing_reason": reason, "evidence_gap": support_error})

    correct = sum(row["python"] == row["expected"] for row in rows)
    if reserved:
        from kyb.cedarmatch_golden import BUNDLE, load_bundle, verify_holdout

        bundle, _ = load_bundle(BUNDLE)
        reservation = verify_holdout(bundle["golden-development"], BUNDLE)
        if [row["case_id"] for row in rows] != reservation["case_ids"]:
            raise ValueError("The audit is not using the six frozen holdout cases.")
        contract = cedarmatch_contract()
        development_results = json.loads((BUNDLE / "development-results.json").read_text())
        if contract != development_results["request_contract"]:
            raise ValueError("The holdout prompt or schema differs from the development run.")
        return {
            "status": "blocked_by_evidence" if any(row["evidence_gap"] for row in rows) else "evidence_validated",
            "dataset_version": panel["dataset_version"],
            "holdout": reservation,
            "selected_configuration": {"model": "gpt-6-luna", "reasoning": "medium"},
            "prompt_version": contract["prompt_version"],
            "case_count": len(rows),
            "evidence_passes": sum(row["evidence_gap"] is None for row in rows),
            "python_baseline": {
                "correct": correct, "total": len(rows), "accuracy": correct / len(rows),
                "false_accepts": sum(row["python"] == "match" and row["expected"] == "mismatch" for row in rows),
                "false_rejects": sum(row["python"] == "mismatch" and row["expected"] == "match" for row in rows),
            },
            "model_results": None, "api_requests": 0, "api_cost_usd": 0.0,
            "rows": rows,
        }
    return {"status": "blocked" if any(row["evidence_gap"] for row in rows) else "validated",
            "dataset_version": panel["dataset_version"], "dataset_sha256": hashlib.sha256(raw).hexdigest(),
            "request_contract": cedarmatch_contract(),
            "planned_configurations": [{"model": model, "reasoning_effort": effort}
                                       for model, (_, efforts) in MODELS.items() for effort in efforts],
            "candidate_cases": len(rows), "reserved_holdout": len(holdout),
            "python_correct": correct, "python_accuracy": correct / len(rows),
            "authored_routes": dict(Counter(row["route_with_authored_excerpt"] for row in rows)),
            "grounded_routes": dict(Counter(row["grounded_route"] for row in rows)),
            "api_requests": 0, "api_cost_usd": 0.0, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--holdout", action="store_true", help="Audit the six reserved cases without inference.")
    parser.add_argument("--snapshot-dir", type=Path, help="Directory containing the original digest-verified source files.")
    args = parser.parse_args()
    print(json.dumps(audit(reserved=args.holdout, snapshot_dir=args.snapshot_dir), indent=2))
