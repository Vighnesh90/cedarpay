"""Offline regression tests, including the SDK contract and Streamlit form."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import OpenAI
from streamlit.testing.v1 import AppTest

import investigator as inv


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runs = Path(temp.name)
        patcher = patch.object(inv, "RUNS", self.runs)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = patch.dict(os.environ, {"OPENAI_VECTOR_STORE_ID": "vs_fixture"})
        env.start()
        self.addCleanup(env.stop)

    def client(self, handler):
        transport = httpx.MockTransport(handler)
        client = OpenAI(api_key="fixture-only", max_retries=0, http_client=httpx.Client(transport=transport))
        self.addCleanup(client.close)
        return client

    def response(
        self, content, *, status="completed", search_calls=(), cached_tokens=0, model=inv.DEFAULT_MODEL,
    ):
        response = {
            "id": "resp_fixture",
            "object": "response",
            "created_at": 1,
            "status": status,
            "model": model,
            "metadata": {"private": "provider-metadata-fixture"},
            "output": [
                *search_calls,
                {
                    "id": "msg_fixture",
                    "type": "message",
                    "role": "assistant",
                    "status": status,
                    "content": content,
                }
            ],
            "usage": {
                "input_tokens": 1000,
                "input_tokens_details": {} if cached_tokens is None else {"cached_tokens": cached_tokens},
                "output_tokens": 300,
                "output_tokens_details": {"reasoning_tokens": 0},
                "total_tokens": 1300,
            },
        }
        if status == "incomplete":
            response["incomplete_details"] = {"reason": "max_output_tokens"}
        return httpx.Response(
            200,
            headers={"x-request-id": "req_fixture", "x-private-header": "header-fixture"},
            json=response,
        )

    def structured_response(self, output, retrieved_id, **response_options):
        hit = {
            "file_id": "file_fixture",
            "filename": f"{retrieved_id}.md",
            "score": 0.95,
            "text": f"# {retrieved_id}\n\nSynthetic policy excerpt.\n",
            "attributes": {"private": "file-metadata-fixture"},
        }
        search_call = {
            "id": "fs_fixture",
            "type": "file_search_call",
            "status": "completed",
            "queries": ["synthetic refund policy"],
            "results": [hit],
        }
        return self.response(
            [{"type": "output_text", "text": json.dumps(output), "annotations": []}],
            search_calls=[search_call],
            **response_options,
        )

    def test_preparation_keeps_objective_boundary_facts(self):
        context = inv.prepare(" rf-1008 ")
        self.assertEqual(context["refund"]["id"], "RF-1008")
        self.assertEqual(context["refund"]["recorded_status"], "pending")
        self.assertEqual(context["elapsed_hours"], 120)

    def test_lookup_miss_skips_sdk(self):
        with patch.object(inv, "OpenAI") as sdk:
            result = inv.investigate("RF-1007")
        sdk.assert_not_called()
        self.assertEqual(result.classification, "not_found")
        self.assertFalse(result.request_attempted)
        self.assertIsNone(result.provider_response)

    def test_sdk_sends_facts_and_preserves_model_decisions(self):
        request_bodies = []
        # A deliberately incorrect decision verifies that Python does not substitute its own.
        within_window = {
            "classification": "within_window",
            "escalation_required": False,
            "selected_policy_ids": ["CP-01"],
            "explanation": "The processor acknowledged the refund and shows it pending.",
            "supporting_evidence_ids": ["RF-1002", "EV-1002-2", "EV-1002-3", "CP-01"],
            "recommended_action": "Monitor the refund.",
            "merchant_response": "The processor has acknowledged the refund, which is still pending.",
            "uncertainty_or_missing_information": None,
        }
        conflicting = {
            "classification": "conflicting",
            "escalation_required": True,
            "selected_policy_ids": ["CP-05"],
            "explanation": "The processor reported completion and terminal failure for the same attempt.",
            "supporting_evidence_ids": ["RF-1006", "EV-1006-2", "EV-1006-3", "CP-05"],
            "recommended_action": "Escalate to Payments Operations to reconcile the two reports.",
            "merchant_response": "The refund outcome needs verification. Our next step is to review it.",
            "uncertainty_or_missing_information": "The final outcome and bank posting are unverified.",
        }
        invalid_output = {
            **conflicting,
            "explanation": "The submission was acknowledged. The processor still reports it as pending.",
            "selected_policy_ids": ["CP-05", "CP-04"],
            "supporting_evidence_ids": [*conflicting["supporting_evidence_ids"], "CP-04", "EV-nonexistent"],
            "recommended_action": "Do not escalate.",
            "merchant_response": "The refund will be posted tomorrow.",
        }
        responses = iter(((within_window, "CP-01"), (conflicting, "CP-05"), (invalid_output, "CP-05")))

        def handler(request):
            payload = json.loads(request.content)
            request_bodies.append(payload)
            self.assertEqual(request.url.path, "/v1/responses")
            self.assertFalse(payload["store"])
            self.assertEqual(payload["tools"], [{
                "type": "file_search", "vector_store_ids": ["vs_fixture"], "max_num_results": 3,
            }])
            self.assertEqual(payload["include"], ["file_search_call.results"])
            self.assertEqual(payload["tool_choice"], "required")
            self.assertEqual(payload["max_tool_calls"], 1)
            output_format = payload["text"]["format"]
            self.assertEqual(output_format["type"], "json_schema")
            self.assertTrue(output_format["strict"])
            self.assertEqual(set(output_format["schema"]["required"]), set(conflicting))
            self.assertEqual(
                set(output_format["schema"]["properties"]["classification"]["enum"]),
                {"within_window", "overdue", "failed", "completed", "unconfirmed", "conflicting"},
            )
            context = json.loads(payload["input"])
            self.assertEqual(set(context), {"as_of_utc", "refund", "elapsed_hours"})
            self.assertEqual(context["as_of_utc"], inv.AS_OF.isoformat())
            refund = context["refund"]
            self.assertEqual(set(refund), {"id", "amount", "currency", "recorded_status", "submitted_at", "events"})
            original = inv.read_data("refunds")[refund["id"]]
            for field in ("currency", "recorded_status", "submitted_at"):
                self.assertEqual(refund[field], original[field])
            self.assertEqual(refund["events"], sorted(original["events"], key=lambda event: event["at"]))
            for field in (
                "policy_decision", "expected_classification", "expected_escalation",
                "required_evidence_ids", "required_evidence", "prohibited_claims", "expected_policy_ids",
            ):
                self.assertNotIn(field, payload["input"])
                self.assertNotIn(field, payload["instructions"])
            return self.structured_response(*next(responses))

        client = self.client(handler)
        first = inv.investigate("RF-1002", client=client)
        second = inv.investigate("RF-1006", client=client)
        flagged = inv.investigate("RF-1006", client=client)
        self.assertEqual(len(request_bodies), 3)
        for result, output, request_body in zip(
            (first, second, flagged), (within_window, conflicting, invalid_output), request_bodies
        ):
            self.assertIsNone(result.error)
            self.assertEqual(result.request_body, request_body)
            self.assertNotIn("fixture-only", json.dumps(result.request_body))
            self.assertEqual(result.sdk_arguments["text_format"], "Investigation")
            self.assertEqual(result.sdk_arguments["tools"], request_body["tools"])
            self.assertNotIn("text_format", result.request_body)
            self.assertEqual(result.classification, output["classification"])
            self.assertEqual(result.escalate, output["escalation_required"])
            self.assertEqual(result.output.model_dump(), output)
            self.assertEqual(json.loads(result.raw_output), output)
            self.assertEqual(result.telemetry["request_id"], "req_fixture")
            self.assertEqual(result.telemetry["file_search_calls"], 1)
            provider = result.provider_response
            self.assertEqual(provider["id"], "resp_fixture")
            self.assertEqual(provider["request_id"], "req_fixture")
            self.assertEqual(provider["status"], "completed")
            self.assertEqual(provider["http_status"], 200)
            self.assertEqual(provider["usage"]["input_tokens_details"]["cached_tokens"], 0)
            self.assertEqual(provider["output"][0]["type"], "file_search_call")
            self.assertEqual(provider["output"][1]["content"][0]["text"], result.raw_output)
            for secret in ("provider-metadata-fixture", "header-fixture", "file-metadata-fixture", "fixture-only"):
                self.assertNotIn(secret, json.dumps(provider))

        self.assertEqual(second.validation_issues, [])
        self.assertEqual([hit["policy_id"] for hit in second.retrieved_policies], ["CP-05"])
        self.assertEqual(
            second.retrieved_policies[0]["text"],
            second.provider_response["output"][0]["results"][0]["text"],
        )
        for warning in (
            "unknown evidence references", "conflicts with the recommended action", "posting",
            "without an acknowledgment event", "without a pending event", "File Search did not return",
        ):
            self.assertTrue(any(warning in issue for issue in flagged.validation_issues), flagged.validation_issues)
        with patch.dict(os.environ, {"OPENAI_INPUT_USD_PER_M": "0.75", "OPENAI_OUTPUT_USD_PER_M": "4.50"}):
            cost, _ = inv.inference_cost(second.telemetry)
        self.assertAlmostEqual(float(cost), 0.0021)
        log = (self.runs / "investigations.jsonl").read_text()
        self.assertNotIn("fixture-only", log)
        self.assertNotIn(conflicting["merchant_response"], log)
        self.assertNotIn("fictional_cedarpay_policies", log)

    def test_unusable_model_output_never_becomes_a_decision(self):
        partial = '{"classification":'
        unusable = [
            ("completed", {"type": "refusal", "refusal": "I cannot help with that."}),
            ("completed", {"type": "output_text", "text": "{}", "annotations": []}),
            ("incomplete", {"type": "output_text", "text": partial, "annotations": []}),
        ]
        for status, content in unusable:
            with self.subTest(status=status, content=content["type"]):
                client = self.client(lambda _: self.response([content], status=status, cached_tokens=None))
                result = inv.investigate("RF-1006", client=client)
                self.assertTrue(result.request_attempted)
                self.assertIsNotNone(result.error)
                self.assertIsNone(result.output)
                self.assertIsNone(result.classification)
                self.assertIsNone(result.escalate)
                self.assertEqual(result.telemetry["request_id"], "req_fixture")
                self.assertEqual(result.raw_output, content.get("text", content.get("refusal")))
                self.assertEqual(result.provider_response["status"], status)
                self.assertNotIn("input_tokens_details", result.provider_response["usage"])
                if status == "incomplete":
                    self.assertEqual(result.provider_response["incomplete_details"], {"reason": "max_output_tokens"})

    def test_provider_output_parts_preserve_order(self):
        text = {"type": "output_text", "text": "  first partial text \n", "annotations": []}
        refusal = {"type": "refusal", "refusal": " Original refusal. "}
        last = {"type": "output_text", "text": "last partial text", "annotations": []}
        client = self.client(lambda _: self.response([text, refusal, last]))
        result = inv.investigate("RF-1006", client=client)
        original = result.provider_response["output"][0]["content"]
        self.assertEqual(original, [
            {"type": "output_text", "text": text["text"]},
            refusal,
            {"type": "output_text", "text": last["text"]},
        ])
        self.assertIsNone(result.output)

    def test_api_error_hides_provider_body(self):
        client = self.client(lambda _: httpx.Response(
            429, headers={"x-request-id": "req_error"},
            json={"error": {"code": "rate_limit_exceeded", "message": "raw provider body"}},
        ))
        result = inv.investigate("RF-1002", client=client)
        self.assertIn("rate or quota", result.error)
        self.assertNotIn("raw provider body", result.error)
        self.assertEqual(result.telemetry["request_id"], "req_error")
        self.assertEqual(result.telemetry["status"], "error")
        self.assertIsNone(result.output)
        self.assertEqual(result.provider_response, {
            "request_id": "req_error", "http_status": 429,
            "error": {"code": "rate_limit_exceeded"},
        })

    def test_malformed_http_response_keeps_only_reported_metadata(self):
        client = self.client(lambda _: httpx.Response(
            200, headers={"x-request-id": "req_bad_json"}, content=b"invalid body",
        ))
        result = inv.investigate("RF-1002", client=client)
        self.assertEqual(result.provider_response, {"request_id": "req_bad_json", "http_status": 200})
        self.assertIsNotNone(result.error)
        self.assertIsNone(result.output)
        self.assertIsNone(result.raw_output)

    def test_transport_failure_has_request_but_no_provider_response(self):
        def handler(request):
            raise httpx.ConnectError("private transport error", request=request)

        result = inv.investigate("RF-1002", client=self.client(handler))
        self.assertIn("Could not reach OpenAI", result.error)
        self.assertNotIn("private transport error", result.error)
        self.assertTrue(result.request_attempted)
        self.assertIsNone(result.provider_response)
        self.assertEqual(result.request_body["include"], ["file_search_call.results"])

    def test_streamlit_unknown_and_missing_key(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            app = AppTest.from_file(str(inv.ROOT / "app.py"), default_timeout=15).run()
            app.selectbox[0].select("RF-1007")
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertIn("Refund ID not found", app.warning[0].value)
            for label in ("What information was sent to OpenAI?", "What information was received from OpenAI?"):
                self.assertTrue(any(panel.label == label for panel in app.expander))
            app.text_input[0].set_value("rf-1006")
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertIn("Set OPENAI_API_KEY", app.error[0].value)
            self.assertIn("Investigation unavailable", app.subheader[0].value)
            self.assertEqual(app.metric[2].value, "Unavailable")

    def test_streamlit_exchange_panels_use_the_actual_request_and_response(self):
        cases = [
            ("RF-1001", "within_window", False, "CP-01", ["EV-1001-2"], None),
            ("RF-1006", "conflicting", True, "CP-05", ["EV-1006-2", "EV-1006-3"], "Outcome unverified."),
        ]
        for refund_id, classification, escalate, policy_id, events, uncertainty in cases:
            with self.subTest(refund_id=refund_id):
                output = {
                    "classification": classification,
                    "escalation_required": escalate,
                    "selected_policy_ids": [policy_id],
                    "explanation": "  Original provider explanation.  ",
                    "supporting_evidence_ids": [refund_id, policy_id, *events],
                    "recommended_action": "Escalate to Payments Operations." if escalate else "Monitor for updates.",
                    "merchant_response": "We will review the refund as appropriate.",
                    "uncertainty_or_missing_information": uncertainty,
                }
                returned_model = inv.DEFAULT_MODEL + "-fixture"
                response = self.structured_response(output, policy_id, cached_tokens=128, model=returned_model)
                provider_envelope = response.json()
                requests = []

                def handler(request):
                    requests.append(json.loads(request.content))
                    return response

                app = self.submit_streamlit_investigation(refund_id, handler)
                sent = self.exchange_panel(app, "sent to")
                received = self.exchange_panel(app, "received from")
                sent_tabs = {tab.label: tab for tab in sent.tabs}
                received_tabs = {tab.label: tab for tab in received.tabs}

                self.assertEqual(len(requests), 1)
                wire = requests[0]
                self.assertEqual(
                    json.loads(sent_tabs["Serialized request"].get("code")[0].value), wire,
                )
                instructions, case_input = sent_tabs["Model-visible content"].get("code")
                self.assertEqual(instructions.value, wire["instructions"])
                self.assertEqual(json.loads(case_input.value), json.loads(wire["input"]))
                self.assertEqual(json.loads(case_input.value)["refund"]["id"], refund_id)
                self.assertEqual(set(json.loads(case_input.value)), {"as_of_utc", "refund", "elapsed_hours"})
                settings = json.loads(sent_tabs["API settings"].get("code")[0].value)
                self.assertEqual(settings, {key: value for key, value in wire.items()
                                            if key not in {"instructions", "input"}})
                sdk_args = json.loads(sent_tabs["SDK arguments"].get("code")[0].value)
                self.assertEqual(sdk_args, {
                    **{key: value for key, value in wire.items() if key != "text"},
                    "text_format": "Investigation",
                })

                provider = json.loads(received_tabs["Provider response fields"].get("code")[0].value)
                for key in ("id", "model", "status", "usage"):
                    self.assertEqual(provider[key], provider_envelope[key])
                raw_text = provider_envelope["output"][-1]["content"][0]["text"]
                original = received_tabs["Original model output"].get("text_area")[0]
                self.assertEqual(original.value, raw_text)
                self.assertTrue(original.proto.disabled)
                self.assertEqual(
                    json.loads(received_tabs["Parsed structured output"].get("code")[0].value), output,
                )
                self.assertEqual(received.get("arrow_table")[0].value.to_dict("records"), [{
                    "Input": "1,000", "Cached input": "128", "Output": "300", "Reasoning": "0", "Total": "1,300",
                }])
                self.assertIn(f"Response ID: {provider_envelope['id']}", [item.value for item in received.get("text")])
                self.assertIn("**Application validation**", [item.value for item in received.get("markdown")])
                self.assertFalse(received.get("metric"))
                technical = next(panel for panel in app.expander if panel.label == "Technical details")
                self.assertIn("End-to-end investigation latency", [item.label for item in technical.get("metric")])
                self.assertIn("Estimated model token cost", [item.label for item in technical.get("metric")])
                displayed = "\n".join(item.value for panel in (sent, received) for item in panel.get("code"))
                for sensitive in (
                    "fixture-only", "provider-metadata-fixture", "header-fixture", "file-metadata-fixture",
                    "required_evidence_ids", "policy_decision", "expected_policy_ids", "expected_classification",
                ):
                    self.assertNotIn(sensitive, displayed)

    def test_streamlit_exchange_panels_show_incomplete_output_without_inventing_a_decision(self):
        partial = '  {"classification":'
        response = self.response(
            [{"type": "output_text", "text": partial, "annotations": []}],
            status="incomplete", cached_tokens=None,
        )
        app = self.submit_streamlit_investigation("RF-1006", lambda _: response)
        sent = self.exchange_panel(app, "sent to")
        received = self.exchange_panel(app, "received from")
        tabs = {tab.label: tab for tab in received.tabs}
        self.assertTrue(sent.get("code"))
        self.assertIn("Incomplete reason: max_output_tokens", [item.value for item in received.get("text")])
        self.assertEqual(tabs["Original model output"].get("text_area")[0].value, partial)
        self.assertFalse(tabs["Parsed structured output"].get("code"))
        self.assertEqual(received.get("arrow_table")[0].value.iloc[0]["Cached input"], "Not reported")
        self.assertEqual(app.metric[2].value, "Unavailable")

    def submit_streamlit_investigation(self, refund_id, handler):
        client = self.client(handler)
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-only", "OPENAI_MODEL": inv.DEFAULT_MODEL}),
            patch.object(inv, "OpenAI", return_value=client),
        ):
            app = AppTest.from_file(str(inv.ROOT / "app.py"), default_timeout=15).run()
            app.selectbox[0].select(refund_id)
            app.button[0].click().run()
        self.assertFalse(app.exception)
        return app

    def exchange_panel(self, app, direction):
        label = f"What information was {direction} OpenAI?"
        panel = next(panel for panel in app.expander if panel.label == label)
        self.assertFalse(panel.proto.expanded)
        return panel


if __name__ == "__main__":
    unittest.main()
