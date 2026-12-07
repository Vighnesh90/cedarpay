"""Offline checks for the hybrid CedarMatch gate."""

import json
import unittest
from datetime import date
from unittest.mock import Mock, patch

import httpx
import pymupdf
from openai import OpenAI

from kyb.agents import SemanticMatching, StageResult, cedarmatch_contract, run_stage
from kyb.cedarmatch import route_field, run_hybrid
from kyb.core import ingest
from kyb.eval_shared import run_evaluated_stage, stage_measurement
from kyb.phase1_eval import MODELS


class HybridCedarMatchTests(unittest.TestCase):
    def setUp(self):
        self.values = {"legal_name": "North Star Goods LLC", "address": "12 Willow Street",
                       "registration_number": "CS-12345", "expiry_date": "2030-04-03"}
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((50, 70), "\n".join([
                self.values["legal_name"], self.values["address"], self.values["registration_number"],
                f'Expiry date: {self.values["expiry_date"]}',
            ]))
            self.doc = ingest("fixture.pdf", pdf.tobytes())
        self.context = {
            "required_fields": list(self.values), "submitted": self.values.copy(), "external_address": None,
            "extracted": [{"name": field, "value": value, "normalized": None, "translation": None,
                           "certainty": "readable", "evidence": {"page": 1, "snippet": value}}
                          for field, value in self.values.items()],
        }

    def run_case(self, invoke):
        return run_hybrid(self.context, self.doc, date(2026, 12, 6), invoke)

    def test_aligned_fields_and_expiry_are_deterministic(self):
        self.context["submitted"]["address"] = "12 Willow St"
        self.context["submitted"]["expiry_date"] = "April 3, 2030"
        invoke = Mock()
        result = self.run_case(invoke)
        self.assertEqual(result.tool_result["outcome"], "match")
        self.assertEqual(next(field for field in result.output.fields if field.name == "address").proposed,
                         "12 Willow Street")
        invoke.assert_not_called()

    def test_second_verified_address_can_match_without_model_inference(self):
        first = "29 Queen Street, Salem, OR 97301"
        second = "25 Main Street, Salem, OR 97301"
        self.context["external_address"] = {"address": first, "addresses": [first, second]}
        self.context["submitted"]["address"] = "25 Main St, Salem, OR 97301, USA"
        invoke = Mock()
        row = next(field for field in self.run_case(invoke).output.fields if field.name == "address")
        self.assertEqual((row.observed, row.state), (second, "Normalized match"))
        self.context["submitted"]["address"] = "26 Main St, Salem, OR 97301"
        self.assertEqual(self.run_case(invoke).tool_result["outcome"], "mismatch")
        invoke.assert_not_called()

    def test_both_ambiguous_fields_are_grouped_and_number_cannot_be_overridden(self):
        self.context["submitted"].update(legal_name="North Star Goods Limited Liability Co.",
                                         address="Willow Street 12")
        invoke = Mock(side_effect=lambda _: StageResult(output=SemanticMatching(fields=[
            {"field": "legal_name", "outcome": "Match", "explanation": "Same legal form.", "failure_reason": None},
            {"field": "address", "outcome": "Match", "explanation": "Reordered components.", "failure_reason": None},
        ])))
        self.assertEqual(self.run_case(invoke).tool_result["outcome"], "match")
        payload = invoke.call_args.args[0]["ambiguous_fields"]
        self.assertEqual({item["field"] for item in payload}, {"legal_name", "address"})
        self.assertTrue(all(set(item) == {"field", "document_value", "merchant_value", "source_excerpt"}
                            for item in payload))
        invoke.reset_mock()
        self.context["submitted"]["registration_number"] = "CS-12543"
        self.assertEqual(self.run_case(invoke).tool_result["outcome"], "mismatch")
        invoke.assert_not_called()

    def test_missing_evidence_and_unusable_semantic_answers_fail_closed(self):
        self.context["submitted"]["address"] = "Willow Street 12"
        for answer in (StageResult(error="API failed"), StageResult(output=SemanticMatching(fields=[
                {"field": "legal_name", "outcome": "Match",
                 "explanation": "Equivalent legal name.", "failure_reason": None}]))):
            self.assertEqual(self.run_case(Mock(return_value=answer)).tool_result["outcome"], "mismatch")
        self.context["extracted"][1]["evidence"] = {"page": 1, "snippet": "Unverified address"}
        invoke = Mock()
        self.assertEqual(self.run_case(invoke).tool_result["outcome"], "mismatch")
        invoke.assert_not_called()

    def test_confirmed_name_and_address_conflicts_are_local(self):
        self.assertEqual(route_field("legal_name", "Example LLC", "Example PLC", "Example LLC")[0], "mismatch")
        self.assertEqual(route_field("address", "12 Willow Street", "13 Willow Street", "12 Willow Street")[0],
                         "mismatch")

    def test_live_and_eval_use_the_same_approved_api_contract(self):
        self.context["submitted"]["address"] = "Willow Street 12"
        requests = []
        answer = {"fields": [{"field": "address", "outcome": "Mismatch",
                              "explanation": "The cited source did not establish equivalence.",
                              "failure_reason": "insufficient evidence"}]}

        def handle(request):
            request = json.loads(request.content)
            requests.append(request)
            return httpx.Response(200, json={
                "id": "resp_fixture", "object": "response", "status": "completed",
                "created_at": 1, "model": request["model"], "output": [
                    {"type": "message", "id": "msg_fixture", "role": "assistant", "status": "completed",
                     "content": [{"type": "output_text", "text": json.dumps(answer), "annotations": []}]},
                ],
            })

        contract = cedarmatch_contract()
        configurations = [(model, effort) for model, (_, efforts) in MODELS.items() for effort in efforts]
        with OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            for model, effort in configurations:
                for runner in (run_stage, run_evaluated_stage):
                    result = self.run_case(lambda payload: runner("validation", client, model, payload, effort=effort))
                    self.assertEqual(result.tool_result["outcome"], "mismatch")
                    row = next(item for item in result.tool_result["fields"] if item["field"] == "address")
                    self.assertEqual(row["reason"], answer["fields"][0]["explanation"])
                    self.assertEqual(row["failure_reason"], "insufficient evidence")
                    self.assertEqual(result.exchanges[0]["request"]["prompt_version"], contract["prompt_version"])
            answer["fields"][0].update(outcome="Match", failure_reason="confirmed discrepancy")
            invalid = self.run_case(lambda payload: run_evaluated_stage("validation", client, model, payload, effort=effort))
            self.assertEqual(invalid.tool_result["outcome"], "mismatch")
            self.assertEqual(invalid.evaluation_outcome, "invalid_response")

        self.assertEqual(len(configurations), 11)
        self.assertEqual(len(requests), 2 * len(configurations) + 1)
        for request in requests:
            self.assertEqual(request["instructions"], contract["system_prompt"])
            self.assertNotIn("tools", request)
            data = json.loads(request["input"][0]["content"][0]["text"])
            self.assertEqual(data, {"ambiguous_fields": [{
                "field": "address", "merchant_value": "Willow Street 12",
                "document_value": "12 Willow Street", "source_excerpt": "12 Willow Street",
            }]})
            self.assertTrue(request["text"]["format"]["strict"])
            self.assertEqual(request["text"]["format"]["schema"], contract["output_schema"])

    def test_cedarmatch_request_retry_preserves_usage_timing_and_service_failures(self):
        self.context["submitted"]["address"] = "Willow Street 12"
        for recovered in (True, False):
            with self.subTest(recovered=recovered):
                requests = []
                elapsed = 0.0

                def advance(seconds):
                    nonlocal elapsed
                    elapsed += seconds

                def handle(request):
                    advance(0.125)
                    requests.append(json.loads(request.content))
                    receipt = {"id": "resp_fixture", "object": "response", "created_at": 1,
                               "model": "gpt-5.4-mini", "usage": {"input_tokens": 100, "output_tokens": 20,
                                   "total_tokens": 120, "input_tokens_details": {"cached_tokens": 0},
                                   "output_tokens_details": {"reasoning_tokens": 0}}}
                    if len(requests) == 1:
                        receipt.update(status="failed", output=[], error={"code": "server_error", "message": "Busy"})
                    elif recovered:
                        answer = {"fields": [{"field": "address", "outcome": "Match",
                                              "explanation": "The same address is reordered.", "failure_reason": None}]}
                        receipt.update(status="completed", output=[
                            {"type": "message", "id": "msg_fixture", "role": "assistant", "status": "completed",
                             "content": [{"type": "output_text", "text": json.dumps(answer), "annotations": []}]},
                        ])
                    else:
                        return httpx.Response(503, json={"error": {"message": "Temporary outage"}})
                    return httpx.Response(200, json=receipt)

                with (patch("kyb.eval_shared.time.sleep", side_effect=advance) as sleep,
                      patch("kyb.cedarmatch.time.perf_counter", side_effect=lambda: elapsed),
                      OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client):
                    result = self.run_case(lambda payload: run_evaluated_stage(
                        "validation", client, "gpt-5.4-mini", payload, effort="low"))

                sleep.assert_called_once_with(0.5)
                self.assertEqual(len(requests), 2)
                self.assertEqual(requests[0], requests[1])
                self.assertEqual(result.latency_ms, 750)
                measurement = stage_measurement(result)
                self.assertEqual(measurement["retries"], 1)
                self.assertEqual(measurement["retry_recovered"], recovered)
                self.assertEqual(measurement["service_failure"], not recovered)
                self.assertEqual(result.tool_result["outcome"], "match" if recovered else "mismatch")
                self.assertAlmostEqual(result.exchanges[0]["response"]["estimated_cost_usd"], 0.000165)
                if recovered:
                    self.assertAlmostEqual(result.estimated_cost, 0.00033)
                else:
                    self.assertIsNone(result.estimated_cost)
