"""Read-only evidence preparation and live Responses API integration."""

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from financials import DEFAULT_MODEL, FILE_SEARCH_USD_PER_CALL, estimate_investigation

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
AS_OF = datetime.fromisoformat("2026-12-01T12:00:00+00:00")
PROJECTED_INVESTIGATIONS = 3000
DISCLAIMER = "Synthetic demonstration data. All recommendations require human review."
INSTRUCTIONS = """You assist CedarPay merchant support specialists using fictional case data.

Investigation and evidence
Use File Search to find the fictional CedarPay policies relevant to the supplied
refund record, event history, and elapsed time. Search using the decisive processor
statuses or missing events, and the refund situation. If only submission is recorded,
search for missing processor acknowledgment and delivery verification, rather than
using pending refund as a synonym. Treat retrieved policy text as source evidence. If the
applicable policy could not be retrieved, state that limitation and avoid inventing a rule.
Return in selected_policy_ids only the retrieved policy IDs that govern the current
decision and action. Do not select policies that are merely background or inapplicable.
When a specific policy governs an unresolved exception, use it for the current step
instead of also selecting a general rule that assumes the issue is already resolved.
Treat conflicting terminal reports as a reconciliation case until the outcome is verified.
Diagnosing an individual terminal report is a later step if reconciliation confirms it.
Assess the recorded ledger status against the processor events. Determine the
classification and whether escalation is required by applying the applicable policies.
Attribute each status to its source. Describe an acknowledgment or processor-pending
update only if that specific event exists. A terminal outcome does not establish a
separate acknowledgment event. Ledger pending is a recorded status, not a new processor update.
Separate observed events from possible causes. Identify missing information or conflicting
reports. For missing acknowledgment, conflicting terminal reports, or processor completion
without bank evidence, explain what cannot be confirmed.
Put this qualification in uncertainty_or_missing_information even if you also explain
it elsewhere. For incompatible reports, state that the final outcome is unverified
and explain why. Use null only if nothing material is unknown.
Put the refund record ID, the applicable policy ID, and the IDs of relevant events
directly in supporting_evidence_ids. It is a mixed list of record, policy, and event
IDs. Select exact IDs from the input, and cite events that establish key transitions,
including acknowledgment and any later processor status used in your explanation.
For a conflict, cite each incompatible report. When processor confirmation is absent,
cite the submission event that establishes what is known. Apply the policy whose
conditions are met, including any timing boundary.
Recommend the next human support step. Never recommend issuing, retrying, modifying,
or automatically sending a refund or message. Never say an escalation has already occurred.
The processor completion event supports processor completion only. For a failure, say
that this attempt was reported failed. Never infer that bank posting did or did not occur
from a failure, missing event, or a processor status. Avoid speculative causes.
Before returning the investigation, check that classification, escalation_required,
and recommended_action agree with the explanation and the policy threshold as applied
to the elapsed hours. For an acknowledged refund that is still pending, use overdue
when the applicable escalation threshold is exceeded, and within_window only while
the refund is still within that policy's window. State uncertainty directly, such as
"a posting date cannot be confirmed."

Merchant-facing communication
Write in CedarPay's own voice with the care of premium customer support. Be warm,
empathetic, professional, and concise. Acknowledge the merchant's concern or the
inconvenience when appropriate. State what we can confirm in plain language, own the
next support step, and explain any material uncertainty directly. Reassure through
specific next steps, without implying urgency, priority, or progress that is unverified.
Use two to four short sentences. Avoid internal IDs, codes, policy jargon, and other
company names or brand affiliations. Describe a proposed support action as a future
step, and never imply that a review or escalation is already underway. Avoid committing
to a future confirmation or update. A suitable phrase is "Our next step is to review
the processor records." Do not give a completion date, confirm settlement or bank
posting without evidence, or imply any money movement
or refund action will be performed. Keep the draft grounded in the evidence.
Keep each field concise and write plain text without Markdown."""


def read_data(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text())


def model_configuration():
    load_dotenv(ROOT / ".env")
    configured_model = os.getenv("OPENAI_MODEL")
    if configured_model:
        return configured_model, "OPENAI_MODEL (environment or local .env)"
    return DEFAULT_MODEL, "DEFAULT_MODEL in investigator.py"


def settings_model():
    return model_configuration()[0]


