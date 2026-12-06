"""Run the frozen CedarMatch development comparison or inspect its plan offline."""

import argparse
import fcntl
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import gettempdir
from types import SimpleNamespace

from kyb.agents import RATES, cedarmatch_contract, estimate
from kyb.cedarmatch_golden import BUNDLE, audit, audit_case, load_bundle, unique_records, verify_sources
from kyb.eval_shared import (
    UNUSABLE_OUTCOMES, aggregate_usage, percentile, performance, rank_comparable, reliability,
    run_evaluated_stage, stage_measurement,
)

CAP = 6_000
RETRY_CAP = 12_000
INPUT_ALLOWANCE = 4_000
TIMEOUT_SECONDS = 60


def freeze():
    offline = audit()
    saved = json.loads((BUNDLE / "offline-audit.json").read_text())
    if offline != saved:
        raise ValueError("Development inputs or routing differ from the reviewed audit.")
    historical = json.loads((BUNDLE.parent / "cedarmatch-v03-prompt-v1.1-offline.json").read_text())
    contract = cedarmatch_contract()
    if contract != historical["request_contract"]:
        raise ValueError("CedarMatch request contract differs from the approved version.")
    configurations = historical["planned_configurations"]
    if len(configurations) != 11 or any("astra" in row["model"] for row in configurations):
        raise ValueError("Expected the 11 approved non-Astra configurations.")
    eligible = sum(row["route"] == "ambiguous" for row in offline["cases"])
    allowance = sum(
        eligible * estimate(row["model"], {"input": 2 * INPUT_ALLOWANCE, "cached": 0, "output": CAP + RETRY_CAP})
        for row in configurations
    )
    return {
        "dataset_version": offline["dataset_version"], "bundle_sha256": offline["bundle_sha256"],
        "holdout": offline["holdout"], "python_baseline": offline["python_baseline"],
        "python_baseline_for_ai_eligible_cases": offline["python_baseline_for_ai_eligible_cases"],
        "request_contract": contract, "planned_configurations": configurations,
        "development_cases": len(offline["cases"]), "ai_eligible_cases": eligible,
        "initial_requests": eligible * len(configurations), "maximum_attempts": 2 * eligible * len(configurations),
        "caps": {"output": CAP, "retry_output": RETRY_CAP, "assumed_input_per_attempt": INPUT_ALLOWANCE},
        "timeout_seconds_per_attempt": TIMEOUT_SECONDS, "max_workers": 33,
        "estimated_spend_allowance_usd": round(allowance, 6),
        "rates_per_million_tokens": {row["model"]: RATES[row["model"]] for row in configurations},
    }, offline["cases"]


def response_cost(model, tokens):
    return estimate(model, tokens) if model and tokens else None


def evaluate(client, configuration, expected, case, source, document):
    result = None

    def invoke(payload):
        nonlocal result
        result = run_evaluated_stage(
            "validation", client, configuration["model"], payload, effort=configuration["reasoning_effort"],
            max_output_tokens=CAP, retry_max_output_tokens=RETRY_CAP,
        )
        return result

    routing, hybrid = audit_case(case, expected["expected"], source, document, invoke=invoke)
    if routing != expected:
        raise ValueError("Case routing or request payload changed during evaluation.")
    actual = hybrid.tool_result["outcome"]
    row = {**expected, "actual": actual, "correct": actual == expected["expected"],
           "decision": hybrid.tool_result["fields"][0], "workflow_latency_ms": hybrid.latency_ms}
    if result is None:
        return row
    return {
        **row, **stage_measurement(result), **aggregate_usage(result.exchanges, response_cost),
        "latency_ms": row["workflow_latency_ms"], "exchanges": result.exchanges,
        "timeouts": sum(
            (item.get("provider_error") or {}).get("type") == "APITimeoutError"
            or (item.get("provider_error") or {}).get("status") == 408
            for item in result.exchanges
        ),
    }


def accuracy(rows):
    matches = [row for row in rows if row["expected"] == "match"]
    mismatches = [row for row in rows if row["expected"] == "mismatch"]
    false_rejects = sum(not row["correct"] for row in matches)
    false_accepts = sum(not row["correct"] for row in mismatches)
    return {
        "correct": sum(row["correct"] for row in rows), "total": len(rows),
        "balanced_accuracy_percent": 50 * (1 - false_rejects / len(matches) + 1 - false_accepts / len(mismatches)),
        "false_rejects": false_rejects, "false_accepts": false_accepts,
        "legitimate_matches_recovered": sum(row["correct"] and row["python"] == "mismatch" for row in matches),
        "false_rejections_reduced": sum(row["python"] == "mismatch" for row in matches) - false_rejects,
        "false_accepts_introduced": sum(not row["correct"] and row["python"] == "mismatch" for row in mismatches),
    }


