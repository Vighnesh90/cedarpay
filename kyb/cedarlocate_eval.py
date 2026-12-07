"""Review-gated CedarLocate benchmark. Score saved outputs without model calls."""

import argparse
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI, OpenAIError

from kyb.cedarlocate import (Discovery, RATES, REGISTRY, SEARCH_CALLS, address_key, assess, binding_matches,
                             load_registry, merchant_key, run_lookup)
from kyb.core import ROOT, normalized, tick
from kyb.eval_shared import evaluate_stage, performance, rank_comparable

DEFAULT_DATASET = ROOT / "data" / "cedarlocate" / "golden_v1.json"
LOCATE_RUNS = ROOT.parent / "runs" / "kyb-cedarlocate"
SAVED_DEVELOPMENT = ROOT / "data" / "evaluations" / "cedarlocate-v1"
CAP, RETRY_CAP, TIMEOUT = 3_000, 6_000, 90
PROTOCOL = {"max_tool_calls": SEARCH_CALLS, "initial_output_cap": CAP, "retry_output_cap": RETRY_CAP,
            "timeout_seconds": TIMEOUT, "search_context_size": "medium", "retries": 1}
EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")
CANDIDATES = [(model, effort) for model in RATES for effort in EFFORTS
              if model == "gpt-6-luna" or effort != "none"]


def load_dataset(path):
    raw = Path(path).read_bytes()
    dataset = json.loads(raw)
    cases = dataset["cases"]
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate case ID")
    if len({merchant_key(case["merchant"]) for case in cases}) != len(cases):
        raise ValueError("Merchants must be unique across both splits.")
    if any(case["split"] not in {"development", "holdout"}
           or case["expected_status"] not in {"FOUND", "AMBIGUOUS", "NOT_FOUND"}
           or (case["expected_status"] == "FOUND" and (not case["reference_address"] or not case["sources"]))
           or (case["expected_status"] != "FOUND" and case["reference_address"] is not None)
           for case in cases):
        raise ValueError("Invalid case split, expectation, or evidence.")
    dev = [case for case in cases if case["split"] == "development"]
    expected = {"readily_discoverable": 10, "challenging": 4, "ambiguous": 3, "fictional": 3}
    if len(dev) != 20 or len(cases) - len(dev) != 6 or any(
        sum(case["group"] == group for case in dev) != size for group, size in expected.items()
    ):
        raise ValueError("Expected 20 development cases and six holdout cases.")
    return dataset, hashlib.sha256(raw).hexdigest()


def grade(case, output, consulted, registry):
    if output is None:
        return 0, 0, []
    identity = normalized("legal_name", output.merchant_name) == merchant_key(case["merchant"])[0]
    action, evidence = assess(output, case["merchant"], consulted, registry)
    if case["expected_status"] != "FOUND":
        appropriate = identity and output.status == case["expected_status"] and output.physical_address is None
        definitive = bool(output.physical_address)
        return int(appropriate), int(appropriate and not definitive), evidence
    correct = bool(identity and output.status == "FOUND"
                   and address_key(output.physical_address) == address_key(case["reference_address"]))
    return int(correct), int(correct and action == "match"), evidence


