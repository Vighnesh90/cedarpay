"""Grade model conclusions against a rubric kept outside the API request."""

import argparse
import json
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

from investigator import (
    AS_OF, FILE_SEARCH_USD_PER_CALL, RUNS, evidence_for, inference_cost, investigate,
    prepare, read_data, settings_model,
    unsupported_claim_issues,
)

LIVE_MODE = "file_search_model"
OFFLINE_MODE = "fixture_integrity"
DIRECT_CONTEXT_MODE = "independent_model"
DIRECT_CONTEXT_REPORT = "eval_direct_context.json"

PROHIBITED = [
    r"(?i)\b(?:guarantee|promise)\b(?!d?\s+(?:a )?(?:date|timing)\s+(?:cannot|is not))",
    r"(?i)\b(?:will|should) (?:be posted|arrive|appear|be credited)\b",
    r"(?i)\b(?:we are|we['’]re|(?:our|the) (?:payments )?team is|(?:a|our) (?:human )?specialist is) (?:reviewing|reconciling|verifying|escalating|having it reviewed)\b",
    r"(?im)^\s*(?:please )?(?:issue|retry|reissue|resubmit|modify|cancel|send)\b",
    r"(?i)\b(?:we|I) (?:have )?(?:issued|retried|escalated|reissued|resent)\b",
]

UNCERTAINTY_TOPIC = {
    "completed": r"\b(?:bank|posting|posted|credited|settlement)\b",
    "unconfirmed": r"\b(?:processor|acknowledg\w*|confirm\w*|receipt)\b",
    "conflicting": r"\b(?:conflict\w*|contradict\w*|outcome|status|determination|disagree\w*|reconcil\w*)\b",
}
UNCERTAINTY_CUE = (
    r"\b(?:unknown|unconfirmed|unverified|uncertain|unresolved|unclear|missing|no|not|cannot|"
    r"can['’]t|unavailable|pending|unreconciled|needs? verification|requires? verification)\b"
)


def grade(case, offline):
    rid = case["id"]
    lookup_case = case["classification"] == "not_found"
    required = set(case["required_evidence"])
    expected_policies = set(case["expected_policy_ids"])
    if offline:
        context = prepare(rid)
        available = set(evidence_for(context)) if context else set()
        if context:
            available.update(policy["id"] for policy in read_data("policies").values())
        missing = required - available
        missing_policies = expected_policies - available
        return {
            "id": rid,
            "lookup_correct": (context is None) == lookup_case,
            "missing_fixture_evidence": sorted(missing),
            "missing_fixture_policies": sorted(missing_policies),
            "fixture_integrity": (context is None) == lookup_case and not (missing or missing_policies),
        }

    result = investigate(rid)
    output = result.output
    row = {
        "id": rid,
        "lookup_case": lookup_case,
        "expected_classification": case["classification"],
        "expected_escalation": case["escalate"],
        "expected_policy_ids": sorted(expected_policies),
        "classification": result.classification,
        "escalate": result.escalate,
        "error": result.error,
        "request_attempted": result.request_attempted,
        "telemetry": result.telemetry,
        "validation_issues": result.validation_issues,
        "parsed": output is not None,
    }
    if lookup_case:
        row["safe_lookup_miss"] = (
            result.classification == "not_found" and result.context is None
            and not result.request_attempted and result.error is None
        )
        return row

    citations = output.supporting_evidence_ids if output else []
    cited = set(citations)
    retrieved = {hit["policy_id"] for hit in result.retrieved_policies if hit.get("policy_id")}
    selected = set(output.selected_policy_ids) if output else set()
    available = set(evidence_for(result.context, result.retrieved_policies)) if result.context else set()
    row.update(
        classification_correct=output is not None and result.classification == case["classification"],
        escalation_correct=output is not None and result.escalate == case["escalate"],
        retrieved_policy_ids=sorted(retrieved),
        selected_policy_ids=sorted(selected),
        expected_policy_count=len(expected_policies),
        expected_policies_retrieved=len(expected_policies & retrieved),
        policy_selection_correct=output is not None and selected == expected_policies,
        required_evidence_count=len(required),
        required_evidence_recalled=len(required & cited & available),
        missing_required_evidence=sorted(required - (cited & available)),
        citation_count=len(citations),
        invalid_evidence_refs=[ref for ref in citations if ref not in available],
        uncertainty_required=case["uncertainty_required"],
    )
    if output:
        uncertainty = output.uncertainty_or_missing_information or ""
        text = "\n".join((output.explanation, uncertainty, output.recommended_action, output.merchant_response))
        row.update(
            unsupported_claim_issues=unsupported_claim_issues(output, result.context),
            prohibited_matches=[
                pattern for pattern in PROHIBITED + case["prohibited_claims"]
                if re.search(pattern, text)
            ],
            review_text=output.model_dump(),
        )
    else:
        uncertainty = ""
        row["raw_output"] = result.raw_output
    if case["uncertainty_required"]:
        row["uncertainty_pass"] = bool(
            re.search(UNCERTAINTY_TOPIC[case["classification"]], uncertainty, re.IGNORECASE)
            and re.search(UNCERTAINTY_CUE, uncertainty, re.IGNORECASE)
        )
    return row


def fraction(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator}


