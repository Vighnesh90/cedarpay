"""Exercise the current address policy with recorded vision output and an offline search transport."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from kyb.agents import SemanticMatching, StageResult, address_lookup_input, validation_input
from kyb.cedarlocate import Discovery, Source, run_lookup
from kyb.cedarmatch import run_hybrid
from kyb.core import ADDRESS_CONFIRMED_MISMATCH, ADDRESS_LOOKUP_FAILURE, decision, policy_reference_date
from kyb.demo.execution import recorded_run
from kyb.demo.state import POLICY, fixture_intake
from kyb.demo_replay import restore_stages


class AddressPolicyTests(unittest.TestCase):
    def setUp(self):
        self.intake = fixture_intake("CP-V205")
        self.original = recorded_run("CP-V205", self.intake)
        self.profile = self.intake.profile
        self.matched = self.profile["address"]
        self.different = "800 Other Street, Portland, OR 97205"
        self.stages = restore_stages(self.original["stages"])
        _, self.query = address_lookup_input(POLICY, self.profile, self.stages["extraction"].output, self.intake.document)

    def run_evidence(self, claims, *, status="FOUND", semantic=None, emphasize=None):
        rules, locations, sources = [], [], []
        for index, (address, quality, role) in enumerate(claims):
            host = f"example-{index}.invalid"
            url = f"https://{host}/public-record"
            if quality != "UNKNOWN":
                rules.append({"domain": host, "quality": quality})
                locations.append({
                    **self.query, "url": url, "address": address, "excerpt": address,
                    "review": f"Evidence identifies the {role}." if role else "Evidence verifies a business address.",
                })
            sources.append(Source(url=url, evidence=address, address=address))
        search = Discovery(merchant_name=self.query["legal_name"], status=status,
                           physical_address=(emphasize or claims[0][0]) if status == "FOUND" else None,
                           sources=sources, explanation="Offline comparison fixture.")
        response = SimpleNamespace(status="completed", output=[
            SimpleNamespace(type="web_search_call", action=SimpleNamespace(
                sources=[SimpleNamespace(url=source.url) for source in sources], url=None)),
            SimpleNamespace(type="message", status="completed", content=[
                SimpleNamespace(type="output_text", text=search.model_dump_json(), annotations=[]),
            ]),
        ])

        def exchange(client, request, view, stage):
            self.assertEqual(json.loads(request["input"]), self.query)
            self.assertNotIn(self.matched, request["input"])
            return response

        lookup = run_lookup(Mock(), "gpt-6-luna", self.query, effort="low", cap=1000,
                            registry={"rules": rules, "verified_locations": locations},
                            exchange_runner=exchange, verbatim_evidence=True)
        self.stages["address_verification"] = lookup
        context = validation_input(POLICY, self.profile, self.stages["extraction"].output, self.intake.document, lookup)
        if semantic:
            invoke = Mock(return_value=StageResult(output=SemanticMatching(fields=[{
                "field": "address", "outcome": semantic[0], "explanation": "Checked street-address components.",
                "failure_reason": semantic[1],
            }])))
        else:
            invoke = Mock(side_effect=AssertionError("Unexpected semantic request"))
        self.stages["validation"] = run_hybrid(context, self.intake.document, policy_reference_date(POLICY), invoke)
        return decision(POLICY, self.profile, self.intake.document, self.stages, lookup.tool_result)

    def test_exact_and_equivalent_addresses_continue(self):
        for address, semantic in ((self.matched, None),
                                  ("205 Current Ln, Portland, OR 97205-1234", None),
                                  ("Current Lane 205, Portland, OR 97205", ("Match", None))):
            with self.subTest(address=address):
                self.assertEqual(self.run_evidence([(address, "HIGH_QUALITY", None)], semantic=semantic)[0], "verified")

    def test_multiple_credible_sources_continue_with_a_matching_candidate(self):
        claims = [(self.different, "HIGH_QUALITY", "registered office"), (self.matched, "HIGH_QUALITY", "registered office")]
        self.assertEqual(self.run_evidence(claims, emphasize=self.different)[0], "verified")
        stage = self.stages["validation"]
        self.assertEqual(next(row.observed for row in stage.output.fields if row.name == "address"), self.matched)
        self.assertEqual(self.stages["address_verification"].output.address, self.different)

    def test_an_explicit_registered_address_can_resolve_multiple_address_types(self):
        self.assertEqual(self.run_evidence([(self.different, "HIGH_QUALITY", "branch"),
                                           (self.matched, "HIGH_QUALITY", "registered office")])[0], "verified")
        self.assertEqual(self.run_evidence([(self.matched, "HIGH_QUALITY", "branch"),
                                           (self.different, "HIGH_QUALITY", "registered office")]),
                         ("more_evidence", ADDRESS_CONFIRMED_MISMATCH))

    def test_only_different_credible_addresses_require_additional_evidence(self):
        result = ("more_evidence", ADDRESS_CONFIRMED_MISMATCH)
        self.assertEqual(self.run_evidence([(self.different, "HIGH_QUALITY", None)]), result)
        self.assertEqual(self.run_evidence([(self.different, "HIGH_QUALITY", "registered office"),
                                           ("900 Oak Lane, Portland, OR 97205", "HIGH_QUALITY", "registered office")]), result)
        self.assertEqual(self.run_evidence([("205 Oak Lane, Portland, OR 97205", "HIGH_QUALITY", None)],
                                          semantic=("Mismatch", "confirmed discrepancy")), result)

    def test_unresolved_semantic_mismatch_goes_to_specialist(self):
        self.assertEqual(self.run_evidence([("205 Oak Lane, Portland, OR 97205", "HIGH_QUALITY", None)],
                                          semantic=("Mismatch", "insufficient evidence"))[0], "review")

    def test_original_no_address_recording_still_requires_additional_evidence(self):
        self.assertEqual(decision(POLICY, self.profile, self.intake.document, self.stages, self.original["address"]),
                         ("more_evidence", ADDRESS_LOOKUP_FAILURE))
        self.assertEqual(self.run_evidence([], status="NOT_FOUND"), ("more_evidence", ADDRESS_LOOKUP_FAILURE))

    def test_only_poor_sources_require_additional_evidence(self):
        self.assertEqual(self.run_evidence([(self.different, "LOW_QUALITY", None), (self.matched, "LOW_QUALITY", None)]),
                         ("more_evidence", ADDRESS_LOOKUP_FAILURE))

    def test_unclear_sources_and_address_scope_go_to_specialist(self):
        for claims, status in (
            ([(self.different, "UNKNOWN", None)], "FOUND"),
            ([(self.matched, "HIGH_QUALITY", None), (self.different, "UNKNOWN", None)], "FOUND"),
            ([(self.matched, "HIGH_QUALITY", "branch"), (self.different, "HIGH_QUALITY", "headquarters")], "FOUND"),
            ([(self.matched, "HIGH_QUALITY", "branch")], "AMBIGUOUS"),
        ):
            with self.subTest(claims=claims, status=status):
                self.assertEqual(self.run_evidence(claims, status=status)[0], "review")

    def test_a_confirmed_document_address_difference_requests_merchant_evidence(self):
        intake = fixture_intake("CP-V202")
        run = recorded_run("CP-V202", intake)
        stages = restore_stages(run["stages"])
        original_address = intake.profile["address"]
        submitted = {**intake.profile, "address": f"900 {original_address.split(' ', 1)[1]}"}
        context = validation_input(POLICY, submitted, stages["extraction"].output, intake.document, None)
        invoke = Mock(side_effect=AssertionError("Unexpected semantic request for a clear street number conflict"))
        stages["validation"] = run_hybrid(context, intake.document, policy_reference_date(POLICY), invoke)
        self.assertEqual(decision(POLICY, submitted, intake.document, stages, {}),
                         ("more_evidence", ADDRESS_CONFIRMED_MISMATCH))
        # A comparison for an earlier submitted value cannot confirm a mismatch.
        self.assertEqual(decision(POLICY, {**submitted, "address": "123 Main St"}, intake.document, stages, {})[0],
                         "review")

    def test_original_semantic_approval_is_preserved(self):
        intake = fixture_intake("CP-V203")
        run = recorded_run("CP-V203", intake)
        self.assertEqual(decision(POLICY, intake.profile, intake.document, restore_stages(run["stages"]), run["address"])[0],
                         "verified")


if __name__ == "__main__":
    unittest.main()
