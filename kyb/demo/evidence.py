"""Evidence-linked agent findings, recorded hosted search and execution traces."""

import json
from urllib.parse import urlsplit

import streamlit as st

from kyb.cedarlocate import Discovery, assess, assess_workflow, canonical_url, load_registry
from kyb.core import DECISION_ENGINE, OUTCOMES, compare, contains_phrase
from kyb.demo.execution import (STAGE_TITLES, as_mapping, benchmark_search,
                                public_reference_run, stages_for, web_calls)
from kyb.demo.review import document_config
from kyb.demo.state import RECORDED, duration, local_time
from kyb.demo.ui import (chip, e, finding, heading, label_for, money, pairs, quote, section, set_page,
                         table, title_case)
from kyb.display_text import agent_display_text, decision_text, integrity_text

SUBTITLES = {
    "extraction": "Document classification, transcription and translation",
    "cedar_guard": "Supplementary assessment of the visible document",
    "identification": "Document eligibility and source corroboration",
    "address_verification": "Independent research for a missing business address",
    "validation": "Deterministic checks with a semantic route for grounded ambiguity",
    "decision": "Deterministic Python policy",
}
CHECK_STAGES = ("extraction", "cedar_guard", "address_verification", "validation", "decision")


def maps(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, (list, tuple)) else []


def output(stages, key):
    return as_mapping(as_mapping(stages.get(key)).get("output"))


def skip_reason(case, key, stages):
    skipped = next((event.get("data") for event in reversed(case.events)
                    if event["stage"] == key and event["state"] == "skipped"), None)
    if skipped:
        return skipped
    if case.job:
        return "Waiting for required checks."
    if not case.run:
        return "No applicable recording is available for this submission."
    guard = as_mapping(output(stages, "cedar_guard").get("visual_tampering"))
    if key == "address_verification":
        if guard.get("risk_level") != "LOW":
            return "The visual assessment did not clear the requirement for independent research."
        if output(stages, "identification").get("verdict") != "acceptable":
            return "Document eligibility was unresolved, so policy did not authorize a search."
        address = next((entry for entry in maps(output(stages, "extraction").get("fields"))
                        if entry.get("name") == "address"), {})
        if address.get("value") and address.get("certainty") == "readable":
            return "The document already provided address evidence."
        return "The policy conditions for independent address corroboration were not met."
    if key == "validation":
        return "Field reconciliation was skipped because document or visual evidence required review first."
    return "This stage did not return a finding."


def stage_status(case, key, stages):
    if key in stages:
        item = as_mapping(stages[key])
        if item.get("output") and item.get("error"):
            return ("Partial result", "amber")
        if not item.get("output"):
            return ("Failed" if item.get("error") else "Unavailable", "red")
        return ("Completed", "green")
    events = [event for event in case.events if event["stage"] == key]
    if case.job:
        if events and events[-1]["state"] == "skipped":
            return ("Skipped", "dark")
        if events and events[-1]["state"] in {"started", "returned"}:
            return ("Running", "blue")
        if events and events[-1]["state"] == "completed":
            return ("Completed", "green")
        return ("Waiting", "dark")
    return ("Skipped", "dark")


def timeline(case):
    if not (case.run or case.job):
        return
    stages = stages_for(case)
    parallel = as_mapping(as_mapping(as_mapping(case.run).get("parallel_execution")).get("stages"))
    rows = []
    for key in CHECK_STAGES:
        row = as_mapping(stages.get(key))
        window = as_mapping(parallel.get(key))
        events = [event for event in case.events if event["stage"] == key]
        offset = "—"
        if window.get("started_ms") is not None and window.get("finished_ms") is not None:
            offset = f'{window["started_ms"] / 1000:.2f} → {window["finished_ms"] / 1000:.2f} s'
        elif events:
            returned = any(event["state"] == "returned" for event in events)
            offset = " → ".join(f'{event["at_ms"] / 1000:.2f} s' for event in events
                                if event["state"] != "completed" or not returned) or "—"
        stage_latency = row.get("latency_ms")
        rows.append((STAGE_TITLES[key], chip(*stage_status(case, key, stages)),
                     duration(stage_latency / 1000) if isinstance(stage_latency, (int, float)) else "—", offset))
    table(("Stage", "State", "Duration", "Time from start"), rows, markup=(1,))


