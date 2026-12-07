"""Readable observability and observed request boundaries for the demo."""

import json

import streamlit as st

from kyb.core import DECISION_ENGINE, normalized
from kyb.demo.execution import STAGE_TITLES, as_mapping, web_calls
from kyb.demo.state import duration
from kyb.demo.ui import pairs, money, table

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
                st.warning(stage["error"])
            if not exchanges:
                st.write("Deterministic Python processing" if key in {"validation", "decision"} else "No model request captured.")
                if stage.get("output"):
                    st.json(stage["output"], expanded=True)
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
                    st.text(payload_text(request.get("input", "Input was not captured.")))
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
                                st.json(json.loads(text), expanded=True)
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
                        st.json(calls, expanded=False)
                        citations = [item for item in payload_items(response.get("output")) if item.get("type") == "url_citation"]
                        st.json(citations, expanded=False)
                errors = {name: response[name] for name in ("incomplete_reason", "error_code") if response.get(name)}
                if exchange.get("provider_error") or errors:
                    st.json({"provider_error": exchange.get("provider_error"), **errors}, expanded=True)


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
            rows.append({"Stage": STAGE_TITLES[key], "Observed sharing": "No model request captured",
                         "Document images": "No captured upload", "Submitted street address": "No captured input"})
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
        st.write("No external web search call was captured.")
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
    st.caption("These observations describe captured inputs and tool actions. They provide no evidence about downstream retention or training.")
