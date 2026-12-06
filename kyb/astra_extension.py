"""Add the five GPT-6.2 Astra configurations to one frozen agent comparison."""

import argparse
import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from openai import OpenAI

from kyb import agents, phase1_eval, phase2_eval
from kyb.core import ROOT, ingest
from kyb.eval_shared import aggregate_usage, rank_comparable, stage_measurement
from kyb.phase1_eval import (ASTRA_EFFORTS, ASTRA_MODEL, ASTRA_RATES, EvaluationBudget, reserve_extraction,
                             save_report, usage_cost)
from kyb.reconcile_costs import ranking_sensitivity, reconcile

OUTPUT = ROOT.parent / "runs" / "kyb-astra"
ARCHIVE = ROOT / "data" / "evaluations"


def review_inputs(agent, original_path):
    suite = phase1_eval if agent == "lens" else phase2_eval
    burden = json.loads((ARCHIVE / f"cedar{agent}-cost-reconciled-v1.json").read_text())
    original_bytes = original_path.read_bytes()
    if hashlib.sha256(original_bytes).hexdigest() != burden["source"]["sha256"]:
        raise ValueError("Use the original frozen report referenced by the reconciled leaderboard.")
    prior = json.loads(original_bytes)
    dataset = suite.load_dataset(suite.DEFAULT_DATASET)
    if dataset.manifest_sha256 != prior["dataset"]["manifest_sha256"]:
        raise ValueError("The benchmark manifest differs from the previous comparison.")
    return suite, dataset, prior, burden


def validate_contract(agent, contract, historical):
    required = ("extraction", "translation_judge") if agent == "lens" else ("cedar_guard",)
    for key in required:
        old, current = copy.deepcopy(historical[key]), copy.deepcopy(contract[key])
        if "request" in old:
            # The template selector is replaced for every measured configuration.
            for template in (old, current):
                template["request"].pop("model")
                template["request"].pop("reasoning")
        if old != current:
            raise ValueError(f"The saved {key} prompt, schema or input preparation differs.")


def estimate_plan(agent, prior, dataset, contract):
    dev = [case for case in dataset.manifest["cases"] if case["split"] == "development"]
    holdout = [case for case in dataset.manifest["cases"] if case["split"] == "holdout"]
    samples = []
    for configuration in prior["configurations"]:
        if configuration["model"] != "gpt-6.2-sol":
            continue
        costs = []
        for row in configuration["rows"]:
            for attempt in row["exchanges"]:
                receipt = attempt.get("response") or {}
                if (tokens := receipt.get("tokens")) is not None:
                    costs.append(usage_cost(ASTRA_MODEL, {**tokens, "cached": 0}))
        if costs:
            samples.append(mean(costs))
    reserve = max(reserve_extraction(ASTRA_MODEL, dataset.documents[case["id"]], contract) for case in dev)
    count = len(ASTRA_EFFORTS)
    plan = {"candidate": ASTRA_MODEL, "reasoning": list(ASTRA_EFFORTS), "workers": count,
            "development_requests_before_retries": count * len(dev), "vision_smoke_requests": count,
            "holdout_requests_if_astra_leads": len(holdout),
            "estimated_development_and_smoke_usd": [round(cost * count * (len(dev) + 1), 2)
                                                   for cost in (min(samples), max(samples))],
            "largest_reserved_development_round_usd": round(count * reserve, 2),
            "cost_basis": "Historical Sol token usage repriced at Astra standard rates, with no cache discount. "
                          "Additional reasoning, retries, calibration and holdout can increase costs."}
    if agent == "lens":
        plan["translation_judge_requests_before_retries"] = (
            count * sum(len(case["translations"]) for case in dev) + len(phase1_eval.CALIBRATION))
    return plan


