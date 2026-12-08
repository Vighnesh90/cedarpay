"""Readable observability and observed request boundaries for the demo."""

import json

import streamlit as st

from kyb.core import OUTCOMES
from kyb.cedarlocate import canonical_url
from kyb.demo.execution import STAGE_TITLES, as_mapping, web_calls
from kyb.demo.state import duration
from kyb.demo.ui import pairs, money, table, label_for, title_case
from kyb.display_text import agent_display_text, decision_text, integrity_text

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
        if key == "decision" or (receipt.get("contract") == "cedarmatch-hybrid-v1" and receipt.get("fields")
                                 and all(row.get("route") in {"match", "mismatch"} for row in receipt["fields"])):
            return "Deterministic Python processing"
    skipped = any(event.get("stage") == key and event.get("state") == "skipped" for event in case.events)
    routes = as_mapping(as_mapping(case.run).get("route_invocations"))
    decision_stage = as_mapping(stages.get("decision"))
    # The recorded HIGH-risk replacement decision confirms the policy short-circuit.
    # A missing optional-stage receipt by itself is not evidence of a skipped request.
    visual = as_mapping(as_mapping(as_mapping(stages.get("cedar_guard")).get("output")).get("visual_tampering"))
    integrity_stop = (
        visual.get("risk_level") == "HIGH"
        and as_mapping(decision_stage.get("output")).get("disposition") == "resubmit"
        and as_mapping(decision_stage.get("tool_result")).get("visual_tampering_risk") == "HIGH"
    )
    if skipped or (key not in stages and (routes.get(key) is False or
                                          key in {"address_verification", "validation"} and integrity_stop)):
        return "Skipped by workflow"
    return "Telemetry unavailable"


TASKS = {
    "extraction": "Read, classify and translate the supplied business document.",
    "cedar_guard": "Assess the supplied pages for visible signs of document manipulation.",
    "address_verification": "Research the business identity independently to establish an address.",
    "validation": "Compare the submitted business details with supported evidence.",
    "decision": "Apply deterministic verification policy to the available findings.",
}