def score_report(raw, dataset, digest, registry):
    """Keep source judgments blinded and withhold ranking until review is done."""
    cases = {case["id"]: case for case in dataset["cases"] if case["split"] == raw["split"]}
    original = {case["id"]: case for case in raw["case_definitions"]}
    if cases.keys() != original.keys() or any(cases[k]["merchant"] != original[k]["merchant"] for k in cases):
        raise ValueError("Regrading cannot change the split, case IDs or model inputs.")
    if len(original) != len(raw["case_definitions"]):
        raise ValueError("Duplicate cases in saved comparison.")
    known = {tuple(entry["key"]) for entry in registry.get("judgments", [])}
    pending, configurations = {}, []
    for config in raw["configurations"]:
        rows, discovery, quality = [], 0, 0
        if len({row["case_id"] for row in config["rows"]}) != len(config["rows"]):
            raise ValueError("Duplicate case results in a candidate configuration.")
        for raw_row in config["rows"]:
            case = cases[raw_row["case_id"]]
            output = Discovery.model_validate(raw_row["discovery"]) if raw_row["discovery"] else None
            found, supported, evidence = grade(case, output, raw_row["retrieved_urls"], registry)
            discovery += found
            quality += supported
            for source in evidence:
                key = tuple(source["key"])
                if key not in known and (source["quality"] == "UNKNOWN" or source["support"] == "inconclusive"):
                    pending.setdefault(key, {"case_id": case["id"], "merchant": case["merchant"]["legal_name"],
                                            "discovered_address": output.physical_address, **source})
            rows.append({**raw_row, "address_discovery_correct": found, "high_quality_evidence_correct": supported,
                         "graded_evidence": evidence})
        total = len(rows)
        configurations.append({
            "model": config["model"], "reasoning": config["reasoning"], "rows": rows,
            "accuracy": {"address_discovery": {"correct": discovery, "checks": total},
                         "high_quality_evidence": {"correct": quality, "checks": total}},
            "measurements": performance(rows, len(cases)),
            "scores": {"accuracy": 50 * (discovery + quality) / total if total else None,
                       "latency": None, "cost": None, "overall": None}, "rank": None,
        })
    complete = bool(configurations and all(len(config["rows"]) == len(cases) for config in configurations))
    ranked = rank_comparable(configurations) if complete and not pending and raw["split"] == "development" else []
    winner = ranked[0] if ranked else None
    correction = None if digest == raw["manifest_sha256"] else {
        "original_manifest_sha256": raw["manifest_sha256"], "revised_manifest_sha256": digest,
        "case_differences": [{"before": original[key], "after": case} for key, case in cases.items()
                             if original[key] != case],
    }
    return {
        "benchmark": "cedarlocate", "split": raw["split"], "manifest_sha256": digest,
        "status": "completed" if complete else "partial",
        "ranking_status": ("review_required" if pending else "ranked" if ranked and len(ranked) == len(configurations)
                           else "provisional" if ranked else "unranked"),
        "recommendation": ({key: winner[key] for key in ("model", "reasoning")} |
                           {"overall_score": winner["scores"]["overall"]}) if winner else None,
        "configurations": configurations, "review": [pending[key] for key in sorted(pending)],
        "reference_correction": correction, "candidate_checks": raw.get("candidate_checks", []),
        "known_expenditure_usd": raw.get("known_expenditure_usd"), "unpriced_attempts": raw.get("unpriced_attempts"),
        "reused_preflight_known_expenditure_usd": raw.get("reused_preflight_known_expenditure_usd"),
    }


def run_once(client, model, effort, merchant, registry):
    return evaluate_stage(lambda retry: run_lookup(
        client, model, merchant, effort=effort, cap=RETRY_CAP if retry == "output_cap" else CAP, registry=registry
    ))


def receipt(case_id, result):
    responses = [(exchange.get("response") or {}) for exchange in result.exchanges]
    costs = [item["estimated_cost_usd"] for item in responses if item.get("estimated_cost_usd") is not None]
    search_cost = sum(item.get("web_search_cost_usd", 0) for item in responses if item.get("estimated_cost_usd") is None)
    token_rows = [item.get("tokens") or {} for item in responses]
    totals = {key: sum(tokens[key] for tokens in token_rows) if token_rows and all(key in tokens for tokens in token_rows)
              else None for key in ("input", "cached", "output", "reasoning")}
    return {
        "case_id": case_id, "latency_ms": result.latency_ms, "tokens": totals, "exchanges": result.exchanges,
        "estimated_cost_usd": result.estimated_cost, "known_cost_usd": sum(costs) + search_cost,
        "evaluation_outcome": result.evaluation_outcome, "error": result.error,
        "discovery": result.tool_result.get("discovery"), "retrieved_urls": result.tool_result.get("retrieved_urls", []),
        "retries": max((result.evaluation_attempts or 1) - 1, 0),
    }


