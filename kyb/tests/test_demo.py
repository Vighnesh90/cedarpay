"""Regression coverage for receipt binding, case state, and manual verification gates."""

import time
import unittest
from unittest.mock import patch

from kyb.demo.execution import (LiveJob, apply_recording, poll_live, public_reference_run, recorded_run,
                                start_live, validate_recorded_stage, web_calls)
from kyb.demo.review import approval_issues, lookup_registry, save_review
from kyb.demo.state import AFTER, BEFORE, LIVE, POLICY, PROFILES, DemoSession, fixture_intake
from kyb.display_text import decision_text, integrity_text
from kyb.submission_validation import PUBLIC_REFERENCE_CASE
from kyb.tests.test_kyb import address_stages


def enter_source_check(case, *, kind, issuer, language="English"):
    case.checks["document"] = {
        "kind": kind, "issuer": issuer, "language": language, "jurisdiction": "US",
        "visual": "No unresolved visual concerns", "confirmed": True,
    }
    case.checks["fields"] = case.intake.profile.copy()


class DemoReplay(unittest.TestCase):
    def test_recorded_assessments_use_professional_display_text(self):
        intake = fixture_intake("CP-V202")
        run = recorded_run("CP-V202", intake)
        decision = run["stages"]["decision"]["output"]["rationale"]
        visual = run["stages"]["cedar_guard"]["output"]["visual_tampering"]
        self.assertIn("fictional US policy", decision)
        self.assertEqual(decision_text(decision),
                         "All required document, evidence and matching checks passed under the applicable verification policy.")
        self.assertIn("synthetic-sample label", visual["rationale"])
        self.assertIn("no visible overlays", integrity_text(visual["rationale"]))
        self.assertNotIn("synthetic-sample label", integrity_text(visual["rationale"]))
        self.assertEqual(visual["risk_level"], "LOW")

    def test_integrity_display_preserves_findings_around_label_commentary(self):
        rationale = (
            "The registration field shows an overlay. The synthetic-example label is not evidence of tampering. "
            "The underlying value is unreadable."
        )
        self.assertEqual(integrity_text(rationale),
                         "The registration field shows an overlay. The underlying value is unreadable.")
        self.assertEqual(integrity_text("The label covers the registration value."),
                         "The label covers the registration value.")

    def test_scenario_uses_same_document_and_receipt_keeps_observed_outcome(self):
        demo = DemoSession()
        before = demo.submit("CP-K102", BEFORE)
        after = demo.submit("CP-K102", AFTER)
        self.assertTrue(before.intake.same_evidence(after.intake))
        run = recorded_run("CP-K102", after.intake)
        self.assertEqual(run["actual"], "review")
        self.assertEqual(run["stages"]["validation"]["tool_result"]["outcome"], "match")
        apply_recording(after, run)
        self.assertEqual(before.outcome, "pending")
        self.assertFalse(after.active)

    def test_replay_cannot_be_used_with_edited_fields_or_a_different_document(self):
        original = fixture_intake("CP-K103")
        modified = original.with_details({**original.profile, "address": "1 Unknown Way"})
        replacement = original.with_document("replacement.pdf", fixture_intake("CP-K126").document.data)
        self.assertIsNotNone(recorded_run("CP-K103", original))
        self.assertIsNone(recorded_run("CP-K103", modified))
        self.assertIsNone(recorded_run("CP-K103", replacement))
        self.assertIsNone(recorded_run("CP-K106", fixture_intake("CP-K106")))

    def test_malformed_archived_output_does_not_become_a_finding(self):
        stage = validate_recorded_stage("cedar_guard", {"output": {"nonsense": True}})
        self.assertIsNone(stage["output"])
        self.assertIn("contract", stage["error"])

    def test_recorded_hosted_panel_does_not_invent_tool_execution(self):
        run = recorded_run("CP-K121", fixture_intake("CP-K121"))
        self.assertNotIn("address_verification", run["stages"])
        self.assertEqual(run["actual"], "review")

    def test_execution_failure_keeps_case_unverified(self):
        after = DemoSession().submit("CP-K102", AFTER)
        after.job = LiveJob()
        after.execution = LIVE
        after.job.send("extraction", "started")
        self.assertFalse(poll_live(after))
        after.job.send(None, "failed")
        self.assertTrue(poll_live(after))
        self.assertEqual(after.outcome, "error")
        self.assertIsNone(after.job)
        self.assertFalse(after.active)

    def test_live_adapter_uses_real_policy_with_mocked_model_results(self):
        demo = DemoSession()
        scenario = "CP-K102"
        profile = PROFILES[scenario]
        demo.drafts[scenario] = demo.draft(scenario).with_details(profile)
        case = demo.submit(scenario, AFTER)
        fixtures = address_stages(profile)
        with (patch("kyb.demo.execution.live_ready", return_value=True),
              patch("kyb.demo.execution.OpenAI"),
              patch("kyb.demo.execution.run_stage", side_effect=lambda name, *args, **kwargs: fixtures[name]) as attempts):
            start_live(case)
            deadline = time.monotonic() + 5
            while case.job and time.monotonic() < deadline:
                poll_live(case)
                time.sleep(.01)
        self.assertIsNone(case.job)
        self.assertTrue(case.active)
        self.assertEqual(case.run["stages"]["decision"]["output"]["disposition"], "verified")
        self.assertCountEqual([call.args[0] for call in attempts.call_args_list], ["extraction", "cedar_guard"])
        self.assertIn(("decision", "completed"), [(event["stage"], event["state"]) for event in case.events])

    def test_genuine_approval_passes_an_independent_current_policy_check(self):
        case = DemoSession().submit("CP-V202", AFTER)
        run = recorded_run("CP-V202", case.intake)
        self.assertEqual(run["actual"], "verified")
        with patch("kyb.demo.execution.OpenAI") as sdk:
            apply_recording(case, run)
        sdk.assert_not_called()
        self.assertTrue(case.active)
        self.assertEqual(case.run["replay_policy"]["outcome"], "verified")
        self.assertNotEqual(case.run["workflow_sha256"], case.run["replay_policy"]["workflow_sha256"])

    def test_stale_approval_that_fails_the_current_policy_does_not_activate(self):
        case = DemoSession().submit("CP-V202", AFTER)
        run = recorded_run("CP-V202", case.intake)
        with patch("kyb.demo.execution.decision", return_value=("resubmit", "Document expired.")):
            apply_recording(case, run)
        self.assertFalse(case.active)
        self.assertEqual(case.run["actual"], "verified")
        self.assertEqual(case.run["replay_policy"]["outcome"], "resubmit")

    def test_public_benchmark_cannot_use_validation_policy_to_enable_payments(self):
        case = DemoSession().submit(PUBLIC_REFERENCE_CASE, AFTER)
        run = recorded_run(PUBLIC_REFERENCE_CASE, case.intake)
        with patch("kyb.demo.execution.decision", side_effect=[
            ("verified", "Matched under the evaluation rule."),
            ("resubmit", "The registration number does not match the allowed registry format."),
        ]) as decide:
            apply_recording(case, run)
        self.assertEqual(decide.call_count, 2)
        self.assertIs(decide.call_args.args[0], POLICY)
        self.assertFalse(case.active)
        self.assertEqual(case.run["replay_policy"]["policy_version"], POLICY["version"])
        with self.assertRaisesRegex(ValueError, "Use Recorded Execution"):
            start_live(case)

    def test_hosted_execution_retains_the_abstention_and_public_reference(self):
        case = DemoSession().submit("CP-V205", AFTER)
        run = recorded_run("CP-V205", case.intake)
        self.assertGreater(len(web_calls(run["stages"]["address_verification"]["exchanges"])), 0)
        apply_recording(case, run)
        self.assertEqual(case.outcome, "more_evidence")
        self.assertFalse(case.active)
        public = public_reference_run()
        self.assertEqual(public["actual"], "review")
        self.assertIn("validation-only", public["policy_version"])
        self.assertGreater(len(web_calls(public["stages"]["address_verification"]["exchanges"])), 0)
        followup = public_reference_run(followup=True)
        self.assertEqual(followup["actual"], "review")
        self.assertNotEqual(followup["workflow_sha256"], public["workflow_sha256"])
        self.assertGreater(len(web_calls(followup["stages"]["address_verification"]["exchanges"])), 0)


