"""Regression checks for the regrade and independent holdout preparation."""

import json
import tempfile
import unittest
from pathlib import Path

from kyb.agents import CedarGuard, StageResult, VisualTampering
from kyb.guard_scoring import score_guard_configurations
from kyb.holdout_guard import ROUTES, packet, score_panel
from kyb.policy_validation import decision_rule_validation
from kyb.submission_results import reconciled_report


class EvaluationLabFinalTests(unittest.TestCase):
    def test_score_reproduces_both_leading_configurations_without_mutating_archive(self):
        source = reconciled_report("guard")
        scores = score_guard_configurations(source["configurations"])
        ranked = sorted(scores, key=lambda row: row["rank"])
        self.assertEqual(len(ranked), 16)
        self.assertEqual([(row["model"], row["reasoning"]) for row in ranked[:2]], list(ROUTES))
        self.assertAlmostEqual(ranked[0]["scores"]["overall"], 65.34516632171298)
        self.assertAlmostEqual(ranked[1]["scores"]["overall"], 65.21371298811637)
        self.assertEqual(source["recommendation"]["model"], "gpt-6.1-terra")
        self.assertEqual(len({row["rank"] for row in ranked}), 16)

    def test_displayed_decision_matrix_checks_are_executed_and_pass(self):
        rows = decision_rule_validation()
        self.assertEqual(len(rows), 20)
        for row in rows:
            with self.subTest(case=row["case"]):
                self.assertEqual(row["observed"], row["expected"])
                self.assertTrue(row["reason"])

    def test_holdout_pairs_are_blinded_balanced_and_scored_without_a_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "packet"
            packet(folder)
            manifest = json.loads((folder / "blind-manifest.json").read_text())["cases"]
            key = json.loads((folder / "reviewer-key.json").read_text())["cases"]
            self.assertEqual(len(manifest), 12)
            self.assertTrue(all("manipulated" not in case and "group" not in case for case in manifest))
            self.assertEqual(sum(case["manipulated"] for case in key), 6)
            self.assertTrue(all(case["review"] == "pending_independent_review" for case in key))
            calls = []

            def mock(document, model, effort, contract):
                calls.append((document.name, effort))
                return StageResult(output=CedarGuard(visual_tampering=VisualTampering(
                    risk_level="LOW", rationale="Synthetic transport response.", signals=[])),
                    latency_ms=500, exchanges=[{"response": {
                        "model": model, "tokens": {"input": 200, "cached": 0, "output": 50},
                    }}])

            report = score_panel(folder, mock)
            self.assertEqual(len(calls), 24)
            self.assertEqual(report["provider_requests_upper_bound"], 48)
            self.assertTrue(all(config["scores"]["accuracy"] == 20 for config in report["configurations"]))
            self.assertTrue(all(config["scores"]["overall"] == 28 for config in report["configurations"]))
            self.assertEqual({doc for doc, effort in calls if effort == "high"},
                             {doc for doc, effort in calls if effort == "medium"})


if __name__ == "__main__":
    unittest.main()
