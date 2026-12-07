"""Replay bound end-to-end workflow receipts against current policy without provider calls."""

import hashlib
import json
from functools import lru_cache

from kyb.core import ROOT, decision, ingest, read_json, visual_tampering_risk
from kyb.demo.execution import archived_run, smoke_report, validation_report
from kyb.demo.state import PROFILES, scenario_profile
from kyb.demo_replay import restore_stages
from kyb.evaluate import current_golden
from kyb.submission_validation import load_panel


@lru_cache(maxsize=1)
def replay_workflow_receipts():
    panel = load_panel()
    synthetic_gold = current_golden()
    policy = read_json("policies")
    results = []
    for name, archive in (
        ("scored", smoke_report("scored")),
        ("hosted", smoke_report("hosted")),
        ("semantic", smoke_report("semantic")),
        ("validation", validation_report()),
        ("hosted follow-up", validation_report(followup=True)),
    ):
        if archive is None:
            raise ValueError(f"The {name} workflow receipt did not pass archival verification.")
        report, _ = archive
        for row in report["rows"]:
            rid = row["id"]
            if name in {"validation", "hosted follow-up"}:
                entry = panel["cases"][rid]
                profile, source, case_policy = entry["profile"], entry["source"], entry["policy"]
                expected = entry["label"]["outcome"]
            else:
                profile = scenario_profile(rid) if name == "semantic" else PROFILES[rid]
                source = (ROOT / "data" / "documents" / profile["file"]).read_bytes()
                case_policy = policy
                expected = synthetic_gold[rid]["outcome"]
            doc = ingest(profile["file"], source)
            run = archived_run(archive, name, rid)
            if hashlib.sha256(source).hexdigest() != run["document_sha256"]:
                raise ValueError(f"The document for {name}/{rid} does not match the archived receipt.")
            stages = restore_stages(run["stages"])
            guard = stages.get("cedar_guard")
            risk = visual_tampering_risk(guard.output if guard else None, doc.selected)
            current, reason = decision({**case_policy, "reference_date": report["reference_date"]},
                                       profile, doc, stages, run["address"])
            results.append({
                "receipt": run["id"], "case": rid, "visual_risk": risk, "historical_policy": run["policy_version"],
                "historical_decision": run["actual"], "current_policy": case_policy["version"],
                "current_expected": expected, "current_decision": current, "reason": reason,
            })
    return results


if __name__ == "__main__":
    print(json.dumps(replay_workflow_receipts(), indent=2))
