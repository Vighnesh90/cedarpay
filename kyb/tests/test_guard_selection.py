"""Current runtime selection must not rewrite historical execution evidence."""
import copy
import json
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI
from streamlit.testing.v1 import AppTest

from kyb.agents import routing_settings, run_stage
from kyb.demo.execution import recorded_run, apply_recording
from kyb.demo.state import DemoSession, AFTER
from kyb.evaluate import workflow_fingerprint
from kyb.tests.test_fraud_evidence import assessment, response, annotated_document


class GuardSelectionTests(unittest.TestCase):
    def test_configured_high_reaches_the_actual_api_request(self):
        with patch.dict('os.environ', {}, clear=True), patch('kyb.agents.load_dotenv'):
            models, efforts = routing_settings()
        requests = []

        def handle(request):
            body = json.loads(request.content)
            requests.append(body)
            self.assertEqual(body['model'], 'gpt-6.2-sol')
            self.assertEqual(body['reasoning']['effort'], 'high')
            reply = response(assessment('LOW')).json()
            reply['model'] = body['model']
            return httpx.Response(200, json=reply)

        with OpenAI(api_key='offline-test', max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            result = run_stage('cedar_guard', client, models['cedar_guard'], {},
                               annotated_document(), effort=efforts['cedar_guard'])
        self.assertEqual(len(requests), 1)
        self.assertEqual(result.output.visual_tampering.risk_level, 'LOW')
        self.assertEqual(result.exchanges[0]['request']['reasoning']['effort'], 'high')

    def test_primary_recordings_keep_medium_and_their_original_results(self):
        for scenario, expected in [('CP-V202', 'verified'), ('CP-V205', 'more_evidence'), ('CP-V206', 'resubmit')]:
            with self.subTest(scenario=scenario):
                case = DemoSession().submit(scenario, AFTER)
                run = recorded_run(scenario, case.intake)
                original_stages = copy.deepcopy(run['stages'])
                self.assertNotEqual(run['workflow_sha256'], workflow_fingerprint())
                request = run['stages']['cedar_guard']['exchanges'][0]['request']
                self.assertEqual(request['model'], 'gpt-6.2-sol')
                self.assertEqual(request['reasoning']['effort'], 'medium')
                with patch('kyb.demo.execution.OpenAI') as sdk:
                    apply_recording(case, run)
                sdk.assert_not_called()
                self.assertEqual(case.outcome, expected)
                self.assertEqual(case.active, expected == 'verified')
                self.assertEqual(case.run['stages'], original_stages)

    def test_lab_selected_header_and_rationale_use_high_archived_metrics(self):
        def render():
            from kyb.agents import routing_settings
            from kyb.phase2_results import guard_results
            from kyb.submission_results import reconciled_report
            models, efforts = routing_settings()
            guard_results(reconciled_report('guard'), route=(models['cedar_guard'], efforts['cedar_guard']))

        app = AppTest.from_function(render, default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertIn('65.35 / 100', app.expander[0].label)
        self.assertIn('Sol (High)', app.expander[0].label)
        self.assertTrue(any('Sol High is recommended' in m.value for m in app.markdown))
        self.assertFalse(any('Keep the configured route' in m.value for m in app.markdown))
        measured = next(d.value for d in app.dataframe if 'Manipulations detected' in d.value.columns)
        high = measured[(measured.Model == 'gpt-6.2-sol') & (measured['Reasoning effort'] == 'high')].iloc[0]
        self.assertEqual(high['Manipulations detected'], '30/50 (60%)')
        self.assertEqual(high['Unmanipulated receipts cleared'], '37/50 (74%)')
        self.assertAlmostEqual(high['P50 (s)'], 6.223)
        self.assertAlmostEqual(high['P90 (s)'], 10.8425)
        self.assertAlmostEqual(high['Estimated US$ per receipt'], .00762218)
