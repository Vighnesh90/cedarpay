import unittest

from kyb.cedarlocate_eval import (DEFAULT_DATASET, check_holdout_reference_review,
                                   holdout_reference_packet, holdout_review_cases, load_dataset)


class CedarLocateReferenceReviewTests(unittest.TestCase):
    def setUp(self):
        self.dataset, self.digest = load_dataset(DEFAULT_DATASET)

    def example_completed_packet(self):
        """A synthetic test response, never an independent review artifact."""
        packet = holdout_reference_packet(self.dataset, self.digest)
        packet["reviewer"] = "Test fixture"
        frozen = holdout_review_cases(self.dataset, self.digest)
        for row in packet["cases"]:
            case = frozen[row["review_id"]]
            row.update(status=case["expected_status"], address=case["reference_address"],
                       source_urls=["https://example.org/reference"], rationale="Test fixture")
        return packet

    def test_packet_excludes_expected_addresses_outcomes_and_source_links(self):
        packet = holdout_reference_packet(self.dataset, self.digest)
        self.assertEqual(len(packet["cases"]), 6)
        for row in packet["cases"]:
            self.assertEqual(set(row), {"review_id", "merchant", "status", "address", "source_urls", "rationale"})
            self.assertRegex(row["review_id"], r"^[0-9a-f]{12}$")
            self.assertIsNone(row["status"])
            self.assertIsNone(row["address"])
            self.assertEqual(row["source_urls"], [])

    def test_verifier_reports_disagreement_without_revising_reference(self):
        packet = self.example_completed_packet()
        check = check_holdout_reference_review(self.dataset, self.digest, packet)
        self.assertTrue(check["reference_agreement"])
        row = packet["cases"][0]
        row["address"] = "1 Example Street"
        check = check_holdout_reference_review(self.dataset, self.digest, packet)
        self.assertFalse(check["reference_agreement"])
        self.assertEqual(check["disagreements"], [holdout_review_cases(self.dataset, self.digest)[row["review_id"]]["id"]])

    def test_verifier_rejects_incomplete_review_or_changed_query(self):
        packet = holdout_reference_packet(self.dataset, self.digest)
        packet["reviewer"] = "Test fixture"
        with self.assertRaisesRegex(ValueError, "Complete"):
            check_holdout_reference_review(self.dataset, self.digest, packet)
        packet = self.example_completed_packet()
        packet["cases"][0]["merchant"] = {"legal_name": "Different query"}
        with self.assertRaisesRegex(ValueError, "differs"):
            check_holdout_reference_review(self.dataset, self.digest, packet)
