"""Readable observability and observed request boundaries for the demo."""

import json

import streamlit as st

from kyb.core import DECISION_ENGINE, normalized
from kyb.demo.execution import STAGE_TITLES, as_mapping, web_calls
from kyb.demo.state import duration
from kyb.demo.ui import pairs, money, table
from kyb.display_text import agent_display_text

STAGES = ("extraction", "cedar_guard", "address_verification", "validation", "decision")


def payload_text(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def payload_items(value):
    if isinstance(value, dict):
        yield value
        for nested in value.values():
            yield from payload_items(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from payload_items(nested)


def query_strings(calls):
    return [query for call in calls for query in
            (as_mapping(call.get("action")).get("queries")
             or [as_mapping(call.get("action")).get("query")])
            if isinstance(query, str)]


def readable_payload(value, label="Fields"):
    """Render nested captured data without exposing transport JSON by default."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            st.text(value)
            return
    if isinstance(value, dict):
        scalars = [(key.replace("_", " ").capitalize(), "Not supplied" if val is None else str(val))
                   for key, val in value.items() if not isinstance(val, (dict, list))]
        if scalars:
            table(("Field", "Value"), scalars)
        for key, val in value.items():
            if isinstance(val, (dict, list)):
                with st.expander(key.replace("_", " ").capitalize()):
                    readable_payload(val, key)
    elif isinstance(value, list):
        if not value:
            st.caption("No entries supplied.")
        for index, item in enumerate(value, 1):
            st.markdown(f"**{label.replace('_', ' ').capitalize()} · {index}**")
            readable_payload(item, label)
    else:
        st.text("Not supplied" if value is None else str(value))


def processing_kind(case, key, stages):
    stage = as_mapping(stages.get(key))
    if stage.get("exchanges"):
        return "Model request captured"
    if stage.get("output") and key in {"validation", "decision"}:
        receipt = as_mapping(stage.get("tool_result"))
        if key == "decision" or (receipt.get("contract") and receipt.get("fields")
                                 and all(row.get("route") != "ambiguous" for row in receipt["fields"])):
            return "Deterministic Python processing"
    skipped = any(event.get("stage") == key and event.get("state") == "skipped" for event in case.events)
    # These optional stages are omitted by the completed orchestrator when prerequisites fail.
    if skipped or (key not in stages and key in {"address_verification", "validation"}
                   and as_mapping(stages.get("decision")).get("output")):
        return "Skipped by workflow"
    return "Telemetry unavailable"


def request_response_tracing(case, stages):
    st.subheader("Request & Response Tracing")
    st.caption("Agent duration covers the stage. API duration covers each provider request. Parallel stages overlap.")
    for key in STAGES:
        stage = as_mapping(stages.get(key))
        exchanges = stage.get("exchanges") or []
        with st.expander(STAGE_TITLES[key]):
            if not stage:
                from kyb.demo.evidence import skip_reason
                st.write(skip_reason(case, key, stages))
                continue
            status = "Failed" if stage.get("error") else "Completed" if stage.get("output") else "Result unavailable"
            pairs((("Execution status", status),
                   ("Agent duration", duration(stage["latency_ms"] / 1000) if stage.get("latency_ms") is not None else "Not captured"),
                   ("Estimated stage cost", money(stage.get("estimated_cost")))))
            if stage.get("error"):
                st.warning(agent_display_text(stage["error"]))
            if not exchanges:
                st.write(processing_kind(case, key, stages))
                if stage.get("output"):
                    readable_payload(stage["output"])
                continue
            for index, exchange in enumerate(exchanges, 1):
                request, response = as_mapping(exchange.get("request")), as_mapping(exchange.get("response"))
                tokens = as_mapping(response.get("tokens"))
                st.markdown(f"**Request {index}**")
                pairs((("Model", response.get("model") or request.get("model") or "Not captured"),
                       ("API duration", duration(response["latency_ms"] / 1000) if response.get("latency_ms") is not None else "Not captured"),
                       ("Response status", response.get("status") or "Not captured"),
                       ("Estimated API cost", money(response.get("estimated_cost_usd"))),
                       ("Response ID", response.get("id") or "Not captured"),
                       ("Request ID", response.get("request_id") or "Not captured"),
                       ("Input tokens", tokens.get("input", "Not captured")),
                       ("Output tokens", tokens.get("output", "Not captured"))))
                with st.expander(f"Model instructions · request {index}"):
                    st.text(request.get("instructions") or "Instructions were not captured.")
                with st.expander(f"Input data · request {index}"):
                    readable_payload(request.get("input", "Input was not captured."), "Input")
                pairs((("Tools enabled", ", ".join(tool.get("type", "Unknown") for tool in request.get("tools", [])) or "None captured"),
                       ("Tool choice", payload_text(request.get("tool_choice", "Not captured"))),
                       ("Maximum tool calls", request.get("max_tool_calls", "Not captured")),
                       ("Maximum output tokens", request.get("max_output_tokens", "Not captured")),
                       ("Reasoning", as_mapping(request.get("reasoning")).get("effort", "Not captured"))))
                st.markdown("**Response**")
                texts = [item["text"] for item in payload_items(response.get("output")) if item.get("type") == "output_text" and "text" in item]
                with st.expander(f"Structured output · request {index}"):
                    if texts:
                        for text in texts:
                            try:
                                readable_payload(json.loads(text), "Response")
                            except ValueError:
                                st.text(text)
                    else:
                        st.write("Provider response text was not captured.")
                calls = web_calls([exchange])
                if calls:
                    st.markdown("**Actual web search queries**")
                    for query in query_strings(calls):
                        st.text(query)
                    with st.expander(f"Tool actions and citations · request {index}"):
                        readable_payload(calls, "Tool action")
                        citations = [item for item in payload_items(response.get("output")) if item.get("type") == "url_citation"]
                        readable_payload(citations, "Citation")
                errors = {name: response[name] for name in ("incomplete_reason", "error_code") if response.get(name)}
                if exchange.get("provider_error") or errors:
                    readable_payload({"provider_error": exchange.get("provider_error"), **errors})


def customer_data_boundaries(case, stages):
    st.subheader("Customer Data Boundaries")
    st.caption("Observed requests for this execution. Architecture policy requires address discovery to use document-derived identity.")
    st.markdown("**CedarPay application → OpenAI models → Web search when required**")
    st.write("CedarPay holds the submission and source document, checks eligibility, compares supported fields, "
             f"and applies the {DECISION_ENGINE}.")
    rows = []
    for key in STAGES:
        exchanges = as_mapping(stages.get(key)).get("exchanges") or []
        if not exchanges:
            rows.append({"Stage": STAGE_TITLES[key], "Observed sharing": processing_kind(case, key, stages),
                         "Document images": "Not applicable" if processing_kind(case, key, stages) != "Telemetry unavailable" else "Unknown",
                         "Submitted street address": "Processed locally" if processing_kind(case, key, stages) == "Deterministic Python processing" else "Not applicable" if processing_kind(case, key, stages) == "Skipped by workflow" else "Unknown"})
            continue
        if not all("input" in as_mapping(exchange.get("request")) for exchange in exchanges):
            rows.append({"Stage": STAGE_TITLES[key], "Observed sharing": "Model request captured; input telemetry incomplete",
                         "Document images": "Unknown", "Submitted street address": "Unknown"})
            continue
        inputs = [exchange.get("request", {}).get("input") for exchange in exchanges]
        serialized = payload_text(inputs)
        images = any(item.get("type") in {"input_image", "image_url"} for item in payload_items(inputs))
        address = normalized("address", case.intake.profile["address"])
        present = bool(address and address in normalized("address", serialized))
        if key == "address_verification":
            identity = []
            for value in inputs:
                try:
                    data = json.loads(value) if isinstance(value, str) else value
                except ValueError:
                    data = None
                if isinstance(data, dict):
                    identity.extend(data.keys())
            summary = "Business identity fields · " + ", ".join(dict.fromkeys(identity)) if identity else "See captured input"
        else:
            summary = "Document page images and agent instructions" if images else "Captured field comparison data"
        rows.append({"Stage": STAGE_TITLES[key], "Observed sharing": summary,
                     "Document images": "Included" if images else "No image descriptor captured",
                     "Submitted street address": "Present in captured input" if present else
                     "Not found in captured text" if not images else "Images may contain address text"})
    headers = ("Stage", "Observed sharing", "Document images", "Submitted street address")
    table(headers, [[row[key] for key in headers] for row in rows])
    calls = [call for stage in stages.values() for call in web_calls(as_mapping(stage).get("exchanges") or [])]
    queries = query_strings(calls)
    st.markdown("**External web search**")
    if not calls:
        st.write("Web search skipped by workflow." if processing_kind(case, "address_verification", stages) == "Skipped by workflow"
                 else "No web search call captured; absence of telemetry does not establish that no search occurred.")
    elif not queries:
        st.write("A web tool call was captured. Search query text is unavailable.")
    else:
        for query in queries:
            st.text(query)
        text = " ".join(queries)
        name = case.intake.profile["legal_name"]
        supplied = case.intake.profile["address"]
        pairs((("Submitted business name", "Present" if normalized("legal_name", name) in normalized("legal_name", text) else "Exact name not found"),
               ("Merchant-submitted street address", "Present" if normalized("address", supplied) in normalized("address", text) else "Not present in captured queries"),
               ("Document image attachment", "No image attachment captured in web search actions")))
    st.caption("Missing telemetry does not establish that data was withheld. These observations describe captured inputs and tool actions. They provide no evidence about downstream retention or training.")