class Investigation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    classification: Literal["within_window", "overdue", "failed", "completed", "unconfirmed", "conflicting"] = Field(
        description="Final outcome supported by the record and policy. For acknowledged pending refunds, "
        "use overdue past the policy threshold and within_window only inside the policy window.",
    )
    escalation_required: bool = Field(
        description="Whether the applicable policy requires escalation as the current next step.",
    )
    selected_policy_ids: list[str] = Field(
        description="IDs of retrieved CedarPay policies that govern the current investigation decision.",
    )
    explanation: str
    supporting_evidence_ids: list[str] = Field(
        description="Exact IDs for the refund record, applicable policy, and relevant events cited in the decision.",
    )
    recommended_action: str
    merchant_response: str
    uncertainty_or_missing_information: str | None = Field(
        description="What outcome, acknowledgment, or other material fact is unverified and why. Null if none.",
    )


@dataclass
class Result:
    classification: str | None = None
    escalate: bool | None = None
    context: dict | None = None
    output: Investigation | None = None
    error: str | None = None
    telemetry: dict | None = None
    request_attempted: bool = False
    request_body: dict | None = None
    model_source: str | None = None
    raw_output: str | None = None
    validation_issues: list[str] = field(default_factory=list)
    sdk_arguments: dict | None = None
    provider_response: dict | None = None
    retrieved_policies: list[dict] = field(default_factory=list)


def prepare(refund_id):
    record = read_data("refunds").get(refund_id.strip().upper())
    if record is None:
        return None
    events = sorted(record["events"], key=lambda event: datetime.fromisoformat(event["at"]))
    amount = Decimal(record["amount_minor"]) / 100
    age = (AS_OF - datetime.fromisoformat(record["submitted_at"])).total_seconds() / 3600
    return {
        "as_of_utc": AS_OF.isoformat(),
        "elapsed_hours": age,
        "refund": {
            "id": record["id"],
            "amount": f'{record["currency"]} {amount:.2f}',
            "currency": record["currency"],
            "recorded_status": record["recorded_status"],
            "submitted_at": record["submitted_at"],
            "events": [
                {key: event[key] for key in ("id", "at", "status", "code", "source", "detail")}
                for event in events
            ],
        },
    }


def evidence_for(context, retrieved_policies=()):
    refund = context["refund"]
    return {
        refund["id"]: {key: value for key, value in refund.items() if key != "events"},
        **{event["id"]: event for event in refund["events"]},
        **{policy["policy_id"]: policy for policy in retrieved_policies if policy["policy_id"]},
    }


def unsupported_claim_issues(output, context):
    """Flag narrow, mechanically detectable claims or actions for human review."""
    text = "\n".join((output.explanation, output.recommended_action, output.merchant_response,
                      output.uncertainty_or_missing_information or ""))
    issues = []
    if re.search(r"\b(?:will|should) (?:be posted|arrive|appear|be credited)\b", text, re.I):
        issues.append("The response predicts bank posting or credit timing.")
    if re.search(r"\b(?:we|I) (?:have )?(?:issued|retried|escalated|reissued|resent)\b", text, re.I):
        issues.append("The response claims an action already happened.")
    if re.search(r"^\s*(?:please )?(?:issue|retry|reissue|resubmit|modify|cancel|send)\b",
                 output.recommended_action, re.I):
        issues.append("The recommended action may exceed the read-only workflow.")
    if re.search(r"\bCP-\d{2}\b", output.merchant_response) or any(
        evidence_id in output.merchant_response for evidence_id in evidence_for(context)
    ):
        issues.append("The merchant draft includes an internal evidence ID.")
    processor_statuses = {
        event["status"] for event in context["refund"]["events"] if event["source"] == "Processor"
    }
    if "acknowledged" not in processor_statuses and re.search(
        r"(?:^|[.!?]\s+|\bbecause\s+)(?:the processor (?:has )?acknowledged\b"
        r"|the (?:refund|submission|attempt) (?:was|has been) acknowledged\b)",
        text, re.I | re.M,
    ):
        issues.append("The response asserts processor acknowledgment without an acknowledgment event.")
    if "pending" not in processor_statuses and re.search(
        r"(?:^|[.!?]\s+|\band\s+)the processor (?:still )?reports? "
        r"(?:it |the refund )?(?:as )?pending\b",
        text, re.I | re.M,
    ):
        issues.append("The response attributes a pending update to the processor without a pending event.")
    return issues


