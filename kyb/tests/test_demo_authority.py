"""Demo-only reviewer authority, translated evidence and explicit live submission gates."""
import copy
import os
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from kyb.demo.evidence import english_classification_evidence
from kyb.demo.execution import apply_recording, recorded_run, live_blocker, LiveJob
from kyb.demo.review import save_review
from kyb.demo.state import AFTER, DemoSession
from kyb.demo.trace_views import boundary_rows

class DemoAuthorityTests(unittest.TestCase):
    def case(self, scenario):
        case = DemoSession().submit(scenario, AFTER)
        apply_recording(case, copy.deepcopy(recorded_run(scenario, case.intake)))
        return case

    def test_override_preserves_automated_evidence_and_enables_merchant(self):
        for scenario in ('CP-V206', 'CP-V205'):
            case = self.case(scenario)
            original, decision = copy.deepcopy(case.run), copy.deepcopy(case.record['decision'])
            with self.assertRaises(ValueError):
                save_review(case, 'human_verified', 'Approved')
            self.assertFalse(case.active)
            save_review(case, 'human_verified', 'Independently reviewed replacement source evidence and confirmed this business.')
            self.assertTrue(case.active)
            self.assertEqual(case.outcome, 'human_verified')
            self.assertEqual(case.run, original)
            self.assertEqual(case.record['decision'], decision)
            self.assertTrue(case.reviews[-1]['human_override'])
            self.assertIn(case.reviews[-1]['original_automated_outcome'], ('resubmit', 'more_evidence'))
            self.assertTrue(case.reviews[-1]['decided'])

    def test_active_execution_cannot_be_overridden(self):
        case = self.case('CP-V206');case.job = LiveJob()
        with self.assertRaisesRegex(ValueError, 'finish'):
            save_review(case, 'human_verified', 'Independently verified all supporting business information.')
        self.assertFalse(case.reviews)

    def test_live_needs_key_and_priced_routes_but_no_permission_flag(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn('OPENAI_API_KEY', live_blocker())
            os.environ['OPENAI_API_KEY'] = 'offline-test'
            self.assertIsNone(live_blocker())
            with patch('kyb.demo.execution.estimate', return_value=None):
                self.assertIn('pricing', live_blocker())

    def test_english_classification_uses_only_paired_translations(self):
        case = self.case('CP-V202')
        output = case.run['stages']['extraction']['output']
        original = copy.deepcopy(output)
        refs, unavailable = english_classification_evidence(output)
        self.assertIn(output['document_heading_translation'], [r['snippet'] for r in refs])
        self.assertTrue(unavailable)  # additional Spanish excerpts have no saved translation
        self.assertEqual(output, original)
        french = {'language': 'fr', 'document_heading': 'Certificat', 'document_heading_translation': 'Certificate',
                  'heading_evidence': {'page': 1}, 'classification_evidence': [{'page': 1, 'snippet': 'Certificat'}]}
        self.assertEqual(english_classification_evidence(french), ([{'page': 1, 'snippet': 'Certificate'}], False))
        french['document_heading_translation'] = None
        self.assertEqual(english_classification_evidence(french), ([], True))

    def test_findings_removed_controls_and_concise_boundaries_all_modes(self):
        def render(case):
            from kyb.demo.evidence import agent_findings
            agent_findings(case, lambda: None)
        for scenario in ('CP-V202','CP-V203','CP-V205','CP-V206'):
            for mode in ('Recorded execution','Live execution'):
                case = self.case(scenario);case.run['mode'] = mode
                app = AppTest.from_function(render, args=(case,)).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.metric)
                self.assertNotIn('Model requests', [x.label for x in app.expander])
                rows = boundary_rows(case, case.run['stages'])
                self.assertEqual(rows[-1][2], '—')
                self.assertFalse(any('design' in row[2].lower() for row in rows))
