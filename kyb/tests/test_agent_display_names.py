"""UI aliases must not change captured agent identities or evaluation evidence."""

import copy
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from kyb.demo.execution import STAGE_TITLES, apply_recording, recorded_run
from kyb.demo.state import AFTER, LIVE, RECORDED, DemoSession
from kyb.demo_app import DEMO_SCENARIOS
from kyb.display_text import agent_display_text


class AgentDisplayNameTests(unittest.TestCase):
    def test_historical_metric_label_does_not_change_its_key_or_measurement(self):
        metrics = {"CedarGuard · visual tampering classification": [7, 9]}
        before = copy.deepcopy(metrics)
        rows = [{"Metric": agent_display_text(name), "Score": value} for name, value in metrics.items()]
        self.assertEqual(rows, [{"Metric": "Guard · visual tampering classification", "Score": [7, 9]}])
        self.assertEqual(metrics, before)
        self.assertEqual(agent_display_text("CedarPay uses CedarLens, CedarGuard, CedarLocate and CedarMatch."),
                         "CedarPay uses Lens, Guard, Locate and Match.")
        self.assertEqual(agent_display_text("cedar_guard CedarGuard_v1"), "cedar_guard CedarGuard_v1")

    def test_all_demo_scenarios_use_short_names_without_rewriting_receipts(self):
        def render(case):
            from kyb.demo.evidence import agent_findings, trace
            from kyb.demo.monitor import execution_monitor
            agent_findings(case, lambda: None)
            execution_monitor(case)
            trace(case)

        names = ["Lens", "Guard", "Locate", "Match", "Verification Decision Engine"]
        self.assertEqual([STAGE_TITLES[key] for key in
                          ("extraction", "cedar_guard", "address_verification", "validation", "decision")], names)
        for scenario in DEMO_SCENARIOS:
            for mode in (RECORDED, LIVE):
                with self.subTest(scenario=scenario, mode=mode), patch("kyb.demo.execution.OpenAI") as sdk:
                    case = DemoSession().submit(scenario, AFTER)
                    apply_recording(case, copy.deepcopy(recorded_run(scenario, case.intake)))
                    # Exercise the live rendering path with saved findings, never provider calls.
                    case.execution = mode
                    case.run["mode"] = mode
                    before = copy.deepcopy(case.run)
                    app = AppTest.from_function(render, args=(case,), default_timeout=20).run()
                    self.assertFalse(app.exception)
                    self.assertEqual(app.selectbox[0].options, names)
                    for name in names:
                        self.assertIn(name, [expander.label for expander in app.expander])
                    body = " ".join(item.proto.body for item in app.get("html"))
                    for name in names[:4]:
                        self.assertIn(f"<strong>{name}</strong>", body)
                    for legacy in ("CedarLens", "CedarGuard", "CedarLocate", "CedarMatch"):
                        self.assertNotIn(legacy, body)
                    # Full prompts stay in unchanged receipts, outside the primary trace presentation.
                    instructions = [exchange["request"]["instructions"]
                                    for stage in before["stages"].values()
                                    for exchange in stage.get("exchanges", [])
                                    if exchange.get("request", {}).get("instructions")]
                    shown = [item.value for item in app.text]
                    for prompt in instructions:
                        self.assertNotIn(prompt, shown)
                    self.assertEqual(case.run, before)
                    sdk.assert_not_called()

    def test_live_error_summary_uses_alias_but_keeps_original_error(self):
        def render(case):
            from kyb.demo.monitor import execution_monitor
            from kyb.demo.trace_views import request_response_tracing
            execution_monitor(case)
            request_response_tracing(case, case.run["stages"])

        case = DemoSession().submit("CP-V202", AFTER)
        apply_recording(case, copy.deepcopy(recorded_run("CP-V202", case.intake)))
        case.execution = LIVE
        stage = case.run["stages"]["cedar_guard"]
        stage["error"] = "CedarGuard cited invalid or unavailable page evidence."
        stage["output"] = None
        app = AppTest.from_function(render, args=(case,), default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("CedarGuard cited invalid or unavailable page evidence." in str(item.value) for item in app.json))
        self.assertTrue(any("Guard cited invalid or unavailable page evidence." in item.proto.body
                            for item in app.get("html")))
        self.assertEqual(stage["error"], "CedarGuard cited invalid or unavailable page evidence.")
