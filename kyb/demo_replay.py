"""Reconstruct genuine submission receipts for the original application and document only."""

import hashlib
import json
from functools import lru_cache

from kyb.agents import (AddressVerification, Agent1Extraction, CedarGuard, Classification, Matching,
                        StageResult, VerificationDecision)
from kyb.core import FIELDS, ROOT, decision, read_json
from kyb.submission_validation import PANEL, PUBLIC_REFERENCE_CASE

SMOKE_RECEIPT = ROOT / "data" / "evaluations" / "submission-smoke" / "scored.json"
VALIDATION_RECEIPT = PANEL / "live-2026-12-07-initial.json"
STAGE_TYPES = {"extraction": Agent1Extraction, "cedar_guard": CedarGuard, "identification": Classification,
               "address_verification": AddressVerification, "validation": Matching, "decision": VerificationDecision}


def restore_stages(receipts):
    """Restore policy inputs from the original stage names and structured outputs."""
    return {
        name: StageResult(
            output=STAGE_TYPES[name].model_validate(receipt["output"], strict=True) if receipt.get("output") else None,
            error=receipt.get("error"), latency_ms=receipt.get("latency_ms"),
            estimated_cost=receipt.get("estimated_cost"), exchanges=receipt.get("exchanges", []),
            tool_result=receipt.get("tool_result") or {},
        ) for name, receipt in receipts.items() if name in STAGE_TYPES
    }


@lru_cache(maxsize=2)
def _recordings(path):
    report = json.loads(path.read_bytes())
    return report, {row["id"]: row for row in report["rows"]}


def validation_replay_cases():
    if not VALIDATION_RECEIPT.is_file():
        return set()
    _, rows = _recordings(VALIDATION_RECEIPT)
    return rows.keys() - {PUBLIC_REFERENCE_CASE}


def recorded_result(profile, document, original_profile):
    rid = profile["account_id"]
    validation = rid in validation_replay_cases()
    report, rows = _recordings(VALIDATION_RECEIPT if validation else SMOKE_RECEIPT)
    row = rows.get(rid)
    if row is None or any(profile.get(key) != original_profile.get(key)
                          for key in (*FIELDS, "country", "requirement", "account_id", "locality", "region")):
        return None
    if hashlib.sha256(document.data).hexdigest() != row["document_sha256"]:
        return None
    stages = restore_stages(row["stages"])
    policy = read_json("policies")
    current, reason = decision(policy, profile, document, stages, row["address"])
    return {"stages": stages, "outcome": row["actual"], "reason": row["reason"],
            "policy_version": report["policy_version"],
            "replay_policy": {"outcome": current, "reason": reason, "policy_version": policy["version"]},
            "latency_ms": row["latency_ms"],
            "estimated_cost": row["estimated_cost"], "address": row["address"],
            "parallel_execution": row.get("parallel_execution"), "recorded_at": report["timestamp"],
            "replay_source": "Submission validation v2 · original live run" if validation else "Historical submission smoke"}