def execute(client, dataset, digest, registry, split, checkpoint, final_development=None, preflight=False,
            compatibility=None):
    known_cost = 0.0
    unpriced_attempts = 0
    cases = [case for case in dataset["cases"] if case["split"] == split]
    raw = {"split": split, "manifest_sha256": digest, "case_definitions": cases, "configurations": [],
           "candidate_checks": [], "started_at": tick(),
           "mode": "preflight" if preflight else "run",
           "protocol": PROTOCOL,
           "known_expenditure_usd": 0.0, "unpriced_attempts": 0}
    candidates = CANDIDATES
    if split == "holdout":
        if (not final_development or final_development.get("ranking_status") != "ranked"
                or final_development.get("manifest_sha256") != digest or final_development.get("split") != "development"):
            raise ValueError("Holdout requires the reviewed development ranking for this manifest.")
        winner = final_development["recommendation"]
        candidates = [(winner["model"], winner["reasoning"])]

    def account(row):
        nonlocal known_cost, unpriced_attempts
        known_cost += row["known_cost_usd"]
        unpriced_attempts += sum((exchange.get("response") or {}).get("estimated_cost_usd") is None
                                 for exchange in row["exchanges"])
        raw.update(known_expenditure_usd=known_cost, unpriced_attempts=unpriced_attempts)

    model_access = {}
    saved_checks = {}
    if compatibility is not None:
        if compatibility.get("mode") != "preflight" or compatibility.get("protocol") != raw["protocol"]:
            raise ValueError("Compatibility results need to use the confirmed request protocol.")
        saved_checks = {(row["model"], row["reasoning"]): row for row in compatibility["candidate_checks"]}
        raw["reused_preflight_known_expenditure_usd"] = compatibility["known_expenditure_usd"]
        raw["reused_preflight_unpriced_attempts"] = compatibility.get("unpriced_attempts")
    for model, effort in candidates:
        if entry := saved_checks.get((model, effort)):
            raw["candidate_checks"].append(entry)
            continue
        if model not in model_access:
            try:
                client.models.retrieve(model)
                model_access[model] = True
            except OpenAIError as error:
                model_access[model] = f"{type(error).__name__} {getattr(error, 'status_code', '')}".strip()
        entry = {"model": model, "reasoning": effort, "accessible": model_access[model]}
        if model_access[model] is True:
            result = run_once(client, model, effort, {"legal_name": "CedarLocate capability probe", "country": "US"}, registry)
            entry["smoke"] = receipt("preflight", result)
            account(entry["smoke"])
            errors = [item.get("provider_error", {}) for item in result.exchanges]
            if result.output is not None:
                entry["status"] = "supported"
            elif errors and errors[-1].get("status") in {400, 403, 404}:
                entry["status"] = "rejected_by_api"
            else:
                entry["status"] = "capability_unconfirmed"
        else:
            entry["status"] = "inaccessible"
        raw["candidate_checks"].append(entry)
        checkpoint(raw)
    supported = [(check["model"], check["reasoning"]) for check in raw["candidate_checks"]
                 if check["status"] == "supported"]
    if preflight or not supported:
        checkpoint(raw)
        return raw
    if any(item["status"] == "capability_unconfirmed" for item in raw["candidate_checks"]):
        raw["stop_reason"] = "A candidate could not be checked. No scored cases were sent."
        checkpoint(raw)
        return raw

    configurations = [{"model": model, "reasoning": effort, "rows": []} for model, effort in supported]
    raw["configurations"] = configurations
    with ThreadPoolExecutor(max_workers=len(supported)) as pool:
        for case in cases:
            jobs = [pool.submit(run_once, client, model, effort, case["merchant"], registry) for model, effort in supported]
            for config, future in zip(configurations, jobs):
                row = receipt(case["id"], future.result())
                config["rows"].append(row)
                account(row)
            checkpoint(raw)
    checkpoint(raw)
    return raw


def holdout_review_cases(dataset, digest):
    """Use stable opaque IDs and order so the case names cannot reveal outcomes."""
    return dict(sorted(
        (hashlib.sha256(f"{digest}:{case['id']}".encode()).hexdigest()[:12], case)
        for case in dataset["cases"] if case["split"] == "holdout"
    ))


