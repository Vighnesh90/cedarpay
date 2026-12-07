"""Presenter and product flow regressions with no paid execution."""

import unittest
from threading import Event
from time import monotonic
from unittest.mock import MagicMock, Mock, patch

import httpx
from openai import APITimeoutError
from streamlit.testing.v1 import AppTest

from kyb.agents import AddressVerification, StageResult, run_stage
from kyb.core import decision
from kyb.demo.execution import STAGE_TYPES, LiveJob, recorded_run
from kyb.demo.review import lookup_registry, save_review, supported_registry
from kyb.demo.state import ADDRESS_EVIDENCE, AFTER, BEFORE, DOCUMENT_EVIDENCE, LIVE, POLICY, RECORDED, DemoSession, fixture_intake
from kyb.demo_app import watch_executions
from kyb.tests.test_demo import enter_source_check
from kyb.submission_smoke import BudgetedResponses, SpendLimit
from kyb.submission_validation import PUBLIC_REFERENCE_CASE


ADDRESS_DESCRIPTION = "Please submit a current document showing your registered business address to complete your business verification."
DOCUMENT_DESCRIPTION = "Please submit a valid, current business document to complete your business verification."


class DemoUXTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file("kyb/demo_app.py", default_timeout=15).run()

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)

    def has(self, text):
        return any(text in item.proto.body for item in self.app.get("html"))

    def assert_replacement_banner(self, description):
        banners = [item.proto.body for item in self.app.get("html") if 'class="cedar-notice-copy' in item.proto.body]
        self.assertEqual(len(banners), 1)
        for text in ("Action required", "Additional verification required", description):
            self.assertIn(text, banners[0])
        self.assertNotIn(DOCUMENT_DESCRIPTION if description == ADDRESS_DESCRIPTION else ADDRESS_DESCRIPTION, banners[0])
        buttons = [button.label for button in self.app.button]
        self.assertEqual(buttons.count("Verify business"), 1)
        self.assertNotIn("Replace evidence", buttons)
        self.assertNotIn("Open in Risk Operations", buttons)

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
        self.assertTrue(self.has("<h1>Home</h1>"))
        self.assertTrue(self.has("Business verification in progress"))
        self.assertTrue(self.has("24–48 hours"))
        self.assertTrue(self.has("Gross Payment Volume"))
        self.assertFalse(self.has('class="cedar-notice-copy'))
        self.assertIn("Demo navigation", [caption.value for caption in self.app.caption])
        self.assertNotIn("Return to dashboard", [button.label for button in self.app.button])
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
        for page in ("Home", "Payments"):
            self.app.radio(key="demo-merchant-nav").set_value(page).run()
            self.assertTrue(self.has(f"<h1>{page}</h1>"))
            self.assertTrue(self.has("Payments enabled"))
            actions = {button.label for button in self.app.button}
            self.assertTrue(actions.isdisjoint({"Return to dashboard", "Open in Risk Operations",
                                                "View verification status", "Verify business"}))
        self.app.selectbox(key="demo-perspective").select("Risk Operations").run()
        self.app.radio(key="demo-risk-nav").set_value("Case workbench").run()
        self.assertTrue(self.has("Recorded decision · Verified by Risk Operations"))

    def test_reviewer_replacement_banner_follows_the_recorded_reason(self):
        for workflow, evidence_reason, description in (
            (BEFORE, DOCUMENT_EVIDENCE, DOCUMENT_DESCRIPTION),
            (BEFORE, ADDRESS_EVIDENCE, ADDRESS_DESCRIPTION),
            (AFTER, ADDRESS_EVIDENCE, ADDRESS_DESCRIPTION),
        ):
            with (self.subTest(workflow=workflow, reason=evidence_reason),
                  patch("kyb.demo.workbench.st.segmented_control", return_value="Review checks")):
                self.app = AppTest.from_file("kyb/demo_app.py", default_timeout=15).run()
                self.app.selectbox(key="demo-workflow").select(workflow).run()
                self.app.selectbox(key="demo-scenario").select("CP-V205").run()
                self.click("Verify business")
                values = {"Legal business name": "Juniper Tide Logistics LLC",
                          "Registered business address": "409 Current Lane, Portland, OR 97205"}
                for widget in self.app.text_input:
                    if widget.label in values:
                        widget.set_value(values[widget.label])
                for button in ("Continue to document", "Add sample document", "Submit for verification",
                               "Open in Risk Operations", "Assign to me"):
                    self.click(button)
                if workflow == BEFORE:
                    next(widget for widget in self.app.selectbox if widget.label == "Registered business address"
                         ).select("Missing from document").run()
                    self.click("Save match checks")
                next(widget for widget in self.app.selectbox if widget.label == "Verification decision"
                     ).select("resubmit").run()
                next(widget for widget in self.app.selectbox if widget.label == "Reason for replacement"
                     ).select(evidence_reason).run()
                next(widget for widget in self.app.text_area if widget.label == "Reviewer rationale"
                     ).set_value("Reviewed the available evidence.")
                self.click("Record reviewer decision")
                case = self.app.session_state["demo-session"].latest("CP-V205", workflow)
                self.assertEqual(case.reviews[-1]["replacement_reason"], evidence_reason)
                self.app.selectbox(key="demo-perspective").select("Merchant").run()
                self.assert_replacement_banner(description)
                self.click("Verify business")
                self.assertEqual({widget.label: widget.value for widget in self.app.text_input if widget.label in values},
                                 values)

    def test_specialist_review_keeps_the_demo_navigation_shortcut(self):
        self.app.selectbox(key="demo-workflow").select(AFTER).run()
        self.click("Verify business")
        next(field for field in self.app.text_input if field.label == "Legal business name").set_value("Mar Azul Stationery")
        self.click("Continue to document")
        self.click("Add sample document")
        self.click("Submit for verification")
        case = self.app.session_state["demo-session"].latest("CP-V202", AFTER)
        self.assertEqual(case.outcome, "review")
        self.assertTrue(self.has("Your evidence is with a specialist"))
        self.assertFalse(self.has('class="cedar-notice-copy'))
        self.assertIn("Demo navigation", [caption.value for caption in self.app.caption])
        self.click("Open in Risk Operations")
        self.assertEqual(self.app.selectbox(key="demo-perspective").value, "Risk Operations")
        self.assertTrue(self.has("Human review required"))

    def test_public_registry_scenario_replays_the_original_specialist_outcome(self):
        self.app.selectbox(key="demo-workflow").select(AFTER).run()
        scenarios = self.app.selectbox(key="demo-scenario")
        self.assertIn("Missing street address", scenarios.options)
        self.assertIn("Public registry lookup · Columbia Sportswear", scenarios.options)
        scenarios.select(PUBLIC_REFERENCE_CASE).run()
        self.assertTrue(self.has("Columbia Sportswear Company"))
        self.app.radio(key="demo-execution-mode").set_value(LIVE).run()
        for label in ("Verify business", "Continue to document", "Add sample document"):
            self.click(label)
        self.assertTrue(self.has("CP-V204.pdf"))
        self.assertTrue(next(b for b in self.app.button if b.label == "Submit for verification").disabled)
        self.assertIn("Use Recorded Execution for the Columbia Sportswear benchmark.",
                      self.app.info[0].value)
        self.app.radio(key="demo-execution-mode").set_value(RECORDED).run()
        with patch("kyb.demo.execution.OpenAI") as sdk:
            self.click("Submit for verification")
        sdk.assert_not_called()
        demo = self.app.session_state["demo-session"]
        case = demo.latest(PUBLIC_REFERENCE_CASE, AFTER)
        self.assertEqual(case.intake.source_hash, case.run["document_sha256"])
        self.assertEqual(case.run["actual"], "review")
        self.assertEqual(case.outcome, "review")
        self.assertIn("validation-only", case.run["replay_policy"]["policy_version"])
        self.assertTrue(self.has("Your evidence is with a specialist"))
        self.assertIsNone(demo.latest("CP-V205", AFTER))
        self.click("Open in Risk Operations")
        self.assertTrue(self.has("Human review required"))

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
            self.assertTrue(self.has("<h1>Home</h1>"))
            self.assertTrue(self.has("Business verification in progress"))
            self.assertTrue(self.has("Demo Execution Monitor — Presenter Only"))
            self.assertNotIn("Open in Risk Operations", [button.label for button in self.app.button])
            self.assertTrue(self.has("CedarLens"))
            self.assertTrue(next(b for b in self.app.button if b.label == "Reset demo").disabled)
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

    def test_live_address_search_remains_visible_across_reruns_and_applies_outcome(self):
        intake = fixture_intake("CP-V205")
        archive = recorded_run("CP-V205", intake)
        outcomes = {
            "found": ("verified", "Your business is verified."),
            "not_found": ("more_evidence", "Additional verification required"),
            "timeout": ("review", "Your evidence is with a specialist"),
            "failed": ("error", "Verification is temporarily unavailable"),
        }
        for response, (outcome, banner) in outcomes.items():
            with self.subTest(response=response):
                search_started, release_search = Event(), Event()
                sdk = MagicMock()
                sdk.__enter__.return_value = sdk

                def handle_stage(name, *args, **kwargs):
                    if name == "address_verification":
                        search_started.set()
                        if not release_search.wait(10):
                            raise RuntimeError("The test did not release the search")
                        if response == "failed":
                            raise RuntimeError("Mocked background failure")
                        if response == "timeout":
                            request = httpx.Request("POST", "https://example.invalid")
                            exchange = Mock(side_effect=APITimeoutError(request=request))
                            return run_stage(name, *args, exchange_runner=exchange, **kwargs)
                        if response == "found":
                            address = intake.profile["address"]
                            return StageResult(output=AddressVerification(status="found", address=address,
                                                                            rationale="Mocked trusted receipt."),
                                               tool_result={**kwargs["authorized_address"], "address": address,
                                                            "source": "Test fixture", "routing": "match",
                                                            "status": "found", "trusted": True})
                    stage = archive["stages"][name]
                    return StageResult(output=STAGE_TYPES[name].model_validate(stage["output"], strict=True),
                                       tool_result=stage["tool_result"], latency_ms=stage["latency_ms"])

                with (patch("kyb.demo.merchant.live_blocker", return_value=None),
                      patch("kyb.demo.execution.live_ready", return_value=True),
                      patch("kyb.demo.execution.OpenAI", return_value=sdk),
                      patch("kyb.demo.execution.run_stage", side_effect=handle_stage) as stages):
                    try:
                        self.app = AppTest.from_file("kyb/demo_app.py", default_timeout=15).run()
                        self.app.selectbox(key="demo-workflow").select(AFTER).run()
                        self.app.selectbox(key="demo-scenario").select("CP-V205").run()
                        self.app.radio(key="demo-execution-mode").set_value(LIVE).run()
                        self.app.checkbox(key="demo-monitor").check().run()
                        for label in ("Verify business", "Continue to document", "Add sample document",
                                      "Submit for verification"):
                            self.click(label)
                        self.assertTrue(search_started.wait(5))
                        self.app.run()
                        case = self.app.session_state["demo-session"].latest("CP-V205", AFTER)
                        self.assertTrue(self.has("CedarLocate</strong><span class=\"cedar-badge blue\">Running"))
                        self.assertTrue(self.has("<h1>Home</h1>"))
                        self.click("Collapse monitor")
                        for page in ("Payments", "Transactions", "Home"):
                            self.app.radio(key="demo-merchant-nav").set_value(page).run()
                            self.assertFalse(self.app.exception)
                        self.assertTrue(self.has("Business verification in progress"))
                        self.click("Execution monitor")
                        self.assertTrue(self.has("CedarLocate</strong><span class=\"cedar-badge blue\">Running"))
                        self.assertIsNotNone(case.job)
                        release_search.set()
                        deadline = monotonic() + 5
                        while case.job and monotonic() < deadline:
                            self.app.run()
                        self.assertIsNone(case.job)
                        self.assertFalse(self.app.exception)
                        self.assertTrue(self.has(banner))
                        if response == "not_found":
                            self.assert_replacement_banner(ADDRESS_DESCRIPTION)
                        self.assertTrue(self.has("Final verification decision"))
                        self.assertEqual(case.run["actual"], outcome)
                        self.assertEqual(case.active, outcome == "verified")
                        if response == "timeout":
                            self.assertIn("APITimeoutError", case.run["stages"]["address_verification"]["error"])
                        locate_calls = [call for call in stages.call_args_list if call.args[0] == "address_verification"]
                        self.assertEqual(len(locate_calls), 1)
                        sdk.responses.create.assert_not_called()
                    finally:
                        release_search.set()

    def test_cedarlocate_progress_refreshes_the_panel_without_rerunning_the_page(self):
        demo = DemoSession()
        case = demo.submit("CP-V205", AFTER)
        case.job = LiveJob()
        with (patch("kyb.demo_app.st.fragment", side_effect=lambda **_: lambda render: render) as fragment,
              patch("kyb.demo_app.execution_monitor") as render,
              patch("kyb.demo_app.st.rerun") as rerun):
            case.job.send("address_verification", "started")
            watch_executions(demo, monitor_case=case)
            fragment.assert_called_once_with(run_every=.5)
            render.assert_called_once_with(case)
            rerun.assert_not_called()
            self.assertEqual(case.events[-1]["stage"], "address_verification")
            case.job.send(None, "failed")
            watch_executions(demo, monitor_case=case)
            rerun.assert_called_once_with()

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
        self.assertNotIn("Open in Risk Operations", [button.label for button in self.app.button])
        self.assertTrue(self.has("<h1>Home</h1>"))
        self.assert_replacement_banner(ADDRESS_DESCRIPTION)
        self.app.radio(key="demo-merchant-nav").set_value("Payments").run()
        self.assert_replacement_banner(ADDRESS_DESCRIPTION)
        self.click("Verify business")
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
        self.assertEqual(run["actual"], "review")
        self.assertEqual(decision(POLICY, intake.profile, intake.document, stages, run["address"])[0], "resubmit")
        self.app.selectbox(key="demo-workflow").select(AFTER).run()
        self.app.selectbox(key="demo-scenario").select("CP-V206").run()
        for label in ("Verify business", "Continue to document", "Add sample document", "Submit for verification"):
            self.click(label)
        self.assertTrue(self.has("<h1>Home</h1>"))
        self.assert_replacement_banner(DOCUMENT_DESCRIPTION)
        demo = self.app.session_state["demo-session"]
        case = demo.latest("CP-V206", AFTER)
        self.assertEqual(case.run["actual"], "review")
        self.assertEqual(case.run["replay_policy"]["outcome"], "resubmit")
        self.assertFalse(case.active)
        self.click("Verify business")
        self.assertTrue(self.has("Business information"))
        self.assertIs(demo.latest("CP-V206", AFTER), case)


if __name__ == "__main__":
    unittest.main()