def citation(case, reference, key, *, excerpt=True):
    ref = as_mapping(reference)
    page = ref.get("page")
    if not isinstance(page, int) or not 1 <= page <= case.intake.document.pages:
        return
    original = ref.get("snippet")
    if excerpt and isinstance(original, str):
        corroborated = contains_phrase(case.intake.document.source_text(page), original)
        label = "Original excerpt" if corroborated else "Model-cited excerpt · text unconfirmed"
        st.caption(f"{label} · page {page}")
        st.html(quote(original))
    st.button(f"View source page {page}", key=f"cite-{case.id}-{key}", type="tertiary",
              on_click=set_page, args=(case.id, page))


def lens(case, out, stages):
    identification = output(stages, "identification")
    fields = maps(out.get("fields"))
    issuer = next((row.get("value") for row in fields if row.get("name") == "issuing_authority"), None)
    language = {"en": "English", "es": "Spanish", "fr": "French"}.get(out.get("language"), out.get("language"))
    pairs((("Classification", title_case(out.get("document_kind"))), ("Source language", language),
           ("Issuing authority", issuer), ("Policy eligibility", title_case(identification.get("verdict")))))
    if uncertainty := out.get("translation_uncertainty"):
        finding("Translation uncertainty", uncertainty, badge=chip("Requires review", "amber"))
    if uncertainty := out.get("classification_uncertainty"):
        finding("Classification uncertainty", uncertainty, badge=chip("Uncertain", "amber"))

    def source_cell(value, translation):
        detail = f'<small class="cedar-inline-translation">English · {e(translation)}</small>' if translation else ""
        return e(value) + detail

    heading_ref = as_mapping(out.get("heading_evidence"))
    heading_translation = out.get("document_heading_translation")
    rows = [("Document heading", source_cell(out.get("document_heading"), heading_translation), heading_translation,
             "—", heading_ref.get("page"))]
    rows.extend((label_for(row["name"]), source_cell(row.get("value"), row.get("translation")), row.get("translation"),
                 title_case(row.get("certainty")), as_mapping(row.get("evidence")).get("page"))
                for row in fields if isinstance(row.get("name"), str))
    table(("Extracted field", "Source value", "English translation", "Reading", "Page"), rows,
          markup=(1,), modifier="extracted")
    with st.expander("Original excerpts and field translations"):
        citation(case, heading_ref, "heading")
        for index, row in enumerate(fields):
            name = row.get("name")
            if not isinstance(name, str):
                continue
            st.markdown(f"**{e(label_for(name))}**")
            if row.get("translation"):
                st.text(f'English · {row["translation"]}')
            elif language != "English":
                st.caption("No English translation is available for this field.")
            citation(case, row.get("evidence"), f"field-{index}")
            for alt_index, reading in enumerate(maps(row.get("alternatives"))):
                st.text(f'Alternative reading · {reading.get("value", "—")}')
                citation(case, reading.get("evidence"), f"alt-{index}-{alt_index}")
    with st.expander("Classification evidence"):
        for index, ref in enumerate(maps(out.get("classification_evidence"))):
            citation(case, ref, f"classification-{index}")
        if not maps(out.get("classification_evidence")):
            st.caption("No additional classification excerpts were captured.")