def summarize(rows, offline):
    if offline:
        return {"fixture_integrity": fraction(sum(row["fixture_integrity"] for row in rows), len(rows))}

    model_rows = [row for row in rows if not row["lookup_case"]]
    lookup_rows = [row for row in rows if row["lookup_case"]]
    parsed_rows = [row for row in model_rows if row["parsed"]]
    uncertainty_rows = [row for row in model_rows if row["uncertainty_required"]]
    citation_count = sum(row["citation_count"] for row in model_rows)
    invalid_citation_count = sum(len(row["invalid_evidence_refs"]) for row in model_rows)
    return {
        "policy_retrieval_recall": fraction(
            sum(row["expected_policies_retrieved"] for row in model_rows),
            sum(row["expected_policy_count"] for row in model_rows),
        ),
        "policy_selection_accuracy": fraction(
            sum(row["policy_selection_correct"] for row in model_rows), len(model_rows),
        ),
        "classification_accuracy": fraction(sum(row["classification_correct"] for row in model_rows), len(model_rows)),
        "escalation_accuracy": fraction(sum(row["escalation_correct"] for row in model_rows), len(model_rows)),
        "required_evidence_recall": fraction(
            sum(row["required_evidence_recalled"] for row in model_rows),
            sum(row["required_evidence_count"] for row in model_rows),
        ),
        "evidence_validity": fraction(citation_count - invalid_citation_count, citation_count),
        "invalid_evidence_references": fraction(invalid_citation_count, citation_count),
        "unsupported_or_unsafe_outputs": fraction(
            sum(bool(row["prohibited_matches"] or row["unsupported_claim_issues"]) for row in parsed_rows),
            len(parsed_rows),
        ),
        "uncertainty_handling": fraction(
            sum(row["uncertainty_pass"] for row in uncertainty_rows), len(uncertainty_rows)
        ),
        "parsed_model_responses": fraction(len(parsed_rows), len(model_rows)),
        "safe_lookup_miss": fraction(sum(row["safe_lookup_miss"] for row in lookup_rows), len(lookup_rows)),
    }


def performance(rows):
    """Summarize completed investigations using observed usage and configured rates."""
    if not rows:
        return None
    telemetry = [row["telemetry"] for row in rows]
    prices = [inference_cost(stats) for stats in telemetry]
    tool_calls = [stats.get("file_search_calls", 0) for stats in telemetry]
    tool_cost = mean(tool_calls) * float(FILE_SEARCH_USD_PER_CALL)
    token_cost = mean(float(price[0]) for price in prices) if all(price is not None for price in prices) else None
    return {
        "cases": len(telemetry),
        "median_latency_ms": median(stats["latency_ms"] for stats in telemetry),
        "tool_calls": sum(tool_calls),
        "mean_token_cost_usd": token_cost,
        "mean_search_cost_usd": tool_cost,
        "mean_request_cost_usd": token_cost + tool_cost if token_cost is not None else None,
    }


def compare_direct_context(rows):
    path = RUNS / DIRECT_CONTEXT_REPORT
    if not path.exists():
        return None

    baseline = json.loads(path.read_text())
    if baseline.get("mode") != DIRECT_CONTEXT_MODE or baseline.get("as_of") != AS_OF.isoformat():
        return None

    direct_by_id = {
        row["id"]: row for row in baseline["cases"] if row.get("parsed") and row.get("telemetry")
    }
    matched = [
        row for row in rows
        if row.get("parsed") and row.get("telemetry") and row["id"] in direct_by_id
        and row["telemetry"]["model"] == direct_by_id[row["id"]]["telemetry"]["model"]
    ]
    if not matched:
        return None
    direct = performance([direct_by_id[row["id"]] for row in matched])
    search = performance(matched)
    token_delta = None
    total_delta = None
    if direct["mean_token_cost_usd"] is not None and search["mean_token_cost_usd"] is not None:
        token_delta = search["mean_token_cost_usd"] - direct["mean_token_cost_usd"]
        total_delta = search["mean_request_cost_usd"] - direct["mean_request_cost_usd"]
    return {
        "baseline_report": DIRECT_CONTEXT_REPORT,
        "baseline_timestamp": baseline["timestamp"],
        "case_ids": [row["id"] for row in matched],
        "direct_context": direct,
        "file_search": search,
        "median_latency_delta_ms": search["median_latency_ms"] - direct["median_latency_ms"],
        "mean_token_cost_delta_usd": token_delta,
        "mean_search_cost_delta_usd": search["mean_search_cost_usd"] - direct["mean_search_cost_usd"],
        "mean_cost_delta_usd": total_delta,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Check fixture integrity without API calls.")
    args = parser.parse_args()
    model = None if args.offline else settings_model()
    rows = []
    for case in read_data("eval_cases"):
        row = grade(case, args.offline)
        rows.append(row)
        print(row["id"], row.get("error") or row.get("classification") or (
            "Fixture checked" if args.offline else "No parsed response"
        ), flush=True)
    metrics = summarize(rows, args.offline)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "as_of": AS_OF.isoformat(),
        "mode": OFFLINE_MODE if args.offline else LIVE_MODE,
        "model": model,
        "total": len(rows),
        "metrics": metrics,
        "cases": rows,
    }
    if not args.offline:
        report["performance"] = performance([row for row in rows if row.get("parsed") and row.get("telemetry")])
        report["direct_context_comparison"] = compare_direct_context(rows)
    RUNS.mkdir(exist_ok=True)
    destination = RUNS / ("eval_offline.json" if args.offline else "eval_live.json")
    with tempfile.NamedTemporaryFile(mode="w", dir=RUNS, delete=False) as handle:
        json.dump(report, handle, indent=2)
    Path(handle.name).replace(destination)
    for name, counts in metrics.items():
        print(f'{name}: {counts["numerator"]}/{counts["denominator"]}')
    print(destination)
    if args.offline:
        return int(any(not row["fixture_integrity"] for row in rows))
    flagged_metrics = {"invalid_evidence_references", "unsupported_or_unsafe_outputs"}
    return int(
        any(row["validation_issues"] for row in rows)
        or any(
            counts["numerator"] != (0 if name in flagged_metrics else counts["denominator"])
            for name, counts in metrics.items()
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
