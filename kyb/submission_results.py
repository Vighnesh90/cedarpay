"""Pinned evaluation evidence for the submission Lab."""

import json
from functools import lru_cache
from pathlib import Path

from kyb.core import ROOT
from kyb.eval_shared import rank_comparable


EVALUATIONS = ROOT / "data" / "evaluations"


def load_report(name):
    return json.loads((EVALUATIONS / name).read_text())


@lru_cache(maxsize=2)
def reconciled_report(agent):
    # The reconciled summary defines the cost basis. The original reports supply
    # the case receipts, separate holdout and dataset provenance for the same panel.
    summary = load_report(f"cedar{agent}-astra-extension-v1.json")
    extension = load_report(Path("receipts") / summary["source"]["filename"])
    baseline = load_report(Path("receipts") / extension["incremental"]["prior_report"]["filename"])
    configurations = baseline["configurations"] + extension["incremental"]["new_configurations"]
    by_route = {(row["model"], row["reasoning"]): row for row in configurations}
    reconciled = []
    for row in summary["configurations"]:
        original = by_route[row["model"], row["reasoning"]]
        reconciled.append({
            **original,
            "scores": dict(row["scores"]),
            "measurements": {**original["measurements"], **row["measurements"]},
        })
    ranked = rank_comparable(reconciled)
    recommendation = dict(summary["recommendation"])
    if ranked:
        winner = ranked[0]
        recommendation.update(model=winner["model"], reasoning=winner["reasoning"],
                              overall_score=winner["scores"]["overall"])
    estimates = sum(attempt["estimate_usd"] for entry in summary["ledger"]
                    if entry["model"] == "gpt-6.2-astra" for attempt in entry["missing_attempts"])
    return {
        **summary,
        "configurations": reconciled,
        "recommendation": recommendation,
        "dataset": baseline["dataset"],
        "contract": baseline.get("contract"),
        "holdout": baseline["holdout"],
        "ranking_detail": (
            "Development results combine the controlled sweep and Astra extension. "
            "Worker counts differed between cohorts. Missing usage is estimated from comparable receipts."
        ),
        "extension_estimated_missing_usd": estimates,
    }


@lru_cache(maxsize=1)
def locate_report():
    final = Path("cedarlocate-v1") / "final"
    report = load_report(final / "scored.json")
    groups = load_report(final / "source-audit.json")["groups"]
    claims = [claim for group in groups for claim in group["claims"]]
    dataset = json.loads((ROOT / "data" / "cedarlocate" / "golden_v1.json").read_text())
    return {
        **report,
        "evidence_review": {
            "groups": len(groups),
            "claims": len(claims),
            "inconclusive_claims": sum(claim["support"] == "inconclusive" for claim in claims),
            "unknown_groups": sum(any(claim["quality"] == "UNKNOWN" for claim in group["claims"]) for group in groups),
        },
        "reserved_holdout_cases": sum(case["split"] == "holdout" for case in dataset["cases"]),
        "development_cases": {case["id"]: case for case in dataset["cases"] if case["split"] == "development"},
    }
