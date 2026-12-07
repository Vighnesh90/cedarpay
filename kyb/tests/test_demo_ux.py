"""Presenter and product flow regressions with no paid execution."""

import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from kyb.agents import StageResult
from kyb.core import decision
from kyb.demo.execution import STAGE_TYPES, LiveJob, recorded_run
from kyb.demo.review import lookup_registry, save_review, supported_registry
from kyb.demo.state import AFTER, BEFORE, LIVE, POLICY, RECORDED, DemoSession, fixture_intake
from kyb.tests.test_demo import enter_source_check
from kyb.submission_smoke import BudgetedResponses, SpendLimit


class DemoUXTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file("kyb/demo_app.py", default_timeout=15).run()

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)

    def has(self, text):
        return any(text in item.proto.body for item in self.app.get("html"))

    def add_document(self):
        self.click("Verify business")
        self.click("Continue to document")
        self.assertFalse(self.has("CP-V202.pdf"))
        self.assertTrue(next(b for b in self.app.button if b.label == "Submit for verification").disabled)
        self.click("Add sample document")
        self.assertTrue(self.has("CP-V202.pdf"))

    def test_manual_approval_updates_merchant_with_incomplete_checks(self):
        self.add_document()
        self.click("Remove document")
        self.assertFalse(self.has("CP-V202.pdf"))
        self.click("Add sample document")
        self.click("Submit for verification")
        self.assertTrue(self.has("24–48 hours"))
        self.assertTrue(self.has("Gross Payment Volume"))
        self.click("Open in Risk Operations")
        self.click("Assign to me")
        self.assertTrue(self.has("Declared details"))
        self.assertTrue(self.has("Constancia de domicilio comercial"))
        self.assertTrue(self.has("Business address certificate"))
        self.assertIn("Is the supporting document expired?", [widget.label for widget in self.app.selectbox])
        self.assertNotIn("Business fields", [tab.label for tab in self.app.tabs])
        self.assertNotIn("Research", [tab.label for tab in self.app.tabs])
        match = next(widget for widget in self.app.selectbox if widget.label == "Legal business name")
        match.select("Matches").run()
        self.click("Save match checks")
        self.assertIn("Match checks saved successfully.", [item.value for item in self.app.success])
        self.app.selectbox(key=match.key).select("Does not match").run()
        self.assertIn("Unsaved changes to match checks.", [item.value for item in self.app.warning])
        choice = next(widget for widget in self.app.selectbox if widget.label == "Verification decision")
        choice.select("human_verified").run()
        self.click("Record reviewer decision")
        case = self.app.session_state["demo-session"].latest("CP-V202", BEFORE)
        self.assertTrue(case.active)
        self.assertTrue(self.has("Recorded decision · Verified by Risk Operations"))
        self.assertEqual(case.reviews[-1]["checks"]["manual_matches"]["legal_name"], "Matches")
        self.assertEqual(case.reviews[-1]["checks"]["manual_matches"]["address"], "Select result")
        self.app.selectbox(key="demo-perspective").select("Merchant").run()
        self.assertTrue(self.has("Your business is verified."))
        self.assertTrue(self.has("Payments enabled"))
        self.assertTrue(self.has("Business verified · payments enabled"))
        self.click("Return to dashboard")
        self.assertNotIn("View verification status", [button.label for button in self.app.button])

    def test_live_single_submission_survives_navigation_and_monitor(self):
        def fake_start(case):
            case.execution = LIVE
            case.job = LiveJob()
            case.job.send("extraction", "started")

        with patch("kyb.demo.merchant.live_blocker", return_value=None), patch(
            "kyb.demo.merchant.start_live", side_effect=fake_start
        ) as start:
            self.app.selectbox(key="demo-workflow").select(AFTER).run()
            modes = self.app.radio(key="demo-execution-mode")
            self.assertEqual(modes.options, ["Recorded Execution", "Live Execution"])
            self.assertFalse(any(box.key == "demo-monitor" for box in self.app.checkbox))
            modes.set_value(LIVE).run()
            self.assertFalse(self.app.checkbox(key="demo-monitor").value)
            self.app.checkbox(key="demo-monitor").check().run()
            self.add_document()
            self.assertFalse(any("authorize" in box.label.lower() for box in self.app.checkbox))
            self.click("Submit for verification")
            demo = self.app.session_state["demo-session"]
            case = demo.latest("CP-V202", AFTER)
            self.assertTrue(self.has("Business verification in progress"))
            self.assertTrue(self.has("Demo Execution Monitor — Presenter Only"))
            self.assertTrue(self.has("CedarLens"))
            self.assertTrue(next(b for b in self.app.button if b.label == "Reset demo").disabled)
            self.click("Return to dashboard")
            self.assertTrue(self.has("Running"))
            self.click("Collapse monitor")
            self.assertFalse(self.has("CedarLens"))
            self.click("Execution monitor")
            self.assertTrue(self.has("CedarLens"))
            self.app.radio(key="demo-execution-mode").set_value(RECORDED).run()
            self.assertFalse(any(box.key == "demo-monitor" for box in self.app.checkbox))
            self.assertFalse(self.has("CedarLens"))
            self.app.selectbox(key="demo-workflow").select(BEFORE).run()
            self.assertIsNone(demo.latest("CP-V202", BEFORE))
            self.app.selectbox(key="demo-workflow").select(AFTER).run()
            case.job.send(None, "failed")
            self.app.run()
            self.assertTrue(self.has("Verification is temporarily unavailable"))
            self.assertFalse(case.active)
            self.assertIsNone(case.job)
            start.assert_called_once_with(case)
            self.app.radio(key="demo-execution-mode").set_value(LIVE).run()
            self.assertTrue(self.has("Failed"))
            self.assertTrue(self.has("Not reached"))
            self.assertTrue(self.has("Final verification decision"))
            self.click("Reset demo")
            self.assertFalse(self.app.session_state["demo-session"].cases)

    def test_live_submission_does_not_require_monitor(self):
        def fake_start(case):
            case.execution = LIVE
            case.job = LiveJob()

        with patch("kyb.demo.merchant.live_blocker", return_value=None), patch(
            "kyb.demo.merchant.start_live", side_effect=fake_start
        ) as start:
            self.app.selectbox(key="demo-workflow").select(AFTER).run()
            self.app.radio(key="demo-execution-mode").set_value(LIVE).run()
            self.add_document()
            self.click("Submit for verification")
            self.assertTrue(self.has("Business verification in progress"))
            self.assertFalse(self.has("Demo Execution Monitor — Presenter Only"))
            start.assert_called_once()
            self.app.checkbox(key="demo-monitor").check().run()
            self.click("Execution monitor")
            self.assertTrue(self.has("Demo Execution Monitor — Presenter Only"))
            start.assert_called_once()

    def test_manual_lookup_grounds_identity_without_transcription(self):
        case = DemoSession().submit("CP-K121", BEFORE)
        enter_source_check(case, kind="address_evidence", issuer="Harbor Municipal Utilities")
        case.checks.pop("fields")
        case.checks["manual_matches"] = {
            "legal_name": "Matches", "registration_number": "Matches",
            "address": "Missing from document", "expiry_date": "No — document is valid.",
        }
        lookup_registry(case)
        self.assertTrue(supported_registry(case))
        self.assertEqual(case.registry["identity_evidence"]["source_sha256"], case.intake.source_hash)

    def test_after_reviewer_cannot_use_manual_demo_bypass(self):
        case = DemoSession().submit("CP-V206", AFTER)
        with self.assertRaises(ValueError):
            save_review(case, "human_verified", "", manual_demo=True)
        self.assertFalse(case.active)

    def test_replacement_keeps_original_evidence_and_requires_attachment(self):
        self.app.selectbox(key="demo-workflow").select(AFTER).run()
        self.app.selectbox(key="demo-scenario").select("CP-V205").run()
        self.click("Verify business")
        self.click("Continue to document")
        self.click("Add sample document")
        self.click("Submit for verification")
        demo = self.app.session_state["demo-session"]
        case = demo.latest("CP-V205", AFTER)
        self.assertEqual(case.outcome, "more_evidence")
        self.click("Replace evidence")
        self.click("Continue to document")
        self.assertTrue(next(b for b in self.app.button if b.label == "Submit for verification").disabled)
        self.app.selectbox(key="demo-scenario").select("CP-V202").run()
        self.add_document()
        self.app.selectbox(key="demo-scenario").select("CP-V205").run()
        self.assertTrue(next(b for b in self.app.button if b.label == "Submit for verification").disabled)
        self.assertIs(demo.latest("CP-V205", AFTER), case)
        self.assertTrue(case.intake.same_evidence(fixture_intake("CP-V205")))

    def test_existing_budget_guard_withholds_requests_before_dispatch(self):
        sdk = Mock()
        budget = BudgetedResponses(sdk, limit=0.000001)
        with self.assertRaises(SpendLimit):
            budget.create(model="gpt-6.2-sol", input="offline budget test", max_output_tokens=1000)
        sdk.responses.create.assert_not_called()
        self.assertEqual(budget.totals()["requests_withheld"], 1)

    def test_recorded_scenario_receipts_preserve_decisions(self):
        for scenario, expected in {
            "CP-V202": "verified", "CP-V203": "verified", "CP-V205": "more_evidence", "CP-V206": "review",
        }.items():
            self.assertEqual(recorded_run(scenario, fixture_intake(scenario))["actual"], expected)

    def test_altered_document_receipt_matches_current_policy_and_merchant_status(self):
        intake = fixture_intake("CP-V206")
        run = recorded_run("CP-V206", intake)
        stages = {key: StageResult(output=STAGE_TYPES[key].model_validate(stage["output"], strict=True))
                  for key, stage in run["stages"].items() if stage.get("output")}
        self.assertEqual(stages["cedar_guard"].output.visual_tampering.risk_level, "HIGH")
        self.assertNotIn("validation", stages)
        self.assertEqual(decision(POLICY, intake.profile, intake.document, stages, run["address"]),
                         ("review", run["reason"]))
        self.app.selectbox(key="demo-workflow").select(AFTER).run()
        self.app.selectbox(key="demo-scenario").select("CP-V206").run()
        for label in ("Verify business", "Continue to document", "Add sample document", "Submit for verification"):
            self.click(label)
        self.assertTrue(self.has("Your evidence is with a specialist"))
        self.assertFalse(self.app.session_state["demo-session"].latest("CP-V206", AFTER).active)


if __name__ == "__main__":
    unittest.main()
