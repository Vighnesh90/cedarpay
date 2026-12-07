import io
import json
import unittest
from collections import Counter
from threading import Lock

import httpx
from openai import OpenAI

from kyb.cedarmatch_eval import freeze, sweep
from kyb.cedarmatch_golden import digest


class CedarMatchEvaluationTests(unittest.TestCase):
    def test_frozen_sweep_with_timeout_and_false_accepts(self):
        plan, cases = freeze()
        labels = {row["semantic_payload_sha256"]: row["expected"] for row in cases if row["route"] == "ambiguous"}
        requests = Counter()
        lock = Lock()
        timeout_config = ("gpt-6-luna", "none")
        unsafe_config = ("gpt-6.2-sol", "high")

        def handle(request):
            args = json.loads(request.content)
            payload = json.loads(args["input"][0]["content"][0]["text"])
            key = digest(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode())
            expected = labels[key]
            config = (args["model"], args["reasoning"]["effort"])
            with lock:
                requests[config, key] += 1
                attempt = requests[config, key]
            if config == timeout_config and key == next(iter(labels)) and attempt == 1:
                raise httpx.ReadTimeout("mock timeout", request=request)
            outcome = "match" if config == unsafe_config else expected
            answer = {"fields": [{
                "field": payload["ambiguous_fields"][0]["field"], "outcome": outcome.title(),
                "explanation": "Simulated outcome.",
                "failure_reason": "confirmed discrepancy" if outcome == "mismatch" else None,
            }]}
            return httpx.Response(200, json={
                "id": "resp_mock", "object": "response", "model": args["model"], "created_at": 1,
                "status": "completed", "usage": {
                    "input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                    "input_tokens_details": {"cached_tokens": 10},
                    "output_tokens_details": {"reasoning_tokens": 0},
                },
                "output": [{
                    "type": "message", "id": "msg_mock", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": json.dumps(answer), "annotations": []}],
                }],
            })

        journal = io.StringIO()
        with OpenAI(api_key="offline-test", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            report = sweep(client, plan, cases, journal)

        self.assertEqual((len(requests), sum(requests.values())), (154, 155))
        self.assertEqual(len(journal.getvalue().splitlines()), 198)
        configs = {(row["model"], row["reasoning"]): row for row in report["configurations"]}
        timed = configs[timeout_config]
        self.assertEqual((timed["timeouts"], timed["measurements"]["retries"], timed["unpriced_attempts"]), (1, 1, 1))
        self.assertEqual(timed["workflow"]["correct"], 18)
        self.assertIsNone(timed["rank"])
        unsafe = configs[unsafe_config]
        self.assertEqual(unsafe["workflow"]["false_accepts_introduced"], 7)
        self.assertEqual(unsafe["ai_eligible"]["correct"], 7)
        candidate = report["holdout_candidate"]
        self.assertNotEqual((candidate["model"], candidate["reasoning"]), unsafe_config)