def guard(case, out, stages):
    assessment = as_mapping(out.get("visual_tampering"))
    risk = assessment.get("risk_level")
    label, color = {"HIGH": ("HIGH manipulation risk", "amber"), "LOW": ("LOW manipulation risk", "green"),
                    "UNABLE_TO_ASSESS": ("Unable to assess", "amber")}.get(risk, ("Unknown assessment", "dark"))
    finding("Visual assessment", integrity_text(assessment.get("rationale")), badge=chip(label, color))
    if risk == "HIGH":
        st.write("Material signs of manipulation require replacement evidence.")
    st.markdown("**Supporting observations**")
    for index, signal in enumerate(maps(assessment.get("signals"))):
        page = signal.get("page_number")
        location = f"Page {page}" if page else "Page not supplied"
        if field := signal.get("affected_field"):
            location += f" · {title_case(field)}"
        evidence = integrity_text(signal.get("supporting_evidence"))
        finding(location, integrity_text(signal.get("signal")), body=quote(evidence) if evidence else "")
        citation(case, {"page": page}, f"visual-{index}", excerpt=False)
    extracted = next((field for field in maps(output(stages, "extraction").get("fields"))
                      if field.get("name") == "registration_number"), {})
    source = extracted.get("value")
    submitted = case.intake.profile["registration_number"]
    if source and compare("registration_number", source, submitted) == "Material mismatch":
        finding("Registration number mismatch", badge=chip("Evidence comparison", "amber"))
        pairs((("Merchant declared", submitted), ("Lens transcription", source)))
        citation(case, extracted.get("evidence"), "guard-registration", excerpt=False)
    pages = ", ".join(str(page) for page in case.intake.document.selected)
    pairs((("Supplied pages", pages), ("Visual evidence", "Page-level references")))
    st.caption("Visual observations supplement the policy checks. Document authenticity still requires independent evidence.")


def match(case, out, stage):
    receipt = as_mapping(stage.get("tool_result"))
    metadata = {item.get("field"): item for item in maps(receipt.get("fields"))}
    fields = maps(out.get("fields"))
    semantic = next((row for row in metadata.values()
                     if row.get("route") == "ambiguous" and row.get("verdict") == "match"), None)
    if semantic:
        name = semantic["field"]
        field = next((row for row in fields if row.get("name") == name), {})
        finding("Semantic comparison recovered a match", semantic.get("reason"),
                badge=chip("Conditional API call", "blue"))
        pairs((("Python comparison", compare(name, field.get("observed"), field.get("submitted"))),
               ("Hybrid comparison", "Semantic AI match")))
    elif not maps(stage.get("exchanges")):
        finding("Local comparison", "The submitted fields were checked against the document using local rules.",
                badge=chip("Zero API requests"))
    rows = []
    for row in fields:
        name = row.get("name")
        if not isinstance(name, str):
            continue
        detail = as_mapping(metadata.get(name))
        method = "Semantic AI" if detail.get("route") == "ambiguous" and maps(stage.get("exchanges")) else "Python"
        state = row.get("state") or "Unable to verify"
        if method == "Semantic AI" and detail.get("verdict") == "match":
            state = "Semantic AI match"
        color = "green" if state in {"Exact match", "Normalized match", "Semantic AI match"} else "amber"
        rows.append((label_for(name), row.get("submitted"), row.get("observed"), chip(state, color), method))
    table(("Field", "Merchant declared", "Source value", "Result", "Method"), rows, markup=(3,))
    with st.expander("Comparison explanations and evidence"):
        for index, row in enumerate(fields):
            name = row.get("name")
            if not isinstance(name, str):
                continue
            detail = metadata.get(name, {})
            finding(label_for(name), detail.get("reason") or row.get("state"))
            if row.get("evidence"):
                citation(case, row["evidence"], f"compare-{index}")
            elif name == "address" and as_mapping(stage.get("tool_result")).get("address_discovery") == "match":
                st.caption("See the supporting source under Locate.")
    st.caption("Match keeps registration identifiers and expiry dates under deterministic rules. "
               "The source wording remains part of the record.")


def resolve(case, out, stages):
    identification = output(stages, "identification")
    visual = as_mapping(output(stages, "cedar_guard").get("visual_tampering"))
    validation = output(stages, "validation")
    config = document_config(case)
    replay = as_mapping((case.run or {}).get("replay_policy"))
    disposition = out.get("disposition")
    decision_summary(disposition, out.get("rationale"), replay)
    pairs((("Requirement", config["id"]), ("Jurisdiction", case.intake.profile["country"]),
           ("Document eligibility", title_case(identification.get("verdict")) if identification else "Skipped"),
           ("Evidence corroboration", identification.get("uncertainty") or
            ("Source confirmed" if identification.get("verdict") == "acceptable" else "Not reached" if not identification else "Review required")),
           ("Visual risk", title_case(visual.get("risk_level"))),
           ("Field comparison", "Returned" if validation else "Skipped"),
           ("Expiry comparison", next((field.get("state") for field in maps(validation.get("fields"))
                                      if field.get("name") == "expiry_date"), "Not reached"))))
    citation(case, identification.get("evidence"), "policy-eligibility")
    with st.expander("Applicable policy"):
        st.write(config["rule"])
    st.caption(f"The {DECISION_ENGINE} applies Python rules to the available evidence.")