def run_extension(agent, suite, dataset, prior, reconciled, client, limit, checkpoint):
    candidates = [{"model": ASTRA_MODEL, "reasoning": effort, "rows": []} for effort in ASTRA_EFFORTS]
    existing = {(c["model"], c["reasoning"]) for c in reconciled["configurations"]}
    candidates = [c for c in candidates if (c["model"], c["reasoning"]) not in existing]
    if not candidates:
        raise ValueError("All Astra configurations already appear in the saved comparison.")
    workers = len(candidates)
    report = suite.report_shell(dataset, workers, limit)
    validate_contract(agent, report["contract"], prior["contract"])
    name = "extraction" if agent == "lens" else "cedar_guard"
    contract = report["contract"][name]
    report["pricing"]["models"][ASTRA_MODEL] = ASTRA_RATES
    report["candidate_checks"] = []
    report["operating_conditions"]["request_timeout_seconds"] = suite.REQUEST_TIMEOUT_SECONDS
    report["operating_conditions"]["prior_workers"] = prior["operating_conditions"]["workers"]
    report["operating_conditions"]["comparison_window_documents"] = 1
    report["incremental"] = {"prior_report": reconciled["source"], "new_configurations": candidates}
    report["configurations"] = copy.deepcopy(reconciled["configurations"])
    report["ranking_status"] = "provisional"
    report["holdout"] = {"status": "reserved"}
    report["recommendation"] = reconciled.get("recommendation")
    report["budget"] = {"limit_usd": limit}
    budget = EvaluationBudget(float("inf") if limit is None else limit)
    development = [case for case in dataset.manifest["cases"] if case["split"] == "development"]
    holdout = [case for case in dataset.manifest["cases"] if case["split"] == "holdout"]

    def publish():
        report["budget"].update(known_estimated_spend_usd=budget.known_usd,
                                reserved_for_unknown_usd=budget.reserved_unknown_usd)
        checkpoint(report)

    def finish(status, detail=None):
        report.update(status=status, detail=detail)
        publish()
        return report

    smoke_path = ROOT / "data" / "documents" / "CP-K102.pdf"
    raw = smoke_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() in {case["sha256"] for case in dataset.manifest["cases"]}:
        raise ValueError("The smoke document must stay outside development and holdout.")
    smoke = ingest(smoke_path.name, raw)
    reservation = reserve_extraction(ASTRA_MODEL, smoke, contract)
    if not budget.fits(workers * reservation):
        return finish("blocked", "The approved cap cannot cover the first measurement window.")
    report["model_access"] = {"id": client.models.retrieve(ASTRA_MODEL).id}
    invoke = phase1_eval.extract_frozen if agent == "lens" else phase2_eval.invoke_guard
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for config, result in zip(candidates, pool.map(
                lambda c: invoke(smoke, client, ASTRA_MODEL, c["reasoning"], contract), candidates)):
            usage = aggregate_usage(result.exchanges, usage_cost)
            phase2_eval.budget_record(budget, usage, reservation)
            report["candidate_checks"].append({"model": ASTRA_MODEL, "reasoning": config["reasoning"],
                                               **usage, **stage_measurement(result), "error": result.error,
                                               "exchanges": result.exchanges, "available": result.output is not None})
        if not any(check["available"] for check in report["candidate_checks"]):
            return finish("blocked", "The shared schema and image preflight returned no usable answers.")
        if agent == "lens":
            report["judge_calibration"] = phase1_eval.calibrate_judge(client, budget)
            if not report["judge_calibration"]["passed"]:
                return finish("blocked", "The fixed translation judge failed calibration.")
        report["status"] = "development_running"
        publish()
        split = phase1_eval.evaluate_split if agent == "lens" else phase2_eval.run_split
        if not split(pool, client, budget, report, dataset, development, candidates, publish):
            return finish("incomplete", "The approved cap could not cover the next full window or judging batch.")
        filled = reconcile({**report, "configurations": candidates}, source="Astra-only receipt set",
                           timeout_seconds=suite.REQUEST_TIMEOUT_SECONDS, billing_access="Project receipts only.")
        report["ledger"] = [*reconciled["ledger"], *filled["ledger"]]
        report["configurations"].extend(filled["configurations"])
        report["ranking_sensitivity"] = ranking_sensitivity(report["configurations"], report["ledger"])
        ranked = rank_comparable(report["configurations"])
        if not ranked:
            return finish("completed", "No comparable ranking could be computed.")
        winner = ranked[0]
        report["recommendation"] = {key: winner[key] for key in ("model", "reasoning", "critical_failures")}
        report["recommendation"].update(state="provisional", overall_score=winner["scores"]["overall"])
        if winner["model"] == ASTRA_MODEL:
            confirmation = {"model": ASTRA_MODEL, "reasoning": winner["reasoning"], "rows": []}
            report["holdout"] = {"status": "running", "configuration": confirmation}
            with ThreadPoolExecutor(max_workers=1) as holdout_worker:
                finished = split(holdout_worker, client, budget, report, dataset, holdout, [confirmation], publish)
            report["holdout"]["status"] = "completed" if finished else "incomplete"
        else:
            report["holdout"] = reconciled["holdout"]
    return finish("completed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", choices=("lens", "guard"))
    parser.add_argument("baseline", type=Path, help="Original frozen baseline run with request receipts.")
    parser.add_argument("--out", type=Path)
    spending = parser.add_mutually_exclusive_group()
    spending.add_argument("--budget-usd", type=float, help="Explicitly approved incremental budget.")
    spending.add_argument("--no-spend-cap", action="store_true", help="Run with explicit approval to omit a spend cap.")
    args = parser.parse_args()
    suite, dataset, prior, reconciled = review_inputs(args.agent, args.baseline)
    shell = suite.report_shell(dataset, len(ASTRA_EFFORTS), args.budget_usd or 0)
    validate_contract(args.agent, shell["contract"], prior["contract"])
    contract = shell["contract"]["extraction" if args.agent == "lens" else "cedar_guard"]
    if args.budget_usd is None and not args.no_spend_cap:
        print(json.dumps(estimate_plan(args.agent, prior, dataset, contract), indent=2))
        return
    if args.budget_usd is not None and not 0 < args.budget_usd < float("inf"):
        parser.error("Use an approved positive finite budget.")
    if args.out is None or args.out.exists():
        parser.error("Choose a new --out path.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.out.resolve().parent != OUTPUT.resolve() or not args.out.name.startswith(f"{args.agent}-"):
        parser.error(f"Write results as {args.agent}-<run>.json inside {OUTPUT}.")
    # One paid extension at a time, even if another agent chooses a different output path.
    lock = OUTPUT / ".active-extension"
    with lock.open("x") as lease:
        try:
            if any(OUTPUT.glob(f"{args.agent}-*.json")):
                parser.error("This agent already has a recorded extension. Preserve its measurements.")
            lease.write(args.agent)
            agents.routing_settings()
            last = None

            def checkpoint(report):
                nonlocal last
                save_report(args.out, report)
                cases = min(len(config["rows"]) for config in report["incremental"]["new_configurations"])
                status = report["status"]
                key = status, cases // 5
                if key != last:
                    print(f'{status} · {cases} cases per configuration · '
                          f'US${report["budget"]["known_estimated_spend_usd"]:.2f} in receipt-backed costs', flush=True)
                    last = key

            with OpenAI(timeout=suite.REQUEST_TIMEOUT_SECONDS, max_retries=0) as client:
                run_extension(args.agent, suite, dataset, prior, reconciled, client, args.budget_usd, checkpoint)
        finally:
            lock.unlink()


if __name__ == "__main__":
    main()
