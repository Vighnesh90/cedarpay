"""Regression coverage for offline cost reconciliation and the Astra contract."""

import copy
import unittest

from kyb.agents import cedar_guard_contract, estimate
from kyb.astra_extension import validate_contract
from kyb.phase1_eval import ASTRA_MODEL, usage_cost
from kyb.reconcile_costs import reconcile


class ReconciliationTests(unittest.TestCase):
    def fixture(self):
        request = {"input": [{"type": "input_image", "width": 500, "height": 800}], "max_output_tokens": 6000}
        prices = [.01, .02, .03]
        rows = [{"case_id": str(i), "exchanges": [{"request": request, "response": {
            "estimated_cost_usd": price, "status": "completed",
        }}]} for i, price in enumerate(prices)]
        rows.append({"case_id": "retry", "exchanges": [
            {"request": request, "provider_error": {"type": "APIConnectionError"}},
            {"request": request, "response": {"estimated_cost_usd": .025, "status": "completed"}},
        ]})
        return {"configurations": [{"model": "fixture", "reasoning": "low", "rows": rows,
                                    "scores": {"accuracy": 25}, "accuracy": {},
                                    "measurements": {"p50_seconds": 1, "p90_seconds": 2,
                                                     "attempted_documents": 4, "expected_documents": 4,
                                                     "average_cost_usd": None}}],
                "dataset": {"dataset_version": "fixture"}, "operating_conditions": {}}

    def test_estimate_counts_only_the_missing_attempt(self):
        raw = self.fixture()
        original = copy.deepcopy(raw)
        report = reconcile(raw, source="fixture", timeout_seconds=90, billing_access="403")
        self.assertEqual(raw, original)
        self.assertEqual(report["status"], "completed")
        item = report["ledger"][0]["missing_attempts"][0]
        self.assertEqual(item["same_case_retry_outcome"], "completed")
        self.assertAlmostEqual(item["estimate_usd"], .0225)
        config = report["configurations"][0]
        self.assertAlmostEqual(config["measurements"]["average_cost_usd"], (.085 + .0225) / 4)
        self.assertEqual(config["rank"], 1)

    def test_unknown_cost_does_not_turn_completion_into_a_partial_run(self):
        raw = self.fixture()
        raw["configurations"][0]["rows"][-1]["exchanges"][0]["request"] = {"max_output_tokens": 12000}
        report = reconcile(raw, source="fixture", timeout_seconds=90, billing_access="403")
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["ranking_status"], "provisional")
        self.assertIsNone(report["configurations"][0]["rank"])
        self.assertIsNone(report["ledger"][0]["missing_attempts"][0]["estimate_usd"])


class AstraAccessTests(unittest.TestCase):
    def test_frozen_prompt_and_schema_are_checked_independently_of_template_model(self):
        archived = {"cedar_guard": cedar_guard_contract()}
        changed = copy.deepcopy(archived)
        changed["cedar_guard"]["request"]["model"] = ASTRA_MODEL
        validate_contract("guard", changed, archived)
        changed["cedar_guard"]["request"]["instructions"] += " Added instruction."
        with self.assertRaisesRegex(ValueError, "prompt, schema or input"):
            validate_contract("guard", changed, archived)

    def test_astra_pricing_uses_measured_cache_tokens(self):
        tokens = {"input": 1000, "cached": 500, "output": 100}
        self.assertAlmostEqual(usage_cost(ASTRA_MODEL, tokens), .0082)
        self.assertAlmostEqual(estimate(ASTRA_MODEL, tokens), .0082)

    def test_incremental_guard_rounds_reuse_one_document_and_preserve_prior_results(self):
        import hashlib
        from collections import Counter, defaultdict
        from unittest.mock import Mock, patch

        from kyb import phase2_eval
        from kyb.agents import CedarGuard, StageResult
        from kyb.astra_extension import run_extension
        from kyb.core import ROOT, ingest
        from kyb.phase1_eval import ASTRA_EFFORTS, FrozenDataset

        documents = ROOT / "data" / "documents"
        cases = [
            {"id": "CP-K101", "source_type": "synthetic", "split": "development", "manipulated": True},
            {"id": "CP-K103", "source_type": "synthetic", "split": "development", "manipulated": False},
            {"id": "CP-K104", "source_type": "synthetic", "split": "holdout", "manipulated": True},
            {"id": "CP-K105", "source_type": "synthetic", "split": "holdout", "manipulated": False},
        ]
        frozen = {}
        for case in cases:
            name = f'{case["id"]}.pdf'
            payload = (documents / name).read_bytes()
            case["sha256"] = hashlib.sha256(payload).hexdigest()
            frozen[case["id"]] = ingest(name, payload)
        dataset = FrozenDataset({"dataset_version": "test", "cases": cases}, "fixture", frozen)
        prior = phase2_eval.report_shell(dataset, 33, 10)
        previous = {"source": "fixture", "ledger": [], "holdout": {"status": "completed"},
                    "configurations": [{"model": "gpt-6-luna", "reasoning": "low", "critical_failures": 1,
                                        "accuracy": {"manipulated": {"correct": 0, "documents": 1},
                                                     "unmanipulated": {"correct": 1, "documents": 1}},
                                        "scores": {"accuracy": 50},
                                        "measurements": {"p50_seconds": .01, "p90_seconds": .01, "average_cost_usd": .0001,
                                                         "attempted_documents": 2, "expected_documents": 2}}]}
        original = copy.deepcopy(previous)
        client = Mock()
        client.models.retrieve.return_value.id = ASTRA_MODEL
        calls = defaultdict(list)

        def fake_inference(doc, _client, model, effort, _contract):
            calls[doc.name].append((model, effort))
            risk = "HIGH" if doc.name in {"CP-K101.pdf", "CP-K104.pdf"} else "LOW"
            finding = {"signal": "Overlay", "page_number": 1, "affected_field": None,
                       "supporting_evidence": "The fixture shows a boundary."}
            return StageResult(output=CedarGuard(visual_tampering={
                "risk_level": risk, "rationale": "Fixture test.", "signals": [finding] if risk == "HIGH" else [],
            }), latency_ms=50, exchanges=[{"response": {"model": model, "status": "completed",
                                                         "tokens": {"input": 100, "cached": 0, "output": 20}}}])

        with patch("kyb.phase2_eval.invoke_guard", side_effect=fake_inference):
            result = run_extension("guard", phase2_eval, dataset, prior, previous, client, 15, lambda _: None)

        self.assertEqual(previous, original)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["ranking_status"], "provisional")
        self.assertEqual(result["operating_conditions"]["workers"], 5)
        self.assertEqual(result["recommendation"]["model"], ASTRA_MODEL)
        self.assertEqual(result["holdout"]["status"], "completed")
        self.assertEqual([len(calls[f"CP-K{n}.pdf"]) for n in (101, 102, 103, 104, 105)], [5, 5, 5, 1, 1])
        for name in ("CP-K101.pdf", "CP-K102.pdf", "CP-K103.pdf"):
            self.assertEqual(Counter(calls[name]), Counter((ASTRA_MODEL, effort) for effort in ASTRA_EFFORTS))