def decision_summary(original, reason, replay):
    outcome = OUTCOMES.get(original, title_case(original))
    label = "Recorded decision" if replay else "Verification decision"
    finding(label, decision_text(reason), badge=chip(outcome, "green" if original == "verified" else "amber"))
    if replay and replay["outcome"] != original:
        updated = OUTCOMES[replay["outcome"]]
        st.info(f'**Current-policy replay · {updated}.** {decision_text(replay["reason"])} '
                "This rechecks the saved findings and makes no new model requests.")
    return outcome


def link_title(url):
    return urlsplit(url).hostname or "Source"


def links(urls):
    for url in dict.fromkeys(value for value in urls if isinstance(value, str) and canonical_url(value)):
        st.link_button(link_title(url), url, help=url)


def receipt_source_checks(receipt, *, current=False):
    try:
        discovery = Discovery.model_validate(receipt["discovery"])
        args = (discovery, receipt, receipt["retrieved_urls"], load_registry())
        if current:
            return assess_workflow(*args)
        route, rows = assess(*args, explain=True)
        return route, rows, []
    except (OSError, KeyError, TypeError, ValueError):
        return None, [], []


def source_review(rows, *, diagnoses=()):
    historical = {(item.get("url"), item.get("evidence")): item for item in diagnoses}
    groups = {}
    for row in maps(rows):
        groups.setdefault(canonical_url(row.get("url", "")) or row.get("url"), []).append(row)
    for grouped in groups.values():
        row = grouped[0]
        distinct = list({json.dumps({key: value for key, value in item.items() if key != "url"},
                                    sort_keys=True): item for item in grouped}.values())
        if len(distinct) > 1:
            with st.expander(f"{link_title(row.get('url', ''))} · {len(distinct)} source findings", expanded=True):
                for item in distinct:
                    source_review([item], diagnoses=diagnoses)
            continue
        url = row.get("url")
        safe_url = url if isinstance(url, str) and canonical_url(url) else None
        display = link_title(url) if safe_url else "Source link unavailable"
        support = row.get("support")
        tag = {"supports": ("Address verified", "green"), "unsupported": ("Address support not established", "amber"),
               "inconclusive": ("Address not verified", "amber")}.get(support, ("Evidence ungraded", "dark"))
        diagnosis = {**historical.get((url, row.get("evidence")), {}), **row}
        claimed = row.get("claimed_address")
        consulted = "Consulted in search receipt" if row.get("consulted") is True else "Not shown as consulted" if row.get("consulted") is False else "Consultation telemetry unavailable"
        relevance = "Business identity corroborated" if diagnosis.get("identity_bound") is True else "Business identity not corroborated" if diagnosis.get("identity_bound") is False else "Identity relevance not recorded"
        quality = {"HIGH_QUALITY": "Reliable source", "LOW_QUALITY": "Low-quality source",
                   "UNKNOWN": "Source credibility unclear"}.get(row.get("quality"), "Source quality unavailable")
        reason = diagnosis.get("support_reason")
        if not row.get("consulted"):
            quality, reason = "Source quality not assessed", "The search did not confirm it consulted this page."
        elif support == "inconclusive" and not reason:
            reason = "The saved assessment could not verify the business and address from this page."
        anchor = (f'<p><a href="{e(safe_url)}" target="_blank" rel="noopener noreferrer">{e(display)} ↗</a></p>'
                  if safe_url else "")
        note = f"<p>{e(consulted)} · {e(relevance)}</p>"
        note += f"<p>{e(reason)}</p>" if reason else ""
        finding(claimed or "No address supplied by this citation", quality, badge=chip(*tag),
                body=anchor + note + quote(row.get("verified_excerpt") or row.get("evidence")))


