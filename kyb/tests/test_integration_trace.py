import unittest
from unittest.mock import patch
from kyb.demo.state import DemoSession, AFTER
from kyb.demo.execution import recorded_run, apply_recording, stages_for
from kyb.demo.trace_views import processing_kind, readable_payload, customer_data_boundaries


class IntegrationTraceTests(unittest.TestCase):
    def test_distinguishes_recorded_local_skipped_and_missing_telemetry(self):
        case = DemoSession().submit('CP-V202', AFTER)
        apply_recording(case, recorded_run('CP-V202', case.intake))
        stages = stages_for(case)
        self.assertEqual(processing_kind(case, 'extraction', stages), 'Model request captured')
        self.assertEqual(processing_kind(case, 'validation', stages), 'Deterministic Python processing')
        self.assertEqual(processing_kind(case, 'decision', stages), 'Deterministic Python processing')
        self.assertEqual(processing_kind(case, 'address_verification', stages), 'Skipped by workflow')
        self.assertEqual(processing_kind(case, 'extraction', {}), 'Telemetry unavailable')
        damaged = {'validation': {'output': {'fields': []}, 'tool_result': {'contract': 'hybrid', 'fields': [{'route': 'ambiguous'}]}}}
        self.assertEqual(processing_kind(case, 'validation', damaged), 'Telemetry unavailable')

    def test_missing_input_capture_is_unknown_not_withheld(self):
        case = DemoSession().submit('CP-V202', AFTER)
        with patch('kyb.demo.trace_views.st'), patch('kyb.demo.trace_views.table') as table:
            customer_data_boundaries(case, {'extraction': {'exchanges': [{'response': {'status': 'completed'}}]}})
            row = table.call_args.args[1][0]
            self.assertIn('incomplete', row[1])
            self.assertEqual(row[2], 'Unknown')
            self.assertEqual(table.call_args.args[0], ('Stage', 'Sent to the model', 'Confirmed exclusions'))

    def test_nested_response_is_readable_without_raw_json(self):
        with patch('kyb.demo.trace_views.st') as st, patch('kyb.demo.trace_views.table') as table:
            readable_payload({'fields': [{'name': 'address', 'value': '1 Main Street', 'evidence': {'page': 1}}]})
            self.assertTrue(any(('Value', '1 Main Street') in call.args[1] for call in table.call_args_list))
            st.json.assert_not_called()
