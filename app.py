"""Streamlit workspace for CedarPay merchant support."""

import json
from html import escape

import streamlit as st

from evaluation_panel import render_evaluation
from financials import estimate_investigation, estimate_monthly
from investigator import (
    AS_OF, DEFAULT_MODEL, DISCLAIMER, FILE_SEARCH_USD_PER_CALL, PROJECTED_INVESTIGATIONS,
    investigate, model_configuration,
)
from merchant_clipboard import render_merchant_clipboard

CASES = {
    "RF-1002": "Overdue",
    "RF-1006": "Conflicting reports",
    "RF-1001": "Within window",
    "RF-1003": "Processor failure",
    "RF-1004": "Processor completed",
    "RF-1005": "Missing acknowledgment",
    "RF-1007": "Lookup miss",
    "RF-1008": "Exactly at threshold",
}
STATUS = {
    "within_window": "Within processing window",
    "overdue": "Overdue · processor pending",
    "failed": "Processor reported failure",
    "completed": "Processor completed",
    "unconfirmed": "Processor acknowledgment missing",
    "conflicting": "Conflicting processor reports",
}


def render_json(value):
    st.code(json.dumps(value, indent=2, ensure_ascii=False), language="json", wrap_lines=True)


def render_request(result):
    with st.expander("What information was sent to OpenAI?"):
        body = result.request_body
        if body is None:
            if result.request_attempted:
                st.write("The API request was attempted. Its serialized body is unavailable.")
                if result.sdk_arguments is not None:
                    st.caption("Captured SDK arguments. This is not a serialized HTTP body.")
                    render_json(result.sdk_arguments)
            else:
                st.write("No API request was made. The investigation stopped locally.")
            return
        if result.error:
            st.caption("The app captured the attempted request. A connection failure can leave delivery unconfirmed.")
        st.caption(f'Requested model · {body["model"]}  |  Source · {result.model_source}')
        content, settings, sdk, serialized = st.tabs([
            "Model-visible content", "API settings", "SDK arguments", "Serialized request",
        ])
        with content:
            st.markdown("**Instructions**")
            st.code(body["instructions"], language="text", wrap_lines=True)
            st.markdown("**Case input**")
            st.caption("The input contains synthetic refund facts. File Search retrieves policy rules. Evaluation labels stay in the grader.")
            case_input = body["input"]
            render_json(json.loads(case_input) if isinstance(case_input, str) else case_input)
        with settings:
            st.caption("These settings choose the model, constrain the response and configure tools. Tool definitions can inform the model.")
            for field in ("tools", "reasoning"):
                if field not in body:
                    st.caption(f"{field.title()} settings were not explicitly configured.")
            render_json({key: value for key, value in body.items() if key not in {"instructions", "input"}})
        with sdk:
            st.caption("Python passes the Pydantic class as text_format. The SDK serializes it to a JSON Schema in text.format.")
            if result.sdk_arguments is not None:
                render_json(result.sdk_arguments)
        with serialized:
            st.caption("HTTP request body captured after SDK serialization and formatted for readability. HTTP headers are excluded.")
            render_json(body)