def search_calls(exchanges):
    calls = web_calls(exchanges)
    if not calls:
        st.caption("No hosted web-search calls were captured.")
        return
    with st.expander(f"Web search activity · {len(calls)}"):
        for index, call in enumerate(calls, start=1):
            action = as_mapping(call.get("action"))
            queries = action.get("queries") or [action.get("query") or action.get("url")]
            query_text = "\n".join(query for query in queries if isinstance(query, str))
            finding(f'{index}. {title_case(action.get("type"))}', query_text, badge=chip(title_case(call.get("status"))))


def locate(out, stage, stages, *, submitted=None):
    receipt = as_mapping(stage.get("tool_result"))
    exchanges = maps(stage.get("exchanges"))
    pairs((("Business searched", receipt.get("legal_name")), ("Registration", receipt.get("registration_number")),
           ("Jurisdiction", receipt.get("country"))))
    if web_calls(exchanges):
        search_calls(exchanges)
    if receipt.get("retrieved_urls"):
        with st.expander("Sources consulted"):
            links(receipt["retrieved_urls"])
    discovery = as_mapping(receipt.get("discovery"))
    if discovery:
        address = discovery.get("physical_address")
        finding("Address discovered" if address else "No confirmed address discovered",
                address or ("Independent searches did not establish a street address for this business. "
                            "The submitted address could not be verified." if discovery.get("status") == "NOT_FOUND"
                            else discovery.get("explanation")))
    rows = maps(receipt.get("evidence"))
    if rows:
        st.markdown("**Source assessment**")
        diagnoses = receipt_source_checks(receipt)[1] if any(not row.get("support_reason") for row in rows) else ()
        source_review(rows, diagnoses=diagnoses)
    candidates = receipt.get("corroborated_addresses") or ([out["address"]] if out.get("address") else [])
    if candidates:
        pairs((("Addresses supported by evidence", " · ".join(candidates)),))
    comparison = next((field for field in maps(output(stages, "validation").get("fields"))
                       if field.get("name") == "address"), {})
    decision = output(stages, "decision")
    st.markdown("**Verification action**")
    observed = comparison.get("observed")
    pairs((("Merchant-submitted address", submitted or comparison.get("submitted") or "Not captured"),
           ("Independently discovered address", observed or " · ".join(candidates) or "No confirmed address found"),
           ("Address match", comparison.get("state") if observed else "Unable to verify")))
    if decision.get("disposition"):
        finding("Required action", decision_text(decision.get("rationale")),
                badge=chip(OUTCOMES.get(decision["disposition"], title_case(decision["disposition"])),
                           "green" if decision["disposition"] == "verified" else "amber"))
    elif out.get("rationale"):
        st.caption(agent_display_text(out["rationale"]))


def agent_findings(case, open_hosted_example):
    st.metric("Total verification time", duration(case.verification_seconds))
    st.caption("Workflow elapsed time includes parallel processing and local checks. Agent and API durations may overlap.")
    timeline(case)
    stages = stages_for(case)
    key = st.selectbox("Verification stage", CHECK_STAGES, format_func=STAGE_TITLES.get,
                       key=f"demo-agent-{case.id}")
    stage = as_mapping(stages.get(key))
    out = as_mapping(stage.get("output"))
    section(STAGE_TITLES[key], SUBTITLES[key])
    if not out:
        state, color = stage_status(case, key, stages)
        finding(agent_display_text(stage.get("error") or skip_reason(case, key, stages)), badge=chip(state, color))
        if key == "address_verification":
            st.button("Open recorded hosted-search example", on_click=open_hosted_example)
        return
    if stage.get("error"):
        st.warning(agent_display_text(stage["error"]))
    if key == "extraction":
        lens(case, out, stages)
    elif key == "cedar_guard":
        guard(case, out, stages)
    elif key == "address_verification":
        locate(out, stage, stages, submitted=case.intake.profile["address"])
        st.button("Open recorded hosted-search example", on_click=open_hosted_example)
    elif key == "validation":
        match(case, out, stage)
    else:
        resolve(case, out, stages)
    exchanges = maps(stage.get("exchanges"))
    if exchanges:
        with st.expander("Model requests"):
            trace_requests([(key, exchange) for exchange in exchanges])
        technical_details(as_mapping(case.run), [(key, exchange) for exchange in exchanges])


