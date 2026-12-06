import copy
import unittest

from kyb.cedarmatch_golden import BUNDLE, audit, load_bundle, reference_decision, verify_holdout


class GoldenCedarMatchTests(unittest.TestCase):
    def test_reviewed_panels_include_both_labels_on_both_semantic_routes(self):
        result = audit()
        self.assertEqual(result["python_baseline"], {
            "correct": 11, "total": 18, "accuracy": 11 / 18, "false_accepts": 0, "false_rejects": 7,
        })
        self.assertEqual(result["python_baseline_for_ai_eligible_cases"]["correct"], 7)
        self.assertEqual(result["routes"], {"ambiguous": 14, "match": 2, "mismatch": 2})
        self.assertEqual([row["ai_eligible"] for row in result["matrix"]], [3, 4, 4, 3])
        self.assertEqual(len(result["holdout"]["case_ids"]), 6)
        self.assertEqual(result["api_requests"], 0)
        self.assertTrue(all(row["local_check_correct"] for row in result["cases"] if row["route"] != "ambiguous"))

    def test_reference_check_catches_conflicting_label_and_uncovered_merchant_text(self):
        bundle, _ = load_bundle(BUNDLE)
        case = bundle["golden-development"]["cases"][0]
        label = bundle["answer-key"]["cases"][0]
        sources = {record["source_id"]: record for record in bundle["source-register"]["records"]}
        self.assertEqual(reference_decision(case, label, sources[case["source_id"]], sources), "match")
        with self.assertRaisesRegex(ValueError, "independent reference check"):
            reference_decision(case, {**label, "expected_outcome": "mismatch"}, sources[case["source_id"]], sources)
        changed = {**case, "merchant_value": case["merchant_value"] + " Logistics"}
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            reference_decision(changed, label, sources[case["source_id"]], sources)

    def test_holdout_digest_is_fixed_to_original_v03(self):
        bundle, _ = load_bundle(BUNDLE)
        changed = copy.deepcopy(bundle["golden-development"])
        changed["holdout"]["file_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "holdout reference changed"):
            verify_holdout(changed, BUNDLE)