def render_response(result):
    with st.expander("What information was received from OpenAI?"):
        provider = result.provider_response
        if not provider:
            if result.request_attempted:
                st.write("No provider response received.")
            else:
                st.write("No API request was made.")
            if result.error:
                st.caption(result.error)
            return

        st.text(f'Response ID: {provider.get("id") or "Not reported"}')
        st.text(f'Model: {provider.get("model") or "Not reported"}  |  Provider status: {provider.get("status") or "Not reported"}')
        if provider.get("request_id"):
            st.text(f'HTTP request ID: {provider["request_id"]}')
        if provider.get("http_status") is not None:
            st.text(f'HTTP status: {provider["http_status"]}')
        error_code = (provider.get("error") or {}).get("code")
        if error_code:
            st.text(f'Provider error code: {error_code}')
        incomplete_reason = (provider.get("incomplete_details") or {}).get("reason")
        if incomplete_reason:
            st.text(f'Incomplete reason: {incomplete_reason}')
        if result.error:
            st.caption(result.error)

        usage = provider.get("usage") or {}
        token_fields = {
            "Input": usage.get("input_tokens"),
            "Cached input": (usage.get("input_tokens_details") or {}).get("cached_tokens"),
            "Output": usage.get("output_tokens"),
            "Reasoning": (usage.get("output_tokens_details") or {}).get("reasoning_tokens"),
            "Total": usage.get("total_tokens"),
        }
        st.markdown("**Provider token usage**")
        for label, count in token_fields.items():
            token_fields[label] = "Not reported" if count is None else f"{count:,}"
        st.table([token_fields])

        original, parsed, fields = st.tabs(["Original model output", "Parsed structured output", "Provider response fields"])
        with original:
            parts = [
                part for item in provider.get("output", []) if item["type"] == "message"
                for part in item.get("content", []) if part["type"] in {"output_text", "refusal"}
            ]
            if not parts:
                st.caption("No model text or refusal was returned.")
            for index, part in enumerate(parts, start=1):
                is_refusal = part["type"] == "refusal"
                label = "Provider refusal" if is_refusal else "Original model text"
                text = part["refusal"] if is_refusal else part["text"]
                # Streamlit's text and code renderers dedent strings.
                st.text_area(f"{label} · Part {index}", value=text, height=160, disabled=True)
        with parsed:
            if result.output is None:
                st.caption("No parsed investigation is available.")
            else:
                render_json(result.output.model_dump())
        with fields:
            st.caption("Selected fields from the received response, including any File Search results. HTTP headers are excluded.")
            render_json(provider)

        st.markdown("**Application validation**")
        if result.validation_issues:
            for issue in result.validation_issues:
                st.text(issue)
        elif result.output is None:
            st.caption("Validation requires a parsed investigation.")
        else:
            st.caption("No validation issues were flagged.")


def render_technical_details(result, estimate):
    with st.expander("Technical details"):
        if not result.telemetry:
            st.caption("CedarPay measures latency and estimates cost after an API request is attempted.")
            return
        telemetry = result.telemetry
        api_latency_ms = telemetry.get("api_latency_ms")
        if api_latency_ms is not None:
            st.metric("Responses API latency", f"{api_latency_ms / 1000:.2f} seconds")
        latency_ms = telemetry.get("latency_ms")
        if latency_ms is not None:
            st.metric("End-to-end investigation latency", f"{latency_ms / 1000:.2f} seconds")
        provider = result.provider_response or {}
        st.text(f'Returned model · {provider.get("model") or "Not reported"}')
        attempts = telemetry.get("responses_api_attempts", "Not recorded")
        retries = telemetry.get("automatic_retries", "Not recorded")
        st.caption(f"Responses API attempts · {attempts}  |  Automatic retries · {retries}")
        calls = telemetry.get("file_search_calls") if provider.get("id") else None
        tool_cost = FILE_SEARCH_USD_PER_CALL * calls if calls is not None else None
        if estimate is None:
            st.caption("Token cost requires measured usage and rates for the returned model.")
        else:
            st.metric("Estimated model token cost", f"USD {estimate.token_cost_usd:.6f}")
            st.caption(f"Provider-reported input · {estimate.input_tokens:,} tokens, including any cache hits.")
            cached = estimate.cached_input_tokens
            cached_rate = estimate.effective_cached_input_rate
            st.table([
                {"Token category": "Standard input", "Tokens": f"{estimate.uncached_input_tokens:,}",
                 "USD per million": str(estimate.input_rate), "Est. USD": f"{estimate.input_cost_usd:.6f}"},
                {"Token category": "Cached input", "Tokens": f"{cached:,}" if cached is not None else "Not reported",
                 "USD per million": str(cached_rate), "Est. USD": f"{estimate.cached_input_cost_usd:.6f}"},
                {"Token category": "Output", "Tokens": f"{estimate.output_tokens:,}",
                 "USD per million": str(estimate.output_rate), "Est. USD": f"{estimate.output_cost_usd:.6f}"},
            ])
            if estimate.uses_configured_rates:
                st.caption("Rates include locally configured pricing assumptions.")
            else:
                st.markdown("[Published GPT-5.4 mini standard token rates](https://developers.openai.com/api/docs/models/gpt-5.4-mini)")
            if cached is None:
                st.caption("Cached usage was not reported. The estimate applies the standard rate to all input.")
            elif estimate.uses_uncached_rate_for_cached:
                st.caption("A cached-token rate is unavailable. The estimate uses the standard input rate for those tokens.")
        if tool_cost is not None:
            st.metric("Estimated File Search fees", f"USD {tool_cost:.4f}")
            st.caption(f"{calls} tool calls at USD {FILE_SEARCH_USD_PER_CALL} per call.")
        if estimate is not None and tool_cost is not None:
            st.metric("Estimated API cost for this investigation", f"USD {estimate.total_cost_usd:.6f}")
            projected = estimate.total_cost_usd * PROJECTED_INVESTIGATIONS
            st.metric(f"Estimated total for {PROJECTED_INVESTIGATIONS:,} similar requests", f"USD {projected:,.2f}")
            st.caption("Includes model tokens and tool calls. Vector store storage is billed separately when applicable.")


