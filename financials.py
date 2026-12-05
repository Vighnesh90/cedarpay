"""Estimate API charges and illustrative support capacity from explicit rates."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import os


DEFAULT_MODEL = "gpt-5.4-mini"
DEFAULT_RATES = (Decimal("0.75"), Decimal("4.50"))
DEFAULT_CACHED_INPUT_RATE = Decimal("0.075")
FILE_SEARCH_USD_PER_CALL = Decimal("0.0025")
DEFAULT_USD_TO_SGD = Decimal("1.35")
TOKENS_PER_MILLION = Decimal("1000000")


def _decimal_setting(name, default=None):
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        result = Decimal(value)
    except InvalidOperation:
        return None
    return result if result.is_finite() and result >= 0 else None


@dataclass(frozen=True)
class InvestigationEstimate:
    model: str
    input_tokens: int
    cached_input_tokens: int | None
    output_tokens: int
    input_rate: Decimal
    cached_input_rate: Decimal | None
    output_rate: Decimal
    file_search_calls: int
    uses_configured_rates: bool

    @property
    def uncached_input_tokens(self):
        return self.input_tokens - (self.cached_input_tokens or 0)

    @property
    def effective_cached_input_rate(self):
        return self.input_rate if self.cached_input_rate is None else self.cached_input_rate

    @property
    def uses_uncached_rate_for_cached(self):
        return bool(self.cached_input_tokens) and self.cached_input_rate is None

    @property
    def input_cost_usd(self):
        return self.uncached_input_tokens * self.input_rate / TOKENS_PER_MILLION

    @property
    def cached_input_cost_usd(self):
        return (self.cached_input_tokens or 0) * self.effective_cached_input_rate / TOKENS_PER_MILLION

    @property
    def output_cost_usd(self):
        return self.output_tokens * self.output_rate / TOKENS_PER_MILLION

    @property
    def token_cost_usd(self):
        return self.input_cost_usd + self.cached_input_cost_usd + self.output_cost_usd

    @property
    def file_search_cost_usd(self):
        return self.file_search_calls * FILE_SEARCH_USD_PER_CALL

    @property
    def total_cost_usd(self):
        return self.token_cost_usd + self.file_search_cost_usd


def estimate_investigation(telemetry):
    """Use reported usage and price unavailable cached counts as uncached input."""
    model = telemetry.get("model")
    if not isinstance(model, str) or not model:
        return None

    default_input, default_output, default_cached = None, None, None
    if model == DEFAULT_MODEL or model.startswith(f"{DEFAULT_MODEL}-"):
        default_input, default_output = DEFAULT_RATES
        default_cached = DEFAULT_CACHED_INPUT_RATE

    input_setting = "OPENAI_INPUT_USD_PER_M"
    output_setting = "OPENAI_OUTPUT_USD_PER_M"
    cached_setting = "OPENAI_CACHED_INPUT_USD_PER_M"
    input_rate = _decimal_setting(input_setting, default_input)
    output_rate = _decimal_setting(output_setting, default_output)
    cached_rate = _decimal_setting(cached_setting, default_cached)
    if input_rate is None or output_rate is None:
        return None

    input_tokens = telemetry.get("input_tokens")
    output_tokens = telemetry.get("output_tokens")
    cached_tokens = telemetry.get("cached_input_tokens")
    # Direct-context reports predate File Search and omit this count.
    file_search_calls = telemetry.get("file_search_calls", 0)
    counts = (input_tokens, output_tokens, cached_tokens or 0, file_search_calls)
    if any(type(count) is not int or count < 0 for count in counts):
        return None
    if cached_tokens is not None and (type(cached_tokens) is not int or cached_tokens > input_tokens):
        return None

    return InvestigationEstimate(
        model=model,
        input_tokens=input_tokens,
        cached_input_tokens=cached_tokens,
        output_tokens=output_tokens,
        input_rate=input_rate,
        cached_input_rate=cached_rate,
        output_rate=output_rate,
        file_search_calls=file_search_calls,
        uses_configured_rates=any(
            os.getenv(name, "").strip() for name in (input_setting, cached_setting, output_setting)
        ),
    )


@dataclass(frozen=True)
class MonthlyEstimate:
    investigation: InvestigationEstimate | None
    usd_to_sgd: Decimal | None
    monthly_inquiries: int = 2000
    eligibility_rate: Decimal = Decimal("0.60")
    manual_minutes: int = 12
    assisted_minutes: int = 4
    sgd_per_hour: Decimal = Decimal("40")

    @property
    def eligible_cases(self):
        return int(self.monthly_inquiries * self.eligibility_rate)

    @property
    def minutes_saved_per_case(self):
        return self.manual_minutes - self.assisted_minutes

    @property
    def staff_hours_freed(self):
        return Decimal(self.eligible_cases * self.minutes_saved_per_case) / 60

    @property
    def gross_capacity_sgd(self):
        return self.staff_hours_freed * self.sgd_per_hour

    @property
    def monthly_api_usd(self):
        if self.investigation is None:
            return None
        return self.eligible_cases * self.investigation.total_cost_usd

    @property
    def monthly_api_sgd(self):
        monthly_api_usd = self.monthly_api_usd
        if self.usd_to_sgd is None or monthly_api_usd is None:
            return None
        return monthly_api_usd * self.usd_to_sgd

    @property
    def capacity_less_api_sgd(self):
        monthly_api_sgd = self.monthly_api_sgd
        if monthly_api_sgd is None:
            return None
        return self.gross_capacity_sgd - monthly_api_sgd


def estimate_monthly(estimate):
    """Project one observed investigation to the eligible monthly volume."""
    usd_to_sgd = _decimal_setting("CEDARPAY_USD_TO_SGD", DEFAULT_USD_TO_SGD)
    return MonthlyEstimate(estimate, usd_to_sgd if usd_to_sgd else None)