def trace_requests(requests):
    rows = []
    for name, exchange in requests:
        request = as_mapping(exchange.get("request"))
        response = as_mapping(exchange.get("response"))
        status = response.get("status") or as_mapping(exchange.get("provider_error")).get("type") or "No response"
        rows.append((STAGE_TITLES[name], response.get("model") or request.get("model"), title_case(status),
                     duration(response["latency_ms"] / 1000) if response.get("latency_ms") is not None else None,
                     money(response.get("estimated_cost_usd"))))
    if rows:
        table(("Stage", "Model", "Result", "API time", "Estimated cost"), rows)


def technical_details(run, requests, *, locate_stage=None):
    with st.expander("Technical Details"):
        pairs((("Run or archive ID", run.get("id")), ("Workflow SHA-256", run.get("workflow_sha256")),
               ("Original policy", run.get("policy_version")), ("Search configuration", run.get("address_mode")),
               ("Manifest SHA-256", run.get("manifest_sha256"))))
        if replay := as_mapping(run.get("replay_policy")):
            st.json({"current_policy_replay": replay}, expanded=False)
        if eligibility := as_mapping(as_mapping(run.get("stages")).get("identification")):
            st.json({"internal_eligibility_check": eligibility}, expanded=False)
        if budget := run.get("budget"):
            st.json({"request_budget": budget}, expanded=False)
        if run.get("delivery_elapsed_ms") is not None:
            pairs((("Delivery elapsed time", duration(run["delivery_elapsed_ms"] / 1000)),))
        if evidence := as_mapping(as_mapping(locate_stage).get("tool_result")):
            st.json({"address_evidence_receipt": evidence}, expanded=False)
        for index, (name, exchange) in enumerate(requests, start=1):
            st.markdown(f"**Request {index} · {STAGE_TITLES[name]}**")
            st.json(exchange, expanded=False)


def trace(case):
    section("Execution trace", "Verification stages and the evidence behind the decision")
    if not (case.run or case.job):
        st.info("There is no execution trace for this submission.")
        return
    stages = stages_for(case)
    requests = [(name, exchange) for name in CHECK_STAGES
                for exchange in maps(as_mapping(stages.get(name)).get("exchanges"))]
    run = as_mapping(case.run)
    recorded = run.get("mode") == RECORDED
    st.caption("Recorded historical execution · saved results, no new model requests" if recorded else "Live execution")
    latency = run.get("latency_ms")
    pairs((("Recorded at" if recorded else "Started at", local_time(run["timestamp"]) if run.get("timestamp") else None),
           ("Processing time", duration(latency / 1000) if latency is not None else None),
           ("Model requests", len(requests)), ("Estimated run cost", money(run.get("estimated_cost")))))
    if run.get("actual"):
        decision_summary(run["actual"], run.get("reason"), as_mapping(run.get("replay_policy")))
    timeline(case)
    stage = as_mapping(stages.get("address_verification"))
    if stage:
        with st.expander("Locate · Address research", expanded=True):
            if stage.get("output"):
                locate(output(stages, "address_verification"), stage, stages, submitted=case.intake.profile["address"])
            elif stage.get("error"):
                st.warning(agent_display_text(stage["error"]))
    if requests:
        with st.expander("Model requests"):
            trace_requests(requests)
    from kyb.demo.trace_views import request_response_tracing, customer_data_boundaries
    request_response_tracing(case, stages)
    customer_data_boundaries(case, stages)
    technical_details(run, requests, locate_stage=stage)


def hosted_example(back_to_case):
    heading("Hosted search evidence", "Locate · saved Responses API tool receipts", chip("Recorded evidence", "blue"))
    st.button("Back to case", on_click=back_to_case, type="tertiary")
    development_benchmark()