def render_financial_impact(estimate):
    with st.expander("Illustrative monthly financial impact"):
        monthly = estimate_monthly(estimate)
        st.write(
            f"{monthly.monthly_inquiries:,} inquiries per month × {monthly.eligibility_rate:.0%} eligible. "
            f"Manual handling takes {monthly.manual_minutes} minutes. Assisted handling takes "
            f"{monthly.assisted_minutes} minutes including human review. Labor capacity is valued at "
            f"SGD {monthly.sgd_per_hour:.2f} per hour."
        )
        kpis = st.columns(3)
        kpis[0].metric("Eligible cases per month", f"{monthly.eligible_cases:,}")
        kpis[1].metric("Human handling time saved per case", f"{monthly.minutes_saved_per_case} minutes")
        kpis[2].metric("Staff hours freed per month", f"{monthly.staff_hours_freed:,}")
        costs = st.columns(3)
        costs[0].metric("Gross monthly labor capacity", f"SGD {monthly.gross_capacity_sgd:,.2f}")
        if monthly.monthly_api_usd is not None:
            api_cost = f"USD {monthly.monthly_api_usd:,.2f}"
            if monthly.monthly_api_sgd is not None:
                api_cost = f"SGD {monthly.monthly_api_sgd:,.2f}"
            costs[1].metric("Estimated monthly API cost", api_cost)
            if monthly.capacity_less_api_sgd is not None:
                costs[2].metric("Capacity value less API cost", f"SGD {monthly.capacity_less_api_sgd:,.2f}")
                st.caption(f"Monthly API estimate · USD {monthly.monthly_api_usd:,.2f} before conversion.")
            st.caption(
                "Projection uses the displayed investigation's token and File Search costs for each eligible case. "
                "A manual rerun is a separate billable attempt and is outside this one-investigation-per-case assumption."
            )
        else:
            st.caption("Run an investigation with reported usage to estimate monthly API cost and the difference.")
        if monthly.usd_to_sgd is not None:
            st.caption(f"Illustrative exchange rate · USD 1 = SGD {monthly.usd_to_sgd}.")
        else:
            st.caption("SGD conversion requires a positive CEDARPAY_USD_TO_SGD setting.")
        st.caption(
            "Capacity freed represents time available for other work. Cash savings depend on staffing decisions. "
            "The difference shown excludes implementation, hosting, storage, maintenance, monitoring and other operating costs."
        )