class ManualReview(unittest.TestCase):
    def test_only_completed_independent_review_enables_payments(self):
        case = DemoSession().submit("CP-K103", BEFORE)
        with self.assertRaises(ValueError):
            save_review(case, "human_verified", "Confirm merchant submission")
        enter_source_check(case, kind="address_evidence", issuer="Harbor Municipal Utilities", language="Spanish")
        self.assertIn("Record the reviewed English translation and its source page.", approval_issues(case))
        case.checks["translation"] = {
            "page": 1, "original": "Constancia de domicilio comercial",
            "english": "Business address attestation", "reviewed_by": "Alex Rivera",
        }
        self.assertEqual(approval_issues(case), [])
        save_review(case, "human_verified", "Read page 1, confirmed issuer and matched all four source fields.")
        self.assertTrue(case.active)
        self.assertEqual(case.reviews[0]["reviewer"], case.assignee)
        self.assertEqual(case.reviews[0]["source_sha256"], case.intake.source_hash)

    def test_human_checks_block_conflicting_registration_and_expired_or_unsupported_evidence(self):
        for scenario, kind, issuer, issue in (
            ("CP-K104", "registration_certificate", "Cedar State Business Registry", "Resolve conflicting printed registration numbers."),
            ("CP-K126", "registration_certificate", "Cedar State Business Registry", "Resolve conflicting printed registration numbers."),
            ("CP-K111", "address_evidence", "Cedar State Business Registry", "The source document has expired."),
            ("CP-K106", "other", "Cedar State Business Registry", "Confirm an eligible document type and issuing authority."),
        ):
            with self.subTest(scenario=scenario):
                case = DemoSession().submit(scenario, BEFORE)
                enter_source_check(case, kind=kind, issuer=issuer)
                self.assertIn(issue, approval_issues(case))
                self.assertFalse(case.active)

    def test_manual_lookup_requires_review_and_accepted_same_entity_evidence(self):
        case = DemoSession().submit("CP-K121", BEFORE)
        with self.assertRaises(ValueError):
            lookup_registry(case)
        enter_source_check(case, kind="address_evidence", issuer="Harbor Municipal Utilities")
        case.checks["fields"].update(address="", address_absent=True)
        lookup_registry(case)
        self.assertFalse(case.registry["accepted"])
        self.assertIn("Record source evidence for registered business address.", approval_issues(case))
        case.registry["accepted"] = True
        self.assertEqual(approval_issues(case), [])

    def test_replacement_creates_new_case_without_changing_original_intake(self):
        demo = DemoSession()
        original = demo.submit("CP-K111", BEFORE)
        save_review(original, "resubmit", "Document expired")
        key = ("CP-K111", BEFORE)
        demo.editing.add(key)
        demo.drafts[key[0]] = original.intake.with_document("replacement.pdf", fixture_intake("CP-K103").document.data)
        updated = demo.submit(*key)
        self.assertNotEqual(updated.intake.source_hash, original.intake.source_hash)
        self.assertNotEqual(updated.id, original.id)
        self.assertEqual(original.outcome, "resubmit")
        self.assertEqual(updated.outcome, "pending")


if __name__ == "__main__":
    unittest.main()