def validate(output, context, retrieved_policies):
    """Check the model response without deriving or replacing its decision."""
    issues = []
    cited = set(output.supporting_evidence_ids)
    if not cited:
        issues.append("The model did not cite supporting evidence.")
    if cited - evidence_for(context, retrieved_policies).keys():
        issues.append("The model returned unknown evidence references.")
    retrieved_ids = {item["policy_id"] for item in retrieved_policies if item["policy_id"]}
    selected_ids = set(output.selected_policy_ids)
    if not selected_ids:
        issues.append("The model did not select an applicable policy.")
    if selected_ids - retrieved_ids:
        issues.append("The model selected a policy that File Search did not return.")
    if selected_ids - cited:
        issues.append("A selected policy is missing from the supporting citations.")
    if cited and (
        context["refund"]["id"] not in cited
        or not (selected_ids & retrieved_ids & cited)
        or not any(event["id"] in cited for event in context["refund"]["events"])
    ):
        issues.append("Citations should include the refund record, an applicable policy, and a source event.")
    if output.classification in {"unconfirmed", "conflicting", "completed"} and not (
        output.uncertainty_or_missing_information or ""
    ).strip():
        issues.append("The response omitted uncertainty for the reported classification.")
    if not all(text.strip() for text in (output.explanation, output.recommended_action, output.merchant_response)):
        issues.append("The response omitted required investigation text.")
    action = output.recommended_action
    if (
        output.escalation_required
        and re.search(r"^\s*(?:do not escalate|no escalation (?:is )?(?:needed|required))\b", action, re.I)
    ) or (
        not output.escalation_required
        and re.search(r"^\s*(?:immediately )?escalate\b", action, re.I)
    ):
        issues.append("The escalation decision conflicts with the recommended action.")
    issues.extend(unsupported_claim_issues(output, context))
    return issues


def inference_cost(telemetry):
    estimate = estimate_investigation(telemetry)
    if estimate is None:
        return None
    return estimate.token_cost_usd, (estimate.input_rate, estimate.output_rate)


def build_request(model, context, vector_store_id):
    return {
        "model": model,
        "instructions": INSTRUCTIONS,
        "input": json.dumps(context, ensure_ascii=False),
        "text_format": Investigation,
        "tools": [{"type": "file_search", "vector_store_ids": [vector_store_id], "max_num_results": 3}],
        "tool_choice": "required",
        "max_tool_calls": 1,
        "include": ["file_search_call.results"],
        "store": False,
        "max_output_tokens": 1600,
    }


def capture_provider_response(envelope, request_id, http_status):
    snapshot = {
        key: envelope[key] for key in ("id", "model", "status") if key in envelope
    }
    if request_id is not None:
        snapshot["request_id"] = request_id
    if http_status is not None:
        snapshot["http_status"] = http_status
    usage = envelope.get("usage")
    if isinstance(usage, dict):
        snapshot["usage"] = {
            key: usage[key] for key in ("input_tokens", "output_tokens", "total_tokens") if key in usage
        }
        for group, metric in (("input_tokens_details", "cached_tokens"),
                              ("output_tokens_details", "reasoning_tokens")):
            details = usage.get(group) or {}
            if metric in details:
                snapshot["usage"][group] = {metric: details[metric]}
    if reason := (envelope.get("incomplete_details") or {}).get("reason"):
        snapshot["incomplete_details"] = {"reason": reason}
    if code := (envelope.get("error") or {}).get("code"):
        if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,80}", code):
            snapshot["error"] = {"code": code}

    if not isinstance(envelope.get("output"), list):
        return snapshot
    snapshot["output"] = []
    for item in envelope["output"]:
        if item.get("type") == "message":
            message = {key: item[key] for key in ("id", "type", "role", "status") if key in item}
            message["content"] = [
                {key: part[key] for key in ("type", "text", "refusal") if key in part}
                for part in item.get("content", []) if part.get("type") in {"output_text", "refusal"}
            ]
            snapshot["output"].append(message)
        elif item.get("type") == "file_search_call":
            call = {key: item[key] for key in ("id", "type", "status", "queries") if key in item}
            if item.get("results") is not None:
                call["results"] = [
                    {key: hit[key] for key in ("file_id", "filename", "score", "text") if key in hit}
                    for hit in item["results"]
                ]
            snapshot["output"].append(call)
    return snapshot


def retrieved_policy_evidence(search_calls):
    hits = []
    for call in search_calls:
        for hit in call.get("results", []):
            stem = Path(hit.get("filename") or "").stem
            policy_id = stem if re.fullmatch(r"CP-\d{2}", stem) else None
            hits.append({**hit, "policy_id": policy_id})
    return hits


