"""Run only the approved final submission smoke panel with a shared spend limit."""

import argparse
import json
from pathlib import Path
from threading import Lock

from openai import OpenAI, OpenAIError

from kyb.agents import estimate, routing_settings
from kyb.cedarlocate import SEARCH_PRICE
from kyb.evaluate import run


BUDGET = 0.65
ROUTES = {
    "extraction": ("gpt-6.2-sol", "medium"),
    "cedar_guard": ("gpt-6.2-sol", "medium"),
    "address_verification": ("gpt-6-luna", "low"),
    "validation": ("gpt-6-luna", "medium"),
}
FIXTURE_CASES = [f"CP-K{index}" for index in (102, 103, 104, 111, 121, 123, 126, 129)]
HOSTED_CASES = ["CP-K121", "CP-K122"]
SEMANTIC_CASES = ["CP-K102"]


class SpendLimit(OpenAIError):
    """A request was withheld to preserve the approved spending limit."""


class BudgetedResponses:
    """Reserve conservative estimated charges before concurrent requests can dispatch."""

    def __init__(self, client, *, limit=BUDGET):
        self.client = client
        self.limit = limit
        self.responses = self
        self.lock = Lock()
        self.priced = 0.0
        self.reserved = 0.0
        self.unknown = 0.0
        self.dispatched = 0
        self.withheld = 0
        self.blocked = False

    def create(self, **request):
        search = any(tool["type"] == "web_search" for tool in request.get("tools", []))
        # Image data is billed as visual tokens, not as its base64 bytes. Use a
        # generous per-page allowance and UTF-8 byte count for the text and schema.
        image_pages = 0

        def strip_images(value):
            nonlocal image_pages
            if isinstance(value, dict):
                if value.get("type") == "input_image":
                    image_pages += 1
                    return {"type": "input_image"}
                return {key: strip_images(item) for key, item in value.items()}
            if isinstance(value, list):
                return [strip_images(item) for item in value]
            return value

        text_bytes = len(json.dumps(strip_images(request), ensure_ascii=False).encode("utf-8"))
        tool_calls = request["max_tool_calls"] + 2 if search else 0
        reserve = estimate(request["model"], {
            "input": text_bytes + 7000 * image_pages + 48_000 * bool(search),
            "cached": 0, "output": request["max_output_tokens"],
        }) + tool_calls * SEARCH_PRICE
        with self.lock:
            if self.blocked or self.priced + self.reserved + self.unknown + reserve > self.limit:
                self.withheld += 1
                raise SpendLimit("Estimated maximum cost would exceed the approved limit.")
            self.reserved += reserve
            self.dispatched += 1
        actual = None
        try:
            response = self.client.responses.create(**request)
            if usage := response.usage:
                actual = estimate(response.model, {
                    "input": usage.input_tokens,
                    "cached": getattr(usage.input_tokens_details, "cached_tokens", 0) or 0,
                    "output": usage.output_tokens,
                })
                if actual is not None and search:
                    actual += SEARCH_PRICE * sum(item.type == "web_search_call" for item in response.output or [])
            return response
        finally:
            with self.lock:
                self.reserved -= reserve
                if actual is None:
                    self.unknown += reserve
                else:
                    self.priced += actual
                    self.blocked |= actual > reserve

    def totals(self):
        return {"limit_usd": self.limit, "priced_usd": self.priced, "unknown_reserved_usd": self.unknown,
                "requests_dispatched": self.dispatched, "requests_withheld": self.withheld}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for the three reports.")
    args = parser.parse_args()
    models, efforts = routing_settings()
    if {stage: (model, efforts[stage]) for stage, model in models.items()} != ROUTES:
        parser.error("Effective routing differs from the approved submission routes.")

    args.output_dir.mkdir(parents=True, exist_ok=False)

    def progress(row):
        print(row["id"], row["expected"]["outcome"], "->", row["actual"], row["reason"], flush=True)
        with (args.output_dir / "case-progress.jsonl").open("a") as handle:
            handle.write(json.dumps(row) + "\n")

    panels = [
        ("scored", FIXTURE_CASES, {}),
        ("hosted", HOSTED_CASES, {"use_live_address": True,
                                 "expected_outcomes": dict.fromkeys(HOSTED_CASES, "more_evidence")}),
        ("semantic", SEMANTIC_CASES,
         {"submitted_addresses": {"CP-K102": "Lantern Avenue 410, Portland, OR 97205"}}),
    ]
    with OpenAI(timeout=60, max_retries=0) as sdk:
        client = BudgetedResponses(sdk)
        for name, ids, options in panels:
            print("Starting", name, "panel", flush=True)
            report = run(ids, models, progress=progress, efforts=efforts, client=client,
                         routing_source="Submission smoke, model and reasoning routes pinned", **options)
            report["routing_label"] = f"Submission smoke · {name}"
            report["submission_smoke"] = {"panel": name, "budget": client.totals()}
            (args.output_dir / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps(client.totals()), flush=True)


if __name__ == "__main__":
    main()