def public_reference():
    latest = public_reference_run(followup=True)
    versions = ["Hosted follow-up", "Original validation panel"] if latest else ["Original validation panel"]
    selection = st.selectbox("Validation pass", versions)
    run = latest if selection == "Hosted follow-up" else public_reference_run()
    if not run:
        st.warning("The integrated public reference receipt is unavailable.")
        return
    stages = run["stages"]
    stage = as_mapping(stages.get("address_verification"))
    receipt = as_mapping(stage.get("tool_result"))
    section("Columbia Sportswear Company", "CP-V204 · historical integrated benchmark")
    finding("Human review required", run["reason"], badge=chip("Observed decision", "amber"))
    st.caption("The evaluation admitted Oregon registry number 6599310 on a synthetic specimen. The standard "
               "merchant policy accepts demo-format registration numbers. The archived decision and sources below "
               "describe the original execution.")
    locate(output(stages, "address_verification"), stage, stages)

    with st.expander("Current source checks · offline comparison"):
        route, rows, candidates = receipt_source_checks(receipt, current=True)
        if route == "match":
            st.write("Current source checks would pass the following candidate to Match.")
            for address in candidates:
                st.write(address)
        elif route:
            st.write("Current source checks still leave this candidate unverified.")
        else:
            st.info("Current source checks could not be completed from the saved run.")
        st.caption("This checks the saved citations under current source rules. It does not rerun Match or "
                   "replace the original decision.")
        source_review(rows)
    technical_details(run, [("address_verification", exchange) for exchange in maps(stage.get("exchanges"))],
                      locate_stage=stage)


def development_benchmark():
    section("Development benchmark", "Independent evaluation of address discovery and evidence support")
    st.caption("These saved cases measure Locate separately. They carry no merchant verification decision.")
    rows, captured, version, route = benchmark_search()
    examples = {"bookpeople": "BookPeople · supported address", "third-place": "Third Place Books · ambiguous branch",
                "labyrinth": "Labyrinth Books · incomplete source support",
                "fictional-lantern": "Invented merchant · no supported address"}
    selected = st.selectbox("Recorded search case", list(examples), format_func=examples.get)
    row = rows[selected]
    exchanges = maps(row.get("exchanges"))
    query = as_mapping(exchanges[0].get("request")).get("input", "{}") if exchanges else "{}"
    try:
        identity = as_mapping(json.loads(query))
    except (ValueError, TypeError):
        identity = {}
    discovery = as_mapping(row.get("discovery"))
    result = discovery.get("status")
    supported = result == "FOUND" and row.get("address_discovery_correct") and row.get("high_quality_evidence_correct")
    label = "Supported in benchmark" if supported else "Abstained" if result in {"AMBIGUOUS", "NOT_FOUND"} else "Unconfirmed"
    detail = discovery.get("physical_address") if supported else discovery.get("explanation")
    left, right = st.columns([1, 1.2], gap="large")
    with left:
        with st.container(border=True):
            section("Search identity", "Find an operating address for the identified business")
            pairs((("Business", identity.get("legal_name")), ("Country", identity.get("country")),
                   ("Locality", identity.get("locality")), ("Region", identity.get("region"))))
            finding(label, detail, badge=chip(title_case(result), "green" if supported else "amber"))
            pairs((("Observed model", route["model"]), ("Effort", route["reasoning"]),
                   ("Duration", duration(row["latency_ms"] / 1000)), ("Hosted calls", len(web_calls(exchanges)))))
            search_calls(exchanges)
        technical_details({"id": selected, "timestamp": captured, "manifest_sha256": version},
                          [("address_verification", exchange) for exchange in exchanges])
    with right:
        section("Source assessment", "Recorded evidence reviewed for address support")
        if not row["graded_evidence"]:
            st.info("The model returned no supporting source claims.")
        source_review(row["graded_evidence"])
        with st.expander(f'Consulted sources · {len(row["retrieved_urls"])}'):
            links(row["retrieved_urls"])