def decoded(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def field_rows(value, path=""):
    """Flatten captured fields into labelled facts, without transport JSON or disclosures."""
    value = decoded(value)
    if isinstance(value, dict):
        if value.get("type") in {"input_image", "image_url", "input_file"}:
            page = value.get("source_page")
            return [("Document attachment", f"Page {page}" if page else "Included; contents not captured as text")]
        if value.get("type") in {"input_text", "output_text"}:
            return field_rows(value.get("text"), path)
        rows = []
        for key, item in value.items():
            if key in {"instructions", "encrypted_content", "structured_output", "image_url"}:
                continue
            label = label_for(key)
            rows.extend(field_rows(item, f"{path} · {label}" if path else label))
        return rows
    if isinstance(value, list):
        if all(not isinstance(item, (dict, list)) for item in value):
            return [(path or "Input", ", ".join(str(item) for item in value) or "None")]
        return [row for index, item in enumerate(value, 1)
                for row in field_rows(item, f"{path} · {index}" if path else "")]
    return [(path or "Input", "Not supplied" if value is None else str(value))]


def stage_output(stages, key):
    return as_mapping(as_mapping(stages.get(key)).get("output"))


def deterministic_inputs(key, stages):
    if key == "validation":
        rows = stage_output(stages, key).get("fields") or []
        if rows:
            table(("Field", "Submitted", "Evidence value"), [
                (label_for(row.get("name", "field")), row.get("submitted"), row.get("observed")) for row in rows])
        else:
            st.write("Comparison inputs were not captured.")
    elif key == "decision":
        guard = as_mapping(stage_output(stages, "cedar_guard").get("visual_tampering"))
        pairs((("Document eligibility", stage_output(stages, "identification").get("verdict") or "Not captured"),
               ("Visual risk", guard.get("risk_level") or "Not captured"),
               ("Address research", stage_output(stages, "address_verification").get("status") or "No result captured"),
               ("Field comparison", as_mapping(as_mapping(stages.get("validation")).get("tool_result")).get("outcome") or "No result captured")))
    else:
        st.write("Unknown — model request inputs were not captured.")


def result_facts(key, out):
    if not out:
        st.write("No structured finding was captured.")
    elif key == "extraction":
        pairs((("Document type", title_case(out.get("document_kind"))),
               ("Source language", out.get("language")),
               ("Document heading", out.get("document_heading_translation") or out.get("document_heading"))))
        table(("Field", "Reading", "Extracted value / translation"), [
            (label_for(row.get("name", "field")), title_case(row.get("certainty")),
             " · ".join(str(value) for value in (row.get("value"), row.get("translation")) if value is not None) or "Not supplied")
            for row in out.get("fields", [])])
        for key in ("translation_uncertainty", "classification_uncertainty"):
            if out.get(key):
                pairs(((label_for(key), out[key]),))
    elif key == "cedar_guard":
        guard = as_mapping(out.get("visual_tampering"))
        pairs((("Visual manipulation risk", guard.get("risk_level")),
               ("Assessment", integrity_text(guard.get("rationale")))))
        for signal in guard.get("signals") or []:
            pairs(field_rows(signal, "Observation"))
    elif key == "validation":
        table(("Field", "Result"), [(label_for(row.get("name", "field")), row.get("state"))
                                     for row in out.get("fields", [])])
        for name in ("concern", "address_interpretation"):
            if out.get(name):
                pairs(((label_for(name), out[name]),))
    elif key == "address_verification":
        pairs((("Discovery result", title_case(out.get("status"))),
               ("Discovered address", out.get("address") or out.get("physical_address") or "No confirmed address found"),
               ("Assessment", agent_display_text(out.get("rationale") or out.get("explanation")))))
    else:
        pairs((("Decision", OUTCOMES.get(out.get("disposition"), title_case(out.get("disposition")))),
               ("Assessment", decision_text(out.get("rationale")))))


def source_facts(stage, exchanges):
    """Separate surfaced URLs, page opens and saved assessments. Never fetch while rendering."""
    sources = {}

    def entry(url):
        canonical = canonical_url(url) if isinstance(url, str) else None
        if not canonical:
            return None
        return sources.setdefault(canonical, {"url": url, "surfaced": False, "opened": False,
                                               "cited": False, "receipt_listed": False, "assessments": []})

    for call in web_calls(exchanges):
        action = as_mapping(call.get("action"))
        for source in action.get("sources") or []:
            row = entry(as_mapping(source).get("url"))
            if row is not None:
                row["surfaced"] = True
        if action.get("type") in {"open_page", "open"} and call.get("status") == "completed":
            row = entry(action.get("url"))
            if row is not None:
                row["opened"] = True
    for exchange in exchanges:
        for item in payload_items(as_mapping(exchange.get("response")).get("output")):
            if item.get("type") == "url_citation":
                row = entry(item.get("url"))
                if row is not None:
                    row["cited"] = True
    receipt = as_mapping(stage.get("tool_result"))
    for url in receipt.get("retrieved_urls") or []:
        row = entry(url)
        if row is not None:
            row["receipt_listed"] = True
    for assessment in receipt.get("evidence") or []:
        row = entry(assessment.get("url"))
        if row is not None and assessment not in row["assessments"]:
            row["assessments"].append(assessment)
    return list(sources.values())


def tool_activity(stage, exchanges, *, include_assessments=True):
    calls = web_calls(exchanges)
    sources = source_facts(stage if include_assessments else {}, exchanges)
    if not calls and not sources:
        st.write("Unknown — no web tool activity was captured.")
        return
    for index, call in enumerate(calls, 1):
        action = as_mapping(call.get("action"))
        pairs(((f"Tool action {index}", title_case(action.get("type"))),
               ("Tool status", call.get("status") or "Not captured")))
        queries = query_strings([call])
        if queries:
            for query in queries:
                pairs((("Captured query", query),))
        elif action.get("type") == "search":
            st.write("Query text unavailable.")
        if action.get("url"):
            pairs((("Target URL", action["url"]),))
    if not sources:
        st.write("Source URLs were not captured.")
    unassessed = [source for source in sources if not source["assessments"]]
    if unassessed:
        table(("Surfaced / cited source", "Consultation", "Address support"), [
            (source["url"], "Page opened by web tool" if source["opened"] else "Unknown — no page-open event",
             "Unknown — not assessed") for source in unassessed])
    for source in (source for source in sources if source["assessments"]):
        visibility = [label for flag, label in (("surfaced", "Surfaced in search"), ("cited", "Cited in model response"),
                                               ("receipt_listed", "Listed in saved source receipt")) if source[flag]]
        pairs((("Source", source["url"]), ("Search visibility", " · ".join(visibility) or "Saved assessment only"),
               ("Consultation", "Page opened by web tool" if source["opened"] else
                "Page text retrieved by CedarPay source verifier" if any(row.get("source_check") == "text_available" for row in source["assessments"]) else
                "Unknown — no page-open event captured")))
        for assessment in source["assessments"]:
            pairs((("Source credibility · saved assessment", {"HIGH_QUALITY": "High quality", "LOW_QUALITY": "Low quality"}.get(assessment.get("quality"), "Unclear")),
                   ("Address support · saved assessment", {"supports": "Supported", "unsupported": "Not supported", "inconclusive": "Inconclusive"}.get(assessment.get("support"), "Unknown")),
                   ("Claimed address", assessment.get("claimed_address") or "None")))
            for label, name in (("Source check", "source_check"), ("Assessment reason", "support_reason"),
                                ("Verified excerpt", "verified_excerpt"), ("Cited evidence", "evidence")):
                if assessment.get(name):
                    pairs(((label, title_case(assessment[name]) if name == "source_check" else assessment[name]),))
    st.caption("A surfaced or cited URL does not prove a page was opened. Saved source assessments are shown separately from tool activity.")


def observed_next_step(case, key, stages):
    run = as_mapping(case.run)
    if key == "decision":
        from kyb.demo.evidence import decision_summary
        out = stage_output(stages, key)
        decision_summary(out.get("disposition"), out.get("rationale"), as_mapping(run.get("replay_policy")))
        return
    if key == "address_verification":
        match = next((row for row in stage_output(stages, "validation").get("fields", []) if row.get("name") == "address"), {})
        pairs((("Merchant-submitted address · comparison only", case.intake.profile.get("address")),
               ("Address used by Match", match.get("observed") or "No supported address captured"),
               ("Address comparison", match.get("state") if match.get("observed") else "Unable to verify")))
    skipped = [STAGE_TITLES[name] for name in ("address_verification", "validation")
               if STAGES.index(name) > STAGES.index(key) and processing_kind(case, name, stages) == "Skipped by workflow"]
    if skipped:
        pairs((("Later stages skipped", ", ".join(skipped)),))
    decision = stage_output(stages, "decision").get("disposition")
    replay = as_mapping(run.get("replay_policy"))
    if decision:
        pairs((("Workflow outcome" if not replay else "Current-policy workflow outcome",
                OUTCOMES.get(replay.get("outcome", decision), title_case(decision))),))
    else:
        st.write("The workflow has not recorded a final decision.")


def request_response_tracing(case, stages):
    from kyb.demo.evidence import skip_reason, stage_status
    st.subheader("Request & Response Tracing")
    st.caption("Agent duration covers the stage. API duration covers each provider request. Parallel stages overlap.")
    with st.container(key="request-response-tracing"):
        for key in STAGES:
            stage = as_mapping(stages.get(key))
            exchanges = stage.get("exchanges") or []
            with st.expander(STAGE_TITLES[key]):
                kind = processing_kind(case, key, stages)
                status = stage_status(case, key, stages)[0] if stage or case.job or kind == "Skipped by workflow" else "Telemetry unavailable"
                pairs((("Execution status", status),
                       ("Agent duration", duration(stage["latency_ms"] / 1000) if stage.get("latency_ms") is not None else "Not captured"),
                       ("Estimated stage cost", money(stage.get("estimated_cost")))))
                if stage.get("error"):
                    st.warning(agent_display_text(stage["error"]))
                if not exchanges:
                    st.markdown("**Task and inputs**")
                    st.write(TASKS[key])
                    st.write(kind)
                    if kind == "Deterministic Python processing":
                        deterministic_inputs(key, stages)
                    elif kind != "Skipped by workflow":
                        st.write("Unknown — request inputs were not captured.")
                    st.markdown("**Result and next step**")
                    if kind == "Skipped by workflow" or (not stage and case.job):
                        st.write(skip_reason(case, key, stages))
                    elif stage.get("output"):
                        if key != "decision":
                            result_facts(key, stage["output"])
                        observed_next_step(case, key, stages)
                    else:
                        st.write(stage.get("error") or "No result was captured.")
                    continue
                for index, exchange in enumerate(exchanges, 1):
                    request, response = as_mapping(exchange.get("request")), as_mapping(exchange.get("response"))
                    tokens = as_mapping(response.get("tokens"))
                    st.markdown(f"**Request {index} of {len(exchanges)}**")
                    pairs((("Model", response.get("model") or request.get("model") or "Not captured"),
                           ("API duration", duration(response["latency_ms"] / 1000) if response.get("latency_ms") is not None else "Not captured"),
                           ("Response status", response.get("status") or "Not captured"),
                           ("Estimated API cost", money(response.get("estimated_cost_usd"))),
                           ("Response ID", response.get("id") or "Not captured"),
                           ("Request ID", response.get("request_id") or "Not captured"),
                           ("Input tokens", tokens.get("input", "Not captured")),
                           ("Output tokens", tokens.get("output", "Not captured"))))
                    st.markdown("**Task and inputs**")
                    st.write(TASKS[key])
                    if request.get("input") is not None:
                        pairs(field_rows(request["input"]))
                    else:
                        st.write("Unknown — request inputs were not captured.")
                    if key == "address_verification" or web_calls([exchange]):
                        st.markdown("**Tool activity**")
                        tool_activity(stage, [exchange], include_assessments=index == len(exchanges))
                    st.markdown("**Result and next step**")
                    for name, value in (("Provider error", exchange.get("provider_error")),
                                        ("Incomplete response", response.get("incomplete_reason")),
                                        ("Error code", response.get("error_code")), ("Retry reason", exchange.get("retry_reason"))):
                        if value:
                            pairs(field_rows(value, name))
                    if index == len(exchanges) and stage.get("output"):
                        if key != "decision":
                            result_facts(key, stage["output"])
                        observed_next_step(case, key, stages)
                    else:
                        st.write("No validated stage result for this request." if index == len(exchanges)
                                 else "A subsequent request is captured below; this attempt did not finish the stage.")
                        if index == len(exchanges):
                            observed_next_step(case, key, stages)


def boundary_rows(case, stages):
    rows = []
    for key in STAGES:
        kind = processing_kind(case, key, stages)
        exchanges = as_mapping(stages.get(key)).get("exchanges") or []
        name = STAGE_TITLES[key] + (" · deterministic" if key == "decision" else "")
        if kind == "Deterministic Python processing":
            sent, excluded = "Local deterministic processing; no model request", "Stage inputs stay in CedarPay for this processing step"
        elif kind == "Skipped by workflow":
            sent, excluded = "Skipped; no stage request", "No data sent by this skipped stage"
        elif not exchanges or any(as_mapping(item.get("request")).get("input") is None for item in exchanges):
            sent, excluded = "Unknown — input telemetry incomplete", "Unknown"
        else:
            inputs = [decoded(as_mapping(item.get("request")).get("input")) for item in exchanges]
            images = any(item.get("type") in {"input_image", "image_url", "input_file"} for item in payload_items(inputs))
            if images:
                sent = "Document pages and captured task inputs"
                excluded = "Unknown — document images may contain additional fields"
            else:
                fields = list(dict.fromkeys(label for value in inputs for label, _ in field_rows(value)))
                sent = "Captured request: " + ", ".join(fields) if fields else "Captured request; field details unavailable"
                excluded = "Unknown — captured text alone does not certify exclusions"
        rows.append([name, sent, excluded])
    return rows


def customer_data_boundaries(case, stages):
    st.subheader("Customer Data Boundaries")
    st.caption("Observed model requests for this run. Local processing and skipped stages are identified separately.")
    table(("Stage", "Sent to the model", "Confirmed exclusions"), boundary_rows(case, stages),
          modifier="boundaries", stacked=True)
    calls = [call for stage in stages.values() for call in web_calls(as_mapping(stage).get("exchanges") or [])]
    st.markdown("**External web search**")
    if calls:
        queries = query_strings(calls)
        st.write(f"{len(calls)} captured web tool action(s). " +
                 ("Captured queries and source evidence are shown in Locate’s trace." if queries else "Query text is unavailable."))
    elif processing_kind(case, "address_verification", stages) == "Skipped by workflow":
        st.write("Locate was skipped; no discovery search was run by that stage.")
    else:
        st.write("Unknown — no web search action was captured.")
    st.caption("Missing telemetry does not establish that data was withheld. Model inputs and search actions are separate boundaries. These receipts do not establish downstream retention or training.")