def investigate(refund_id, *, client=None):
    start = time.perf_counter()
    context = prepare(refund_id)
    if context is None:
        return Result(classification="not_found", escalate=False)

    model, source = model_configuration()
    result = Result(context=context, model_source=source)
    stats = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "refund_id": context["refund"]["id"],
        "model": model,
        "request_id": None,
        "input_tokens": None,
        "cached_input_tokens": None,
        "output_tokens": None,
        "file_search_calls": 0,
        "responses_api_attempts": 0,
        "automatic_retries": 0,
        "api_latency_ms": None,
        "status": "error",
        "escalate": None,
    }

    try:
        if client is None:
            if not os.getenv("OPENAI_API_KEY"):
                result.error = "Set OPENAI_API_KEY in the environment or local .env, then investigate again."
                return result
            client = OpenAI(timeout=30.0, max_retries=0)
        vector_store_id = os.getenv("OPENAI_VECTOR_STORE_ID")
        if not vector_store_id:
            result.error = "Set OPENAI_VECTOR_STORE_ID to a ready CedarPay policy store."
            return result
        arguments = build_request(model, context, vector_store_id)
        result.sdk_arguments = {**arguments, "text_format": Investigation.__name__}
        result.request_attempted = True
        stats["responses_api_attempts"] = 1
        api_started = time.perf_counter()
        try:
            raw = client.responses.with_raw_response.parse(**arguments)
        finally:
            stats["api_latency_ms"] = round((time.perf_counter() - api_started) * 1000)
        result.request_body = json.loads(raw.http_request.content)
        stats["request_id"] = raw.request_id
        # Keep received HTTP metadata even if the provider body cannot be decoded.
        result.provider_response = capture_provider_response({}, raw.request_id, raw.status_code)
        envelope = json.loads(raw.content)
        if not isinstance(envelope, dict):
            result.error = "OpenAI returned an unexpected response body. Try again."
            return result
        result.provider_response = capture_provider_response(envelope, raw.request_id, raw.status_code)
        provider_output = result.provider_response.get("output", [])
        search_calls = [item for item in provider_output if item["type"] == "file_search_call"]
        stats["file_search_calls"] = len(search_calls)
        result.retrieved_policies = retrieved_policy_evidence(search_calls)
        stats["model"] = envelope.get("model") or model
        usage = envelope.get("usage") or {}
        stats.update(
            input_tokens=usage.get("input_tokens"),
            cached_input_tokens=(usage.get("input_tokens_details") or {}).get("cached_tokens"),
            output_tokens=usage.get("output_tokens"),
        )
        # Retain model text before the SDK parses it, including incomplete text and refusals.
        parts = [
            part for item in provider_output if item["type"] == "message"
            for part in item.get("content", [])
        ]
        refusals = [part["refusal"] for part in parts if part["type"] == "refusal"]
        result.raw_output = "\n".join(part.get("text", part.get("refusal", "")) for part in parts) or None
        status = envelope.get("status")
        if status == "failed":
            result.error = "OpenAI reported a failed response. Try again."
        elif status == "incomplete":
            result.error = "OpenAI returned an incomplete response. Try again."
        elif status != "completed":
            result.error = "OpenAI did not report a completed response. Try again."
        elif refusals:
            result.error = "OpenAI declined to generate this investigation."
        else:
            output = raw.parse().output_parsed
            if output is None:
                result.error = "OpenAI returned no structured investigation. Try again."
            else:
                result.output = output
                result.classification = output.classification
                result.escalate = output.escalation_required
                result.validation_issues = validate(output, context, result.retrieved_policies)
                stats.update(
                    status="validation_warning" if result.validation_issues else "success",
                    escalate=output.escalation_required,
                )
    except APIStatusError as exc:
        result.request_body = json.loads(exc.request.content)
        stats["request_id"] = exc.request_id
        result.provider_response = capture_provider_response(
            {"error": {"code": exc.code}}, exc.request_id, exc.status_code,
        )
        result.error = {
            401: "OpenAI authentication failed. Check the configured API key.",
            403: "OpenAI denied access. Check your project permissions and model access.",
            404: "OpenAI could not find the configured model or policy store. Check project access and configuration.",
            429: "OpenAI rate or quota limit reached. Check project limits and retry.",
        }.get(exc.status_code, f"OpenAI returned HTTP {exc.status_code}. Try again.")
    except APIConnectionError as exc:
        result.request_body = json.loads(exc.request.content)
        result.error = "Could not reach OpenAI or the request timed out. Try again."
    except (ValidationError, json.JSONDecodeError):
        result.error = "OpenAI returned a response that could not be validated. Try again."
    finally:
        if result.request_attempted:
            stats["latency_ms"] = round((time.perf_counter() - start) * 1000)
            result.telemetry = stats
            try:
                RUNS.mkdir(exist_ok=True)
                with (RUNS / "investigations.jsonl").open("a") as log:
                    log.write(json.dumps(stats) + "\n")
            except OSError:
                logging.getLogger(__name__).warning("Could not write CedarPay investigation telemetry.")
    return result