def holdout_reference_packet(dataset, digest):
    """Give a reviewer the frozen queries without exposing answers or prior citations."""
    return {
        "manifest_sha256": digest,
        "reviewer": "",
        "cases": [{"review_id": review_id, "merchant": case["merchant"],
                   "status": None, "address": None, "source_urls": [], "rationale": ""}
                  for review_id, case in holdout_review_cases(dataset, digest).items()],
    }


def check_holdout_reference_review(dataset, digest, review):
    """Compare a completed reference review with gold without changing either."""
    reviewer = review.get("reviewer")
    if review.get("manifest_sha256") != digest or not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Use the frozen manifest hash and identify the independent reviewer.")
    frozen = holdout_review_cases(dataset, digest)
    rows = review["cases"]
    reviewed = {row["review_id"]: row for row in rows}
    if len(reviewed) != len(rows) or reviewed.keys() != frozen.keys():
        raise ValueError("Submit exactly one review for each reserved case.")
    disagreements = []
    for review_id, row in reviewed.items():
        case = frozen[review_id]
        case_id = case["id"]
        status, address = row["status"], row["address"]
        if row["merchant"] != case["merchant"]:
            raise ValueError(f"Reviewed query differs from the frozen input for {case_id}.")
        if (status not in {"FOUND", "AMBIGUOUS", "NOT_FOUND", "UNCONFIRMED"}
                or (status == "FOUND") != bool(address and address.strip())
                or not row["rationale"].strip()
                or (status in {"FOUND", "AMBIGUOUS"} and not row["source_urls"])):
            raise ValueError(f"Complete the status, applicable address, sources and rationale for {case_id}.")
        if (status != case["expected_status"]
                or status == "FOUND" and address_key(address) != address_key(case["reference_address"])):
            disagreements.append(case_id)
    return {"reviewer": reviewer, "cases_reviewed": len(reviewed),
            "reference_agreement": not disagreements, "disagreements": disagreements}


def prepare_holdout(dataset, digest, registry, registry_digest, final, compatibility):
    """Verify the reserved inputs and the saved capability check without model calls."""
    candidate = final.get("recommendation") or {}
    route = candidate.get("model"), candidate.get("reasoning")
    if (final.get("split") != "development" or final.get("ranking_status") != "ranked"
            or final.get("manifest_sha256") != digest or route != ("gpt-6-luna", "low")):
        raise ValueError("CedarLocate holdout requires the frozen development recommendation for this dataset.")
    if compatibility.get("mode") != "preflight" or compatibility.get("protocol") != PROTOCOL or not any(
        (row["model"], row["reasoning"]) == route and row["status"] == "supported"
        for row in compatibility["candidate_checks"]
    ):
        raise ValueError("The selected route lacks a compatible saved tool receipt.")
    cases = [case for case in dataset["cases"] if case["split"] == "holdout"]
    counts = {status: sum(case["expected_status"] == status for case in cases)
              for status in ("FOUND", "AMBIGUOUS", "NOT_FOUND")}
    if counts != {"FOUND": 4, "AMBIGUOUS": 1, "NOT_FOUND": 1}:
        raise ValueError("The holdout case mix changed.")
    if any(binding_matches(location, case["merchant"]) for location in registry["verified_locations"] for case in cases):
        raise ValueError("Use the runtime registry without verified location bindings for holdout merchants.")
    return {
        "status": "prepared_for_independent_confirmation",
        "manifest_sha256": digest, "registry_sha256": registry_digest,
        "model": route[0], "reasoning": route[1], "expected_mix": counts, "protocol": PROTOCOL,
        "paid_api_requests": 0, "case_ids": [case["id"] for case in cases],
        "next_step": "Sign off the frozen reference sources, run only this route after approval, "
                     "then adjudicate retrieved citations without model identities before scoring.",
    }


