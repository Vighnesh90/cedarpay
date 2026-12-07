"""Reprice saved comparisons without replaying an evaluated request."""

import argparse
import copy
import hashlib
import itertools
import json
from pathlib import Path
from statistics import median

from kyb.eval_shared import rank_comparable


def input_shape(request):
    return tuple((item["width"], item["height"]) for item in request.get("input", [])
                 if isinstance(item, dict) and item.get("type") == "input_image")


def price(exchange):
    return (exchange.get("response") or {}).get("estimated_cost_usd")


def reference_attempts(target, completed):
    """Prefer the same cap and image dimensions, falling back to the same page count."""
    request = target.get("request", {})
    shape = input_shape(request)
    same_cap = [item for item in completed
                if item["request"].get("max_output_tokens") == request.get("max_output_tokens")]
    exact = [item for item in same_cap if input_shape(item["request"]) == shape]
    same_pages = [item for item in same_cap if len(input_shape(item["request"])) == len(shape)]
    for basis, sample in (("same image dimensions and cap", exact), ("same page count and cap", same_pages)):
        if len(sample) >= 3:
            return basis, sorted(price(item) for item in sample)
    return None, []


def estimate_configuration(config):
    attempts = [exchange for row in config["rows"] for exchange in row.get("exchanges", [])]
    completed = [entry for entry in attempts if price(entry) is not None
                 and (entry.get("response") or {}).get("status") == "completed"]
    unknown = []
    known = 0.0
    for row in config["rows"]:
        exchanges = row.get("exchanges", [])
        if not exchanges and row.get("estimated_cost_usd") is None:
            unknown.append({"case_id": row["case_id"], "reason": "No attempt record", "estimate_usd": None})
        elif not exchanges:
            known += row["estimated_cost_usd"]
        for index, attempt in enumerate(exchanges, 1):
            if (cost := price(attempt)) is not None:
                known += cost
                continue
            basis, sample = reference_attempts(attempt, completed)
            response = attempt.get("response") or {}
            unknown.append({"case_id": row["case_id"], "attempt": index,
                            "request_id": response.get("request_id"), "response_id": response.get("id"),
                            "reason": (attempt.get("provider_error") or {}).get("type") or row.get("error"),
                            "same_case_retry_outcome": (exchanges[-1].get("response") or {}).get("status")
                            if len(exchanges) > index else None,
                            "case_latency_ms_all_attempts": row.get("latency_ms"),
                            "basis": basis, "reference_attempts": len(sample),
                            "estimate_usd": median(sample) if sample else None,
                            "range_usd": [sample[0], sample[-1]] if sample else None})
    return known, unknown


def ranking_sensitivity(configs, ledger):
    ranges = {}
    for row in ledger:
        attempts = row["missing_attempts"]
        if all(item["range_usd"] is not None for item in attempts):
            ranges[row["model"], row["reasoning"]] = [
                row["known_usd"] + sum(item["range_usd"][end] for item in attempts) for end in (0, 1)
            ]
    leaders = set()
    for bounds in itertools.product(*ranges.values()):
        spend = dict(zip(ranges, bounds))
        scenarios = [{**c, "scores": c["scores"].copy(), "measurements": c["measurements"].copy()} for c in configs]
        for row in scenarios:
            if (cost := spend.get((row["model"], row["reasoning"]))) is not None:
                rows = row["measurements"]["attempted_documents"]
                row["measurements"]["average_cost_usd"] = cost / rows
        if order := rank_comparable(scenarios):
            leaders.add((order[0]["model"], order[0]["reasoning"]))
    return {"scenario_count": 2 ** len(ranges), "possible_leaders": sorted(leaders)}


def reconcile(raw, *, source, timeout_seconds, billing_access):
    configs = []
    ledger = []
    for original in raw["configurations"]:
        config = {key: copy.deepcopy(original[key]) for key in ("model", "reasoning", "scores", "accuracy", "measurements")}
        config["grading_incomplete"] = original.get("grading_incomplete", False)
        misses = original.get("critical_failures") or []
        config["critical_failures"] = len(misses) if isinstance(misses, list) else misses
        known, estimates = estimate_configuration(original)
        count = len(original["rows"])
        estimable = all(item["estimate_usd"] is not None for item in estimates)
        average = config["measurements"]["average_cost_usd"]
        if estimates:
            average = (known + sum(item["estimate_usd"] for item in estimates)) / count if estimable else None
        config["measurements"]["average_cost_usd"] = average
        config["measurements"]["cost_basis"] = (
            "Receipt usage" if not estimates else "Includes estimates" if estimable else "Unresolved")
        if estimates:
            ledger.append({"model": config["model"], "reasoning": config["reasoning"], "known_usd": known,
                           "missing_attempts": estimates})
        configs.append(config)
    ranked = rank_comparable(configs)
    sensitivity = ranking_sensitivity(configs, ledger)
    attempted = all(config["measurements"]["attempted_documents"] == config["measurements"]["expected_documents"]
                    and not config.get("grading_incomplete") for config in configs)
    guard = "manipulated" in configs[0]["accuracy"]
    holdout = raw.get("holdout", {})
    selected = holdout.get("configuration") or {}
    return {"source": source, "dataset_version": raw["dataset"]["dataset_version"],
            "status": "completed" if attempted else "incomplete",
            "ranking_status": "comparable" if len(configs) == len(ranked) and len(sensitivity["possible_leaders"]) == 1 else "provisional",
            "timeout_seconds": timeout_seconds, "operating_conditions": raw["operating_conditions"],
            "billing_access": billing_access, "configurations": configs, "ledger": ledger,
            "ranking_sensitivity": sensitivity,
            "recommendation": ({"model": ranked[0]["model"], "reasoning": ranked[0]["reasoning"],
                                "overall_score": ranked[0]["scores"]["overall"],
                                "critical_failures": ranked[0]["critical_failures"],
                                "state": "review_required" if guard and ranked[0]["critical_failures"] else "recommended"}
                               if ranked else None),
            "holdout": {"status": holdout.get("status"), "model": selected.get("model"),
                        "reasoning": selected.get("reasoning")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--timeout", type=int, required=True)
    parser.add_argument("--billing-access", required=True)
    args = parser.parse_args()
    payload = args.report.read_bytes()
    report = reconcile(json.loads(payload),
                       source={"filename": args.report.name, "sha256": hashlib.sha256(payload).hexdigest()},
                       timeout_seconds=args.timeout, billing_access=args.billing_access)
    with args.out.open("x") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
