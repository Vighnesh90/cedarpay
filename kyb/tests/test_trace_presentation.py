"""Presentation-only contracts; captured execution data is never rewritten or rerun."""
import copy
import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from kyb.demo.execution import apply_recording, recorded_run, stages_for
from kyb.demo.state import AFTER, BEFORE, DemoSession
from kyb.demo.trace_views import (boundary_rows, field_rows, request_response_tracing,
                                  source_facts, STAGES, processing_kind)


def recorded(scenario='CP-V205'):
    demo = DemoSession()
    case = demo.submit(scenario, AFTER)
    apply_recording(case, copy.deepcopy(recorded_run(scenario, case.intake)))
    return demo, case


def render_trace(case, stages):
    from kyb.demo.trace_views import request_response_tracing
    request_response_tracing(case, stages)


def render_details(run, requests):
    from kyb.demo.evidence import technical_details
    technical_details(run, requests)


def body(app):
    return ' '.join([item.proto.body for item in app.get('html')] +
                    [item.value for kind in (app.markdown, app.text, app.warning) for item in kind] + [str(item.value) for item in app.json])


class TracePresentationTests(unittest.TestCase):
    def test_five_stages_with_request_response_pairs_and_unchanged_receipts_on_reruns(self):
        for scenario in ('CP-V202', 'CP-V205', 'CP-V206', 'CP-V203'):
            with self.subTest(scenario=scenario), patch('kyb.demo.execution.run_stage') as execute:
                _, case = recorded(scenario)
                stages = stages_for(case)
                before = copy.deepcopy(case.run)
                app = AppTest.from_function(render_trace, args=(case, stages)).run()
                for _ in range(2):
                    app.run()
                self.assertFalse(app.exception)
                self.assertEqual([item.label for item in app.expander if item.label not in ("Request", "Response", "Inputs", "Outputs")],
                                 ['Lens', 'Guard', 'Locate', 'Match', 'Verification Decision Engine'])
                self.assertTrue(app.json)
                shown = body(app)
                self.assertNotIn('Task and inputs', shown)
                self.assertNotIn('Result and next step', shown)
                for stage in stages.values():
                    for exchange in stage.get('exchanges', []):
                        prompt = exchange.get('request', {}).get('instructions')
                        if prompt:
                            self.assertTrue(any(json.loads(item.value).get("instructions") == prompt for item in app.json if isinstance(json.loads(item.value), dict)))
                self.assertEqual(case.run, before)
                execute.assert_not_called()

    def test_boundary_images_partial_and_missing_inputs_never_prove_exclusion(self):
        _, case = recorded('CP-V202')
        stages = stages_for(case)
        rows = boundary_rows(case, stages)
        self.assertIn('document images', rows[0][1])
        self.assertNotIn('Design:', rows[0][2])
        self.assertIn('Skipped', rows[2][1])
        self.assertIn('Local Python', rows[3][1])
        self.assertIn('deterministic', rows[4][0])
        for value in (None, {}, {'response': {'status': 'completed'}},
                      {'request': {'input': None}}, {'request': {'input': {'legal_name': 'Example LLC'}}}):
            broken = {'extraction': {'exchanges': [value] if value else []}}
            # Mapping-shaped receipt fixtures match the application's storage contract.
            row = boundary_rows(case, broken)[0]
            self.assertNotIn('design', row[2].lower())
            if not value or not value.get('request', {}).get('input'):
                self.assertIn('incomplete', row[1])
            else:
                self.assertIn('Captured:', row[1])
        partial = copy.deepcopy(stages)
        partial['extraction']['exchanges'].append({'request': {}})
        self.assertIn('incomplete', boundary_rows(case, partial)[0][1])

    def test_missing_optional_stage_receipt_alone_does_not_establish_exclusion(self):
        case = DemoSession().submit('CP-V205', AFTER)
        stages = {'decision': {'output': {'disposition': 'verified'}}}
        for key in ('address_verification', 'validation'):
            self.assertEqual(processing_kind(case, key, stages), 'Telemetry unavailable')
            self.assertIn('incomplete', boundary_rows(case, stages)[STAGES.index(key)][1])
        incomplete = {'validation': {'output': {'fields': []},
                       'tool_result': {'contract': 'cedarmatch-hybrid-v1', 'fields': [{'field': 'address'}]}}}
        self.assertEqual(processing_kind(case, 'validation', incomplete), 'Telemetry unavailable')
        _, guarded = recorded('CP-V206')
        for key in ('address_verification', 'validation'):
            self.assertEqual(processing_kind(guarded, key, stages_for(guarded)), 'Skipped by workflow')

    def test_locate_boundary_lists_observed_identity_without_claiming_exclusion(self):
        _, case = recorded()
        row = boundary_rows(case, stages_for(case))[2]
        for text in ('Legal', 'Registration', 'Country', 'Locality', 'Region'):
            self.assertIn(text, row[1])
        self.assertNotIn('Design:', row[2])
        self.assertNotIn(case.intake.profile['address'], row[1])

    def test_surface_citation_and_saved_consulted_flag_do_not_prove_page_open(self):
        url = 'https://example.org/business'
        exchange = {'response': {'output': [
            {'type': 'web_search_call', 'status': 'completed', 'action': {
                'type': 'search', 'sources': [{'url': url}], 'query': 'Example LLC'}},
            {'type': 'url_citation', 'url': url}]}}
        stage = {'tool_result': {'retrieved_urls': [url], 'evidence': [
            {'url': url, 'consulted': True, 'support': 'inconclusive', 'quality': 'HIGH_QUALITY'},
            {'url': url, 'consulted': True, 'support': 'unsupported', 'quality': 'HIGH_QUALITY'}]}}
        sources = source_facts(stage, [exchange])
        self.assertEqual(len(sources), 1)
        self.assertTrue(sources[0]['surfaced'])
        self.assertTrue(sources[0]['cited'])
        self.assertFalse(sources[0]['opened'])
        self.assertEqual(len(sources[0]['assessments']), 2)  # preserve conflicting findings
        exchange['response']['output'].append({'type': 'web_search_call', 'status': 'completed',
                                               'action': {'type': 'open_page', 'url': url}})
        self.assertTrue(source_facts(stage, [exchange])[0]['opened'])
        exchange['response']['output'][-1]['status'] = 'failed'
        self.assertFalse(source_facts(stage, [exchange])[0]['opened'])

    def test_timeout_retry_order_and_measurements_remain_visible(self):
        _, case = recorded('CP-V202')
        stages = copy.deepcopy(stages_for(case))
        request = stages['extraction']['exchanges'][0]['request']
        first = {'request': request, 'provider_error': {'type': 'APITimeoutError'},
                 'retry_reason': 'request_timeout', 'response': {'status': 'failed', 'latency_ms': 1200}}
        stages['extraction']['exchanges'].insert(0, first)
        app = AppTest.from_function(render_trace, args=(case, stages)).run()
        self.assertFalse(app.exception)
        shown = body(app)
        self.assertIn('APITimeoutError', shown)
        self.assertIn('request_timeout', shown)
        markers = [m.value for m in app.markdown if m.value.startswith('**Request')]
        self.assertEqual(markers[:2], ['**Request–response pair 1 of 2**', '**Request–response pair 2 of 2**'])
        for label in ('API duration', 'Estimated API cost', 'Input tokens', 'Request ID', 'Agent duration'):
            self.assertIn(label, shown)
        self.assertEqual(sum(e.label == "Request" for e in app.expander), 3)
        self.assertIn('verified', shown)

    def test_failed_stage_and_missing_telemetry_report_actual_reason(self):
        _, case = recorded()
        stages = copy.deepcopy(stages_for(case))
        stages['address_verification'] = {'error': 'Search timed out', 'exchanges': [], 'latency_ms': 3000}
        app = AppTest.from_function(render_trace, args=(case, stages)).run()
        self.assertFalse(app.exception)
        self.assertIn('Search timed out', body(app))
        self.assertIn('Not captured.', body(app))
        self.assertIn('Failed', body(app))

    def test_no_address_found_is_not_presented_as_confirmed_mismatch(self):
        _, case = recorded()
        app = AppTest.from_function(render_trace, args=(case, stages_for(case))).run()
        shown = body(app)
        self.assertIn('NOT_FOUND', shown)
        self.assertIn('Missing from document', shown)
        self.assertNotIn('Confirmed address mismatch', shown)

    def test_images_never_expose_base64_and_escaped_fields_remain_legible(self):
        rows = field_rows([{'type': 'input_image', 'image_url': 'data:image/png;base64,SECRET', 'source_page': 1},
                           {'legal_name': 'A & B LLC', 'address': '10 Main Street'}])
        self.assertNotIn('SECRET', str(rows))
        self.assertIn(('Document attachment', 'Page 1'), rows)
        self.assertIn('A & B LLC', str(rows))

    def test_findings_removals_preserve_fields_and_shared_technical_renderer(self):
        def render(case):
            from kyb.demo.evidence import agent_findings
            agent_findings(case, lambda: None)
        _, case = recorded('CP-V202')
        original = copy.deepcopy(case.run)
        app = AppTest.from_function(render, args=(case,)).run()
        for name in STAGES:
            app.selectbox[0].select(name).run()
            self.assertFalse(app.exception)
            self.assertNotIn('Technical Details', [e.label for e in app.expander])
            self.assertNotIn('Original excerpts and field translations', [e.label for e in app.expander])
        app.selectbox[0].select('extraction').run()
        self.assertIn('English translation', body(app))
        self.assertIn('Proof of Business Address', body(app))
        self.assertEqual(case.run, original)
        from kyb.demo.evidence import technical_details
        details = AppTest.from_function(render_details, args=(case.run, [])).run()
        self.assertIn('Technical Details', [e.label for e in details.expander])

    def test_case_activity_only_hidden_in_execution_trace(self):
        def render(demo, case):
            from kyb.demo.workbench import case_workbench
            case_workbench(demo, case, lambda: None, lambda: None)
        demo, case = recorded()
        demo.editing.add((case.scenario_id, AFTER))
        case = demo.submit(case.scenario_id, AFTER)
        apply_recording(case, copy.deepcopy(recorded_run(case.scenario_id, case.intake)))
        for workflow, view in ((BEFORE, 'Review checks'), (AFTER, 'Agent findings'), (AFTER, 'Execution trace')):
            current = demo.submit('CP-V205', BEFORE) if workflow == BEFORE else case
            with patch('kyb.demo.workbench.st.segmented_control', return_value=view):
                app = AppTest.from_function(render, args=(demo, current), default_timeout=15).run()
            self.assertFalse(app.exception)
            labels = [item.label for item in app.expander]
            self.assertEqual('Case activity' in labels, view != 'Execution trace')
            if workflow == AFTER:
                self.assertIn('Previous submissions', labels)

    def test_payload_disclosures_preserve_pairs_and_redact_sensitive_values(self):
        from kyb.demo.trace_views import safe_payload
        _, case = recorded()
        before = copy.deepcopy(case.run)
        app = AppTest.from_function(render_trace, args=(case, stages_for(case))).run()
        payloads = [json.loads(item.value) for item in app.json]
        for stage in case.run['stages'].values():
            for exchange in stage.get('exchanges', []):
                self.assertIn(safe_payload(exchange['request']), payloads)
                self.assertIn(safe_payload(exchange['response']), payloads)
        self.assertEqual(case.run, before)
        raw = {'authorization': 'secret', 'input': [{'image_url': 'data:image/png;base64,AAAA'}],
               'instructions': 'Do not expose sk-abcdefghijklmnopqrstuv'}
        safe = safe_payload(raw)
        self.assertNotIn('secret', str(safe))
        self.assertNotIn('AAAA', str(safe))
        self.assertNotIn('sk-abcdefghijklmnopqrstuv', str(safe))
        self.assertEqual(raw['authorization'], 'secret')

    def test_guard_and_decision_cleanup_across_risks_and_modes(self):
        def render(case, key):
            from kyb.demo.evidence import guard, resolve
            from kyb.demo.execution import stages_for
            stages = stages_for(case)
            (guard if key == 'cedar_guard' else resolve)(case, stages[key]['output'], stages)
        for scenario in ('CP-V202', 'CP-V203', 'CP-V205', 'CP-V206'):
            for mode in ('Recorded execution', 'Live execution'):
                _, case = recorded(scenario)
                case.run['mode'] = mode
                for risk in ('LOW', 'HIGH', 'UNABLE_TO_ASSESS'):
                    case.run['stages']['cedar_guard']['output']['visual_tampering']['risk_level'] = risk
                    app = AppTest.from_function(render, args=(case, 'cedar_guard')).run()
                    self.assertFalse(app.exception)
                    shown = body(app)
                    for removed in ('Supporting observations', 'Supplied pages', 'Page-level references',
                                    'Visual observations supplement', 'Supplementary assessment'):
                        self.assertNotIn(removed, shown)
                    self.assertIn('Visual assessment', shown)
                app = AppTest.from_function(render, args=(case, 'decision')).run()
                self.assertFalse(app.exception)
                self.assertNotIn('Original excerpt', body(app))
                self.assertFalse(any('View source page' in button.label for button in app.button))

    def test_boundaries_have_no_standalone_disclosures(self):
        def render(case, stages):
            from kyb.demo.trace_views import customer_data_boundaries
            customer_data_boundaries(case, stages)
        _, case = recorded()
        app = AppTest.from_function(render, args=(case, stages_for(case))).run()
        self.assertFalse(app.caption)
        self.assertFalse(app.markdown)
        self.assertEqual(len(app.get('html')), 1)
        self.assertIn('Merchant-submitted street address', body(app))
        self.assertNotIn('Design:', body(app))
