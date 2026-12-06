"""Score the existing CedarGuard outputs against the frozen text-removal subset."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from kyb.core import ROOT
from kyb.eval_shared import percentile, rank_comparable
from kyb.reconcile_costs import ranking_sensitivity


BUNDLE = ROOT / "data" / "evaluations" / "cedarguard-text-removal"
MANIFEST = ROOT / "data" / "phase2" / "manifest.json"
EXPECTED_CANDIDATES = {
    (model, effort)
    for model, efforts in {"gpt-6-luna": ("none", "low", "medium", "high"),
                           "gpt-6.1-terra": ("none", "low", "medium", "high"),
                           "gpt-6.2-sol": ("low", "medium", "high"),
                           "gpt-6.2-astra": ("low", "medium", "high", "xhigh", "max")}.items()
    for effort in efforts
}


def identity(row):
    return row["model"], row["reasoning"]


def methods(case):
    return (case["manipulation_type"] or "").split(", ")


def subset(manifest):
    development = {case["id"]: case for case in manifest["cases"] if case["split"] == "development"}
    selected = {
        case_id: case for case_id, case in development.items()
        if not case["manipulated"] or "text removal" in methods(case)
    }
    if len(development) != 100 or Counter(case["manipulated"] for case in selected.values()) != {True: 13, False: 50}:
        raise ValueError("The expected complete 13-removal / 50-unmanipulated development cut is missing.")
    return development, selected


def evidence_category(row, manipulated, match, false_claim, unknown_mask):
    if row["actual_risk"] == "LOW":
        return "no_removal"
    if row["actual_risk"] != "HIGH":
        return "unresolved_response"
    if manipulated:
        return "validated_removal" if match else "high_without_validated_removal"
    if false_claim:
        return "false_removal_claim"
    if unknown_mask:
        return "unresolved_mask"
    return "unrelated_high"


def metrics(rows, evidence):
    positives = [row for row in rows if row["text_removal"]]
    negatives = [row for row in rows if not row["text_removal"]]
    if evidence:
        true_positive = sum(row["evidence_outcome"] == "validated_removal" for row in positives)
        true_negative = sum(row["evidence_outcome"] in {"no_removal", "unrelated_high"} for row in negatives)
        false_positive = sum(row["evidence_outcome"] == "false_removal_claim" for row in negatives)
    else:
        true_positive = sum(row["verdict"] == "HIGH" for row in positives)
        true_negative = sum(row["verdict"] == "LOW" for row in negatives)
        false_positive = sum(row["verdict"] == "HIGH" for row in negatives)
    recall = true_positive / len(positives)
    specificity = true_negative / len(negatives)
    return {
        "correct": true_positive + true_negative, "total": len(rows), "positive_cases": len(positives),
        "negative_cases": len(negatives), "true_positives": true_positive, "true_negatives": true_negative,
        "false_positives": false_positive, "positive_cases_without_detection": len(positives) - true_positive,
        "unresolved_negatives": len(negatives) - true_negative - false_positive,
        "accuracy": (true_positive + true_negative) / len(rows), "recall": recall, "specificity": specificity,
        "false_positive_rate": false_positive / len(negatives), "balanced_accuracy": (recall + specificity) / 2,
    }


def verification_maps(workpaper, selected):
    sources = {row["case_id"]: row for row in workpaper["positive_review"]}
    if sources.keys() != {key for key, row in selected.items() if row["manipulated"]}:
        raise ValueError("The source review must cover every text-removal case.")
    matches, exceptions = {}, {}
    for case_id, review in sources.items():
        if review["source_sha256"] != selected[case_id]["sha256"]:
            raise ValueError(f"Review source does not match the frozen manifest: {case_id}.")
        cut_regions = {row["region"] for row in review["regions"] if row["is_text_removal"]}
        for finding in review["matched_findings"]:
            if finding["finding_number"] < 1 or not finding["regions"] or set(finding["regions"]) - cut_regions:
                raise ValueError(f"Matched evidence must identify an annotated removal region: {case_id}.")
            matches[(*identity(finding), case_id)] = finding
    for row in workpaper["negative_review"]:
        case_id = row["case_id"]
        if selected[case_id]["manipulated"]:
            raise ValueError(f"Negative evidence exception on a removal case: {case_id}.")
        for column, category in (("false_removal_findings", "false_removal_claim"),
                                 ("indeterminate_removal_findings", "unresolved_mask")):
            for finding in row[column]:
                key = (*identity(finding), case_id)
                if key in exceptions:
                    raise ValueError(f"Duplicate evidence interpretation: {key}.")
                exceptions[key] = category
    return matches, exceptions


def source_record(path):
    payload = path.read_bytes()
    return json.loads(payload), {"filename": path.name, "sha256": hashlib.sha256(payload).hexdigest()}


def broad_row(configuration):
    rates = configuration["accuracy"]
    hits = rates["manipulated"]["correct"]
    cleared = rates["unmanipulated"]["correct"]
    return {"rank": configuration["rank"], "overall_score": configuration["scores"]["overall"],
            "verdict_accuracy": (hits + cleared) / 100, "manipulated_high": hits, "unmanipulated_low": cleared}


def price_case(row, missing_attempts):
    if row["estimated_cost_usd"] is not None:
        if missing_attempts:
            raise ValueError(f'Cost estimate overlaps a fully priced case: {row["case_id"]}.')
        return row["estimated_cost_usd"], row["estimated_cost_usd"], "receipt"
    if not missing_attempts or any(item["estimate_usd"] is None for item in missing_attempts):
        raise ValueError(f'Missing historical reconciliation for {row["case_id"]}.')
    known = row.get("known_cost_usd")
    # A failed attempt without any price receipt contributes the existing estimate in full.
    scored = (known or 0) + sum(item["estimate_usd"] for item in missing_attempts)
    return scored, known, "includes_existing_estimate"


def evaluate_config(configuration, broad, selected, matches, exceptions, cost_ledger):
    model, reasoning = identity(configuration)
    rows = []
    for source in configuration["rows"]:
        case_id = source["case_id"]
        if case_id not in selected:
            continue
        key = (model, reasoning, case_id)
        case = selected[case_id]
        findings = ((source.get("output") or {}).get("visual_tampering") or {}).get("signals", [])
        match = matches.get(key)
        exception = exceptions.get(key)
        if (match or exception) and source["actual_risk"] != "HIGH":
            raise ValueError(f"Evidence adjudication points to a non-HIGH verdict: {key}.")
        if match and (match["finding_number"] > len(findings) or
                      findings[match["finding_number"] - 1]["page_number"] != 1):
            raise ValueError(f"Missing page-one finding for the reviewed evidence: {key}.")
        cost, known, basis = price_case(source, [row for row in cost_ledger if row["case_id"] == case_id])
        rows.append({
            "case_id": case_id, "model": model, "reasoning": reasoning, "text_removal": case["manipulated"],
            "verdict": source["actual_risk"], "response_outcome": source.get("evaluation_outcome"),
            "evidence_outcome": evidence_category(source, case["manipulated"], match,
                                                  exception == "false_removal_claim", exception == "unresolved_mask"),
            "matched_finding": match["finding_number"] if match else None,
            "matched_regions": ",".join(map(str, match["regions"])) if match else "",
            "error": source.get("error"), "service_failure": source.get("service_failure", False),
            "retries": source.get("retries", 0), "latency_ms": source["latency_ms"],
            "scored_cost_usd": cost, "receipt_backed_cost_usd": known, "cost_basis": basis,
            "legitimate_annotations": ",".join(case["legitimate_annotations"]),
        })
    elapsed = [row["latency_ms"] / 1000 for row in rows]
    return {
        "model": model, "reasoning": reasoning, "broad": broad_row(broad), "verdict": metrics(rows, False),
        "evidence": metrics(rows, True), "outcomes": dict(Counter(row["evidence_outcome"] for row in rows)),
        "measurements": {
            "attempted_documents": len(rows), "expected_documents": len(selected),
            "p50_seconds": percentile(elapsed, .5), "p90_seconds": percentile(elapsed, .9),
            "average_cost_usd": mean(row["scored_cost_usd"] for row in rows),
            "cases_with_estimated_cost": sum(row["cost_basis"] == "includes_existing_estimate" for row in rows),
        },
    }, rows


def analyze(original_path, astra_path, ranking_path, workpaper_path):
    legacy, legacy_source = source_record(original_path)
    astra, astra_source = source_record(astra_path)
    broad, broad_source = source_record(ranking_path)
    workpaper, adjudication_source = source_record(workpaper_path)
    manifest, manifest_source = source_record(MANIFEST)
    cohort, selected = subset(manifest)
    if (astra["status"] != "completed" or broad["source"]["sha256"] != astra_source["sha256"]
            or astra["incremental"]["prior_report"]["sha256"] != legacy_source["sha256"]
            or manifest_source["sha256"] != legacy["dataset"]["manifest_sha256"]
            or manifest_source["sha256"] != astra["dataset"]["manifest_sha256"]
            or manifest["archive_sha256"] != workpaper["archive_sha256"]):
        raise ValueError("Existing result, manifest or annotation evidence changed.")
    matches, exceptions = verification_maps(workpaper, selected)
    configurations = legacy["configurations"] + astra["incremental"]["new_configurations"]
    broad_lookup = {identity(config): config for config in broad["configurations"]}
    if (len(configurations) != 16 or {identity(c) for c in configurations} != EXPECTED_CANDIDATES
            or broad_lookup.keys() != EXPECTED_CANDIDATES):
        raise ValueError("All 16 previously evaluated configurations are required.")
    ledger = {identity(config): config["missing_attempts"] for config in broad["ledger"]}
    rows, results, subset_costs = [], [], []
    for configuration in configurations:
        model, reasoning = identity(configuration)
        if (len(configuration["rows"]) != len(cohort) or
                {row["case_id"] for row in configuration["rows"]} != cohort.keys()):
            raise ValueError(f"Incomplete or duplicate original comparison rows: {(model, reasoning)}.")
        existing_missing = [r for r in ledger.get((model, reasoning), []) if r["case_id"] in selected]
        result, samples = evaluate_config(configuration, broad_lookup[model, reasoning], selected, matches, exceptions,
                                          existing_missing)
        results.append(result)
        rows.extend(samples)
        if existing_missing:
            subset_costs.append({"model": model, "reasoning": reasoning, "missing_attempts": existing_missing,
                                 "known_usd": sum(r["receipt_backed_cost_usd"] or 0 for r in samples)})
    if (sum(row["verdict"] == "HIGH" and row["text_removal"] for row in rows)
            != workpaper["positive_high_responses_reviewed"]
            or sum(row["verdict"] == "HIGH" and not row["text_removal"] for row in rows)
            != workpaper["negative_high_responses_reviewed"]):
        raise ValueError("Archived outputs differ from the reviewed HIGH findings.")

    sensitivities = {}
    for mode in ("verdict", "evidence"):
        ranking_input = [{**r, "scores": {"accuracy": 100 * r[mode]["balanced_accuracy"]}} for r in results]
        for ranked in rank_comparable(ranking_input):
            ranked[mode].update(rank=ranked["rank"], scores=ranked["scores"])
        sensitivities[mode] = ranking_sensitivity(ranking_input, subset_costs)
    overlaps = {
        case_id: [label for label in methods(case) if label != "text removal"]
        for case_id, case in selected.items() if case["manipulated"]
    }
    return {
        "status": "complete_retrospective",
        "protocol_version": workpaper["protocol_version"],
        "sources": {"original_run": legacy_source, "astra_run": astra_source, "broad_ranking": broad_source,
                    "manifest": manifest_source, "evidence_review": adjudication_source},
        "cohort": {"development_cases": 100, "text_removal": 13, "unmanipulated": 50,
                   "unmanipulated_with_publisher_annotations": sum(bool(case["legitimate_annotations"])
                                                                   for case in selected.values() if not case["manipulated"]),
                   "excluded_other_manipulations": 37, "included_case_ids": sorted(selected),
                   "excluded_case_ids": sorted(cohort.keys() - selected.keys()), "holdout_cases_used": 0,
                   "overlapping_labels_by_case": overlaps,
                   "overlapping_label_counts": dict(Counter(item for labels in overlaps.values() for item in labels)),
                   "overlap_document_count": sum(bool(labels) for labels in overlaps.values()),
                   "retrospective": True, "document_type": "receipt"},
        "positive_case_summary": [
            {"case_id": case_id, "other_labels": labels,
             "high_verdicts": sum(row["verdict"] == "HIGH" for row in rows if row["case_id"] == case_id),
             "validated_removal_findings": sum(row["evidence_outcome"] == "validated_removal"
                                               for row in rows if row["case_id"] == case_id)}
            for case_id, labels in overlaps.items()
        ],
        "cost_sensitivity": sensitivities,
        "operating_conditions": {"legacy_workers": legacy["operating_conditions"]["workers"],
                                 "astra_workers": astra["operating_conditions"]["workers"],
                                 "legacy_case_window": legacy["operating_conditions"]["comparison_window_documents"],
                                 "astra_case_window": astra["operating_conditions"]["comparison_window_documents"]},
        "scoring": {"accuracy": .8, "latency": .1, "cost": .1, "p50": .75, "p90": .25,
                    "accuracy_component": "Balanced accuracy, normalized cost and latency within each leaderboard."},
        "configurations": sorted(results, key=lambda result: result["evidence"]["rank"]),
        "new_paid_api_calls": 0,
    }, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("astra", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report, rows = analyze(args.original, args.astra, BUNDLE.parent / "cedarguard-astra-extension-v1.json",
                           BUNDLE / "evidence-review.json")
    args.out.mkdir(parents=True, exist_ok=True)
    files = [args.out / name for name in ("results.json", "case-scores.csv")]
    if any(path.exists() for path in files):
        parser.error("Select a new output directory to preserve existing results.")
    with files[0].open("x") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    with files[1].open("x", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