def render_design_decisions():
    with st.expander("Model choice, cost assumptions and Codex skills"):
        model, source = model_configuration()
        st.markdown("**How the model is selected**")
        st.write(f"Configured for the next request: `{model}` · Source: {source}.")
        st.write(
            f"CedarPay uses the same selection rule for every investigation. "
            f"The process environment takes precedence over the local `.env` file. "
            f"If `OPENAI_MODEL` is empty or unset, the app uses `{DEFAULT_MODEL}`. "
            "OpenAI can return a dated model version, which appears in Technical details."
        )
        st.write(
            "GPT-5.4 mini was chosen as a cost-conscious starting point. It supports Structured Outputs "
            "and uses hosted File Search to retrieve CedarPay policies. The model determines "
            "classification, escalation, and citations. Python retrieves facts, calculates elapsed hours, "
            "and validates the response."
        )
        st.markdown("[GPT-5.4 mini capabilities and rates](https://developers.openai.com/api/docs/models/gpt-5.4-mini)")
        st.markdown("**Cost target and estimate**")
        st.write(
            "The project brief called for a cost-effective model. It set no dollar limit or spending target. "
            f"The {PROJECTED_INVESTIGATIONS:,}-request figure is an illustrative volume from the brief. "
            "It scales the cost of the displayed request."
        )
        st.write(
            "The estimate prices standard input, cached input and output separately, "
            "then adds the fee for each observed File Search call. Use the local environment "
            "or `.env` to set model rate overrides and the illustrative USD-to-SGD exchange rate."
        )
        st.markdown("**Development skill and runtime instructions**")
        st.write(
            "OpenAI Docs is a Codex skill. Its workflow guides Codex to official documentation "
            "when implementing the API call or checking model support and prices. CedarPay "
            "runs independently of Codex and loads no skills at runtime."
        )
        st.write(
            "“You assist CedarPay merchant support specialists…” opens the app's model prompt. "
            "Python sends the whole prompt with every investigation to set the model's task, "
            "evidence rules and merchant-facing tone. You can read it under Model-visible content."
        )
        st.markdown("[How Codex skills work](https://developers.openai.com/plugins/concepts/skills)")


def render_refund_events(events, cited_ids=None):
    columns = [
        ("id", "Evidence ID", "5.8rem"),
        ("at", "Timestamp", "15%"),
        ("source", "Source", "5.6rem"),
        ("status", "Status", "11%"),
        ("code", "Code", "13%"),
        ("detail", "Detail", "auto"),
    ]
    if cited_ids is not None:
        columns.append(("cited", "Cited by model", "10%"))
        events = [{**event, "cited": "Yes" if event["id"] in cited_ids else "—"} for event in events]
    widths = "".join(f'<col style="width: {width}">' for _, _, width in columns)
    headers = "".join(f'<th scope="col">{label}</th>' for _, label, _ in columns)
    rows = "".join(
        "<tr>" + "".join(f"<td>{escape(str(event[key]))}</td>" for key, _, _ in columns) + "</tr>"
        for event in events
    )
    st.html(f"""
        <style>
            .cedarpay-refund-events {{
                width: 100%;
                table-layout: fixed;
                border-collapse: collapse;
                font-size: 0.875rem;
            }}
            .cedarpay-refund-events th,
            .cedarpay-refund-events td {{
                border: 1px solid color-mix(in srgb, currentColor 15%, transparent);
                padding: 0.4rem 0.5rem;
                text-align: left;
                vertical-align: top;
                white-space: pre-wrap;
                overflow-wrap: anywhere;
            }}
            .cedarpay-refund-events th {{
                background-color: color-mix(in srgb, currentColor 5%, transparent);
            }}
        </style>
        <table class="cedarpay-refund-events" aria-label="Refund event history">
            <colgroup>{widths}</colgroup>
            <thead><tr>{headers}</tr></thead>
            <tbody>{rows}</tbody>
        </table>
    """)


