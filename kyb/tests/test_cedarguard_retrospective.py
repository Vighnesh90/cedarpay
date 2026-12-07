import json
import unittest

from kyb.cedarguard_retrospective import BUNDLE, MANIFEST, evidence_category, metrics, subset, verification_maps


class CedarGuardRetrospectiveTests(unittest.TestCase):
    def test_subset_retains_every_cut_label_and_all_development_negatives(self):
        _, cases = subset(json.loads(MANIFEST.read_bytes()))
        pos = [case for case in cases.values() if case["manipulated"]]
        self.assertEqual(len(pos), 13)
        self.assertEqual(sum(not case["manipulated"] for case in cases.values()), 50)
        self.assertTrue(all(case["split"] == "development" for case in cases.values()))
        matches, exceptions = verification_maps(json.loads((BUNDLE / "evidence-review.json").read_bytes()), cases)
        self.assertIn(("gpt-6.2-sol", "high", "CG-3506195026FA"), matches)
        self.assertEqual(exceptions["gpt-6.2-sol", "high", "CG-03D9D6150C50"], "unresolved_mask")

    def test_evidence_requires_localization_and_does_not_credit_abstention(self):
        self.assertEqual(evidence_category({"actual_risk": "HIGH"}, True, None, False, False),
                         "high_without_validated_removal")
        self.assertEqual(evidence_category({"actual_risk": "HIGH"}, True, {"regions": [1]}, False, False),
                         "validated_removal")
        records = [
            {"text_removal": True, "verdict": "HIGH", "evidence_outcome": "validated_removal"},
            {"text_removal": False, "verdict": "HIGH", "evidence_outcome": "unrelated_high"},
            {"text_removal": False, "verdict": "HIGH", "evidence_outcome": "false_removal_claim"},
            {"text_removal": False, "verdict": None, "evidence_outcome": "unresolved_response"},
            {"text_removal": False, "verdict": "HIGH", "evidence_outcome": "unresolved_mask"},
        ]
        raw = metrics(records, False)
        validated = metrics(records, True)
        self.assertEqual((raw["true_negatives"], raw["false_positives"], raw["unresolved_negatives"]), (0, 3, 1))
        self.assertEqual((validated["specificity"], validated["false_positive_rate"],
                          validated["unresolved_negatives"]), (.25, .25, 2))

    def test_archived_comparison_keeps_distinct_verdict_and_evidence_leaders(self):
        result = json.loads((BUNDLE / "results.json").read_bytes())
        self.assertEqual(len(result["configurations"]), 16)
        self.assertEqual(result["cohort"]["holdout_cases_used"], 0)
        self.assertEqual(result["new_paid_api_calls"], 0)
        evidence_leader = next(x for x in result["configurations"] if x["evidence"]["rank"] == 1)
        verdict_leader = next(x for x in result["configurations"] if x["verdict"]["rank"] == 1)
        self.assertEqual((evidence_leader["model"], evidence_leader["reasoning"]), ("gpt-6.2-sol", "high"))
        self.assertEqual((verdict_leader["model"], verdict_leader["reasoning"]), ("gpt-6.1-terra", "none"))