def write_json(path, value):
    next_path = path.with_suffix(".tmp")
    next_path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    next_path.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "prepare-holdout", "preflight", "run", "score"))
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--approved-manifest-sha256")
    parser.add_argument("--approved-registry-sha256")
    parser.add_argument("--compatibility-report", type=Path)
    parser.add_argument("--split", choices=("development", "holdout"), default="development")
    parser.add_argument("--final-development", type=Path)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--judgments", type=Path)
    parser.add_argument("--registry-out", type=Path)
    parser.add_argument("--review-out", type=Path)
    parser.add_argument("--reference-review", type=Path, help="Completed independent pre-inference holdout review.")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    dataset, digest = load_dataset(args.dataset)
    registry = load_registry(args.registry)
    registry_digest = hashlib.sha256(args.registry.read_bytes()).hexdigest()
    if args.mode == "prepare-holdout":
        final = args.final_development or SAVED_DEVELOPMENT / "final" / "scored.json"
        compatibility = args.compatibility_report or SAVED_DEVELOPMENT / "2026-12-07-approved-compatibility-v1.json"
        prepared = prepare_holdout(dataset, digest, registry, registry_digest,
                                   json.loads(final.read_bytes()), json.loads(compatibility.read_bytes()))
        if args.reference_review:
            result = check_holdout_reference_review(dataset, digest, json.loads(args.reference_review.read_bytes()))
            prepared["reference_review"] = result
            prepared["status"] = ("reference_review_agrees" if result["reference_agreement"]
                                  else "reference_disagreement_requires_review")
        if args.review_out:
            if args.review_out.exists():
                parser.error("Specify a new packet path to preserve prior review artifacts.")
            args.review_out.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.review_out, holdout_reference_packet(dataset, digest))
        print(json.dumps(prepared, indent=2))
        return
    if args.mode == "plan":
        print(json.dumps({"manifest_sha256": digest, "registry_sha256": registry_digest,
                          "development_cases": 20, "holdout_cases": 6,
                          "requested_configurations": CANDIDATES, "development_runs_if_all_supported": 320,
                          "max_search_calls_per_attempt": SEARCH_CALLS, "max_attempts_per_case": 2}, indent=2))
        return
    if not args.out or args.out.exists():
        parser.error("Specify a new output file to preserve prior artifacts.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.mode == "score":
        if not args.raw:
            parser.error("Scoring requires the saved --raw response file.")
        if args.judgments:
            if not args.registry_out or args.registry_out.exists() or args.registry_out == args.out:
                parser.error("Judgments require a separate new --registry-out file.")
            decisions = json.loads(args.judgments.read_text())
            if any(len(item["key"]) != 6 or item["quality"] not in {"HIGH_QUALITY", "LOW_QUALITY", "UNKNOWN"}
                   or item["support"] not in {"supports", "unsupported", "inconclusive"} for item in decisions):
                parser.error("Invalid independent evidence judgment.")
            merged = {tuple(item["key"]): item for item in registry.get("judgments", [])}
            for item in decisions:
                merged[tuple(item["key"])] = item
            registry = {**registry, "judgments": list(merged.values())}
        report = score_report(json.loads(args.raw.read_text()), dataset, digest, registry)
        if report["review"]:
            review_path = args.review_out or args.out.with_name(args.out.stem + ".review.json")
            if review_path.exists() or review_path in {args.out, args.registry_out}:
                parser.error("Specify a new independent review file.")
            review_path.parent.mkdir(parents=True, exist_ok=True)
            write_json(review_path, {"manifest_sha256": digest, "sources": report["review"]})
        if args.judgments:
            args.registry_out.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.registry_out, registry)
        write_json(args.out, report)
        return
    if args.mode == "run" and (
        args.approved_manifest_sha256 != digest or args.approved_registry_sha256 != registry_digest
    ):
        parser.error("Golden-case runs require approval of the exact dataset and source registry hashes.")
    if args.mode == "preflight" and (args.compatibility_report or args.split != "development"):
        parser.error("Run fresh compatibility checks independently of the holdout.")
    if not os.getenv("OPENAI_API_KEY"):
        parser.error("Configure the approved API project key before a paid run.")
    final = json.loads(args.final_development.read_text()) if args.final_development else None
    compatibility = json.loads(args.compatibility_report.read_text()) if args.compatibility_report else None
    with OpenAI(timeout=TIMEOUT, max_retries=0) as client:
        execute(client, dataset, digest, registry, args.split,
                lambda value: write_json(args.out, {**value, "registry_sha256": registry_digest}),
                final_development=final, preflight=args.mode == "preflight", compatibility=compatibility)


if __name__ == "__main__":
    main()
