"""Validate CedarMatch's frozen v0.3 panel offline against the production evidence gate."""

import hashlib
import json
from collections import Counter

from kyb.agents import Agent1Field, cedarmatch_contract
from kyb.cedarmatch import PASS_STATES, grounded_excerpt, route_field
from kyb.core import ROOT, compare
from kyb.phase1_eval import DEFAULT_DATASET, MODELS, load_dataset

PANEL = ROOT / "data" / "evaluations" / "cedarmatch-ambiguous-v0.3.json"
FIELDS = {"business_name": "legal_name", "registered_business_address": "address"}


def audit():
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

    source_docs = load_dataset(DEFAULT_DATASET).documents
    rows = []
    for case in development:
        field = FIELDS[case["field"]]
        observed, submitted, excerpt = (case[key] for key in ("document_value", "merchant_submitted_value", "supporting_evidence"))
        provenance = case["provenance"]
        document = source_docs.get(provenance.get("source_id"))
        support_error = verified_excerpt = None
        if document is None:
            support_error = "Authored excerpt has no source document and captured CedarLens citation."
        else:
            page = provenance["snapshot_page"]
            item = Agent1Field(name=field, value=observed, normalized=None, certainty="readable", alternatives=[],
                               translation=None, evidence={"page": page, "snippet": excerpt})
            verified_excerpt = grounded_excerpt(item, document)
            if not verified_excerpt:
                support_error = "The frozen page cannot corroborate the complete extracted field through the application evidence gate."
        authored_route, _ = route_field(field, observed, submitted, excerpt)
        live_route, reason = route_field(field, observed, submitted, verified_excerpt)
        rows.append({"case_id": case["case_id"], "field": field, "expected": case["expected_outcome"],
                     "python": "match" if compare(field, observed, submitted) in PASS_STATES else "mismatch",
                     "route_with_authored_excerpt": authored_route, "grounded_route": live_route,
                     "routing_reason": reason, "evidence_gap": support_error})

    correct = sum(row["python"] == row["expected"] for row in rows)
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
    print(json.dumps(audit(), indent=2))
