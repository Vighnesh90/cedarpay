"""Verify CedarPay estimates use reported usage and explicit assumptions."""

from decimal import Decimal
import os
import unittest
from unittest.mock import patch

from financials import estimate_investigation, estimate_monthly


USAGE = {
    "model": "gpt-5.4-mini-2026-03-17",
    "input_tokens": 1000,
    "cached_input_tokens": 500,
    "output_tokens": 250,
    "file_search_calls": 2,
}


class FinancialTests(unittest.TestCase):
    def test_reported_cache_and_each_file_search_call_are_priced(self):
        with patch.dict(os.environ, {}, clear=True):
            estimate = estimate_investigation(USAGE)

        self.assertEqual(estimate.model, USAGE["model"])
        self.assertEqual(estimate.uncached_input_tokens, 500)
        self.assertEqual(estimate.input_cost_usd, Decimal("0.000375"))
        self.assertEqual(estimate.cached_input_cost_usd, Decimal("0.0000375"))
        self.assertEqual(estimate.output_cost_usd, Decimal("0.001125"))
        self.assertEqual(estimate.token_cost_usd, Decimal("0.0015375"))
        self.assertEqual(estimate.file_search_cost_usd, Decimal("0.005"))
        self.assertEqual(estimate.total_cost_usd, Decimal("0.0065375"))

    def test_missing_cached_usage_does_not_become_a_reported_zero(self):
        with patch.dict(os.environ, {}, clear=True):
            omitted = estimate_investigation({**USAGE, "cached_input_tokens": None})
            observed_zero = estimate_investigation({**USAGE, "cached_input_tokens": 0})

        self.assertIsNone(omitted.cached_input_tokens)
        self.assertEqual(observed_zero.cached_input_tokens, 0)
        self.assertEqual(omitted.uncached_input_tokens, 1000)
        self.assertEqual(omitted.total_cost_usd, observed_zero.total_cost_usd)

    def test_custom_rates_fall_back_to_standard_input_if_cached_rate_is_unknown(self):
        usage = {**USAGE, "model": "custom-model"}
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(estimate_investigation(usage))
        with patch.dict(os.environ, {
            "OPENAI_INPUT_USD_PER_M": "2", "OPENAI_OUTPUT_USD_PER_M": "6",
        }, clear=True):
            estimate = estimate_investigation(usage)

        self.assertTrue(estimate.uses_configured_rates)
        self.assertTrue(estimate.uses_uncached_rate_for_cached)
        self.assertEqual(estimate.cached_input_cost_usd, Decimal("0.001"))
        self.assertEqual(estimate.token_cost_usd, Decimal("0.0035"))

    def test_monthly_capacity_and_api_cost_use_the_eligible_case_count(self):
        with patch.dict(os.environ, {}, clear=True):
            monthly = estimate_monthly(estimate_investigation(USAGE))

        self.assertEqual(monthly.eligible_cases, 1200)
        self.assertEqual(monthly.minutes_saved_per_case, 8)
        self.assertEqual(monthly.staff_hours_freed, 160)
        self.assertEqual(monthly.gross_capacity_sgd, 6400)
        self.assertEqual(monthly.usd_to_sgd, Decimal("1.35"))
        self.assertEqual(monthly.monthly_api_usd, Decimal("7.845"))
        self.assertEqual(monthly.monthly_api_sgd, Decimal("10.59075"))
        self.assertEqual(monthly.capacity_less_api_sgd, Decimal("6389.40925"))

    def test_missing_usage_or_invalid_exchange_rate_does_not_invent_cost(self):
        with patch.dict(os.environ, {"CEDARPAY_USD_TO_SGD": "NaN"}, clear=True):
            invalid_exchange = estimate_monthly(estimate_investigation(USAGE))
            missing_usage = estimate_monthly(estimate_investigation({**USAGE, "output_tokens": None}))

        self.assertEqual(invalid_exchange.monthly_api_usd, Decimal("7.845"))
        self.assertIsNone(invalid_exchange.monthly_api_sgd)
        self.assertIsNone(invalid_exchange.capacity_less_api_sgd)
        self.assertEqual(missing_usage.gross_capacity_sgd, 6400)
        self.assertIsNone(missing_usage.monthly_api_usd)


if __name__ == "__main__":
    unittest.main()
