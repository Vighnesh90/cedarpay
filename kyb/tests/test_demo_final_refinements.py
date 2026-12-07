import unittest
from kyb.demo.state import AFTER, BEFORE, DemoSession, fixture_intake
from kyb.demo.execution import recorded_run, apply_recording
from kyb.demo.review import save_review
from kyb.submission_validation import load_panel
from kyb.demo.trace_views import query_strings, payload_items


class DemoFinalRefinements(unittest.TestCase):
    def test_matching_altered_demo_keeps_evaluation_input_and_all_approval_gates(self):
        demo = DemoSession()
        before = demo.submit("CP-V206", BEFORE)
        after = demo.submit("CP-V206", AFTER)
        self.assertTrue(before.intake.same_evidence(after.intake))
        self.assertEqual(before.intake.profile["registration_number"], "CS-75268")
        panel = load_panel(historical=True)["cases"]["CP-V206"]
        self.assertEqual(panel["profile"]["registration_number"], "CS-75206")
        self.assertEqual(before.intake.document.data, panel["source"])
        run = recorded_run("CP-V206", after.intake)
        fields = {row["name"]: row["value"] for row in run["stages"]["extraction"]["output"]["fields"]}
        for name in ("legal_name", "registration_number", "address", "expiry_date"):
            self.assertEqual(after.intake.profile[name], fields[name])
        self.assertEqual(run["stages"]["cedar_guard"]["output"]["visual_tampering"]["risk_level"], "HIGH")
        self.assertNotIn("address_verification", run["stages"])
        self.assertNotIn("validation", run["stages"])
        apply_recording(after, run)
        self.assertEqual(after.outcome, "resubmit")
        self.assertFalse(after.active)
        self.assertEqual(after.verification_seconds, run["latency_ms"] / 1000)
        save_review(before, "human_verified", "Reviewer oversight demonstration.", manual_demo=True)
        self.assertTrue(before.active)
        changed = after.intake.with_details({**after.intake.profile, "registration_number": "CS-75206"})
        self.assertIsNone(recorded_run("CP-V206", changed))

    def test_captured_search_boundaries_have_no_submitted_street_address(self):
        intake = fixture_intake("CP-V205")
        run = recorded_run("CP-V205", intake)
        calls = [item for exchange in run["stages"]["address_verification"]["exchanges"]
                 for item in exchange["response"]["output"] if item["type"] == "web_search_call"]
        queries = query_strings(calls)
        self.assertTrue(queries)
        self.assertNotIn(intake.profile["address"], " ".join(queries))
        self.assertFalse(any(item.get("type") == "input_image" for item in payload_items(calls)))