def render_evidence(result):
    refund = result.context["refund"]
    output = result.output
    citations = output.supporting_evidence_ids if output else []
    cited_ids = set(citations)
    with st.expander("Supporting evidence", expanded=True):
        st.caption(f'Recorded ledger status · {refund["recorded_status"]}  |  Submitted · {refund["submitted_at"]}')
        render_refund_events(refund["events"], cited_ids if output else None)
        if output:
            st.caption("Model citations · " + ", ".join(citations) if citations else "The model provided no citations.")
        retrieved = result.retrieved_policies
        selected, search = st.tabs(["Policies selected by the model", "Policies retrieved by File Search"])
        with selected:
            policy_ids = output.selected_policy_ids if output else []
            if not policy_ids:
                st.caption("No model policy selection is available.")
            for policy_id in policy_ids:
                st.text(policy_id)
                snippets = [
                    item["text"] for item in retrieved
                    if item["policy_id"] == policy_id and item.get("text")
                ]
                if snippets:
                    for snippet in dict.fromkeys(snippets):
                        st.text(snippet)
                else:
                    st.caption("This policy ID could not be matched to a retrieved result.")
        with search:
            if retrieved:
                st.dataframe([
                    {
                        "Policy ID": item.get("policy_id") or "Unidentified",
                        "Source file": item.get("filename"),
                        "Score": item.get("score"),
                    }
                    for item in retrieved
                ], hide_index=True, use_container_width=True)
                st.caption("Open the received response to inspect the snippets and search queries.")
            else:
                st.caption("No File Search results are available for this investigation.")


st.set_page_config(page_title="CedarPay | Refund Investigation Copilot", page_icon="🌲", layout="wide")
st.caption("CEDARPAY  /  MERCHANT SUPPORT")
st.title("Refund Investigation Copilot")
st.caption(DISCLAIMER)
st.caption(f"Fixed case snapshot · {AS_OF:%d %b %Y, %H:%M} UTC")
with st.form("lookup"):
    left, right = st.columns(2)
    chosen = left.selectbox("Demo case", CASES, format_func=lambda rid: f"{rid} · {CASES[rid]}")
    entered = right.text_input("Or enter a synthetic refund ID", placeholder="RF-1002")
    submitted = st.form_submit_button("Investigate", type="primary")
if submitted:
    refund_id = entered.strip() or chosen
    with st.spinner("Checking refund evidence and policy…"):
        st.session_state.investigation_result = investigate(refund_id)
result = st.session_state.get("investigation_result")
estimate = estimate_investigation(result.telemetry) if (
    result and result.telemetry and (result.provider_response or {}).get("model")
) else None

if result is None:
    st.info("Select a case and investigate to see the model's decision, supporting evidence, and a draft for review.")
elif result.classification == "not_found":
    st.warning("Refund ID not found in the synthetic records. Check the ID and try again.")
    render_request(result)
    render_response(result)
else:
    context = result.context
    refund = context["refund"]
    output = result.output
    status = STATUS[output.classification] if output else "Investigation unavailable"
    escalation = "Unavailable"
    if output:
        escalation = "Required" if output.escalation_required else "Not required"
    st.divider()
    st.subheader(f'{refund["id"]} · {status}')
    cols = st.columns(3)
    cols[0].metric("Refund amount", refund["amount"])
    cols[1].metric("Hours since submission", f'{context["elapsed_hours"]:g}')
    cols[2].metric("Model escalation decision", escalation)
    if result.error:
        st.error(result.error)
        st.caption("The source record and evidence are still available below.")
    if result.validation_issues:
        st.warning("Review these validation issues before using the model's investigation.")
        for issue in result.validation_issues:
            st.text(issue)
    if output:
        left, right = st.columns(2)
        with left:
            st.subheader("Investigation summary")
            st.text(output.explanation)
            if output.uncertainty_or_missing_information:
                st.markdown("**Uncertainty or missing information**")
                st.text(output.uncertainty_or_missing_information)
        with right:
            st.subheader("Recommended action")
            st.text(output.recommended_action)
    render_evidence(result)
    if output:
        st.subheader("Merchant response")
        if result.validation_issues:
            st.caption("Original draft for review. Resolve the validation issues before sharing.")
            st.text_area("Merchant response draft", output.merchant_response, disabled=True, label_visibility="collapsed")
        else:
            st.caption("Review the draft before sharing it.")
            render_merchant_clipboard(output.merchant_response)
    render_request(result)
    render_response(result)
    render_technical_details(result, estimate)

render_design_decisions()
render_financial_impact(estimate if result and result.output else None)
render_evaluation()