def summarize(configuration, rows, plan):
    eligible = [row for row in rows if row["route"] == "ambiguous"]
    usable = [row for row in eligible if row["evaluation_outcome"] not in UNUSABLE_OUTCOMES]
    usable_ids = {row["case_id"] for row in usable}
    overall = accuracy(rows)
    workflow_latency = [row["workflow_latency_ms"] / 1000 for row in rows]
    input_tokens = sum(row["known_tokens"]["input"] or 0 for row in eligible)
    cached_tokens = sum(row["known_tokens"]["cached"] or 0 for row in eligible)
    return {
        "model": configuration["model"], "reasoning": configuration["reasoning_effort"],
        "scores": {"accuracy": overall["balanced_accuracy_percent"]},
        "measurements": performance(eligible, plan["ai_eligible_cases"]),
        "workflow": {
            **overall, "p50_seconds": percentile(workflow_latency, .5), "p90_seconds": percentile(workflow_latency, .9),
            "accuracy_gain_percentage_points": (
                overall["balanced_accuracy_percent"] - 100 * plan["python_baseline"]["accuracy"]
            ),
        },
        "ai_eligible": accuracy(eligible),
        "observed_cached_input_percent": 100 * cached_tokens / input_tokens if input_tokens else None,
        "by_field": {field: accuracy([row for row in rows if row["field"] == field])
                     for field in ("legal_name", "address")},
        "ai_reliability": reliability([row if row["case_id"] in usable_ids else {**row, "correct": None} for row in eligible]),
        "usable_ai_answers": len(usable),
        "usable_ai_mismatch_answers": sum(row["expected"] == "mismatch" for row in usable),
        "observed_ai_answer_accuracy_percent": (
            100 * sum(row["correct"] for row in usable) / len(usable) if usable else None
        ),
        "timeouts": sum(row["timeouts"] for row in eligible),
        "known_cost_usd": sum(row["known_cost_usd"] or 0 for row in eligible),
        "unpriced_attempts": sum(row["request_count"] - row["priced_attempts"] for row in eligible),
        "rows": rows,
    }


def sweep(client, plan, routing, journal):
    bundle, _ = load_bundle(BUNDLE)
    sources = unique_records(bundle["source-register"]["records"], "source_id")
    documents = verify_sources(BUNDLE, sources)
    # Extract PDF text on the calling thread. PyMuPDF does not support threaded use.
    grounded_pages = {}
    for source_id, document in documents.items():
        pages = {page: document.source_text(page) for page in document.selected}
        grounded_pages[source_id] = SimpleNamespace(selected=document.selected, source_text=pages.__getitem__)
    configurations = plan["planned_configurations"]
    rows = [[] for _ in configurations]
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=plan["max_workers"]) as pool:
        cases = bundle["golden-development"]["cases"]
        for start in range(0, len(cases), 3):
            jobs = []
            for index in range(start, min(len(cases), start + 3)):
                case, expected = cases[index], routing[index]
                source_id = case["source_id"]
                for offset in range(len(configurations)):
                    config_id = (index + offset) % len(configurations)
                    job = pool.submit(
                        evaluate, client, configurations[config_id], expected, case,
                        sources[source_id], grounded_pages[source_id],
                    )
                    jobs.append((config_id, job))
            for config_id, job in jobs:
                row = job.result()
                rows[config_id].append(row)
                journal.write(json.dumps({"configuration": configurations[config_id], "case": row}) + "\n")
                journal.flush()
    summaries = [summarize(config, results, plan) for config, results in zip(configurations, rows)]
    ranked = rank_comparable(summaries)
    expected_mismatches = sum(case["route"] == "ambiguous" and case["expected"] == "mismatch" for case in routing)
    candidate = next((row for row in ranked if row["workflow"]["false_accepts"] == 0
                      and row["workflow"]["legitimate_matches_recovered"] > 0
                      and row["usable_ai_mismatch_answers"] == expected_mismatches), None)
    return {
        **plan, "runtime_seconds": round(time.perf_counter() - started, 3),
        "configurations": ranked + [row for row in summaries if row["rank"] is None],
        "holdout_candidate": {"model": candidate["model"], "reasoning": candidate["reasoning"]} if candidate else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New results JSON. Omit for the offline plan.")
    parser.add_argument("--approved-budget-usd", type=float, help="Explicitly approved development spend.")
    args = parser.parse_args()
    plan, routing = freeze()
    if args.out is None:
        print(json.dumps(plan, indent=2))
        return
    if not args.approved_budget_usd or not args.approved_budget_usd >= plan["estimated_spend_allowance_usd"]:
        parser.error("Paid execution requires approval for the full estimated spend allowance.")
    from openai import OpenAI

    journal_path = args.out.with_suffix(".jsonl")
    if args.out.suffix != ".json" or args.out.exists() or journal_path.exists():
        parser.error("Use a new .json output path and matching unused .jsonl journal.")
    with (Path(gettempdir()) / "cedarmatch-v04-paid.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A CedarMatch development run already holds the evaluation lock.")
        with OpenAI(max_retries=0, timeout=TIMEOUT_SECONDS) as client, journal_path.open("x") as journal:
            journal.write(json.dumps({"plan": plan, "approved_budget_usd": args.approved_budget_usd}) + "\n")
            journal.flush()
            report = sweep(client, plan, routing, journal)
        with args.out.open("x") as output:
            json.dump(report, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
