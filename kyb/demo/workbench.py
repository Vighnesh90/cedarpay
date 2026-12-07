"""Risk Operations queue and the shared two-pane case workbench."""

import streamlit as st

from kyb.core import OUTCOMES, compare, integrity_replacement_required, record_event, reverse_corrections
from kyb.demo.evidence import agent_findings, stage_status, trace
from kyb.demo.execution import as_mapping, stages_for
from kyb.demo.review import (approval_issues, confirmed_field, document_config, lookup_registry,
                             registry_query, save_review, supported_registry)
from kyb.demo.state import AFTER, BEFORE, DOCUMENT_EVIDENCE, FIELDS, POLICY, REPLACEMENT_REASONS, REVIEWER, duration, local_time, now
from kyb.demo.ui import (activity, business_fields, chip, e, file_info, finding, heading, label_for, notice, pairs,
                         section, source_view, state, status_html, table, title_case)
from kyb.display_text import decision_text

QUEUE_FILTERS = {
    "All cases": None,
    "Requires human review": {"pending", "review", "error"},
    "Awaiting merchant": {"more_evidence", "resubmit"},
    "Verified": {"verified", "human_verified"},
    "Processing": {"running"},
    "Failed execution": {"error"},
}


def queue(demo, scenario, workflow, open_case):
    cases = demo.in_workflow(workflow)
    heading("Review queue", "Business verification · Risk Operations")
    filters = st.columns((1, 1, 1, 1))
    totals = (("Submitted", len(cases)),
              ("Needs review", sum(state(case) in QUEUE_FILTERS["Requires human review"] for case in cases)),
              ("Awaiting evidence", sum(state(case) in QUEUE_FILTERS["Awaiting merchant"] for case in cases)),
              ("Automatically verified" if workflow == AFTER else "Verified",
               sum(case.outcome == "verified" if workflow == AFTER else case.active for case in cases)))
    for column, (label, count) in zip(filters, totals):
        column.metric(label, count)
    if not cases:
        notice("No submissions in this workflow", "Submit business evidence in Merchant to create a case.",
               label="Empty queue", color="blue")
        return
    with st.container(border=True):
        filter_col, search_col, sort_col = st.columns((1, 1.4, 1))
        group = filter_col.selectbox("Case status", list(QUEUE_FILTERS), key=f"filter-{workflow}")
        phrase = search_col.text_input("Search by case or merchant", placeholder="Case ID or business name",
                                       key=f"queue-search-{workflow}").strip().casefold()
        order = sort_col.selectbox("Sort by", ["Oldest first", "Newest first", "Merchant A–Z"], key=f"sort-{workflow}")
        matching = [
            case for case in cases
            if (QUEUE_FILTERS[group] is None or state(case) in QUEUE_FILTERS[group])
            and (not phrase or phrase in f'{case.id} {case.intake.profile["legal_name"]}'.casefold())
        ]
        if order == "Merchant A–Z":
            matching.sort(key=lambda case: case.intake.profile["legal_name"].casefold())
        else:
            matching.sort(key=lambda case: case.submitted, reverse=order == "Newest first")
        table(("Case", "Merchant", "Country", "Review reason", "Evidence", "Submitted", "Age", "Reviewer", "Status"), [
            (case.id, case.intake.profile["legal_name"], case.intake.profile["country"], queue_reason(case),
             evidence_type(case), local_time(case.submitted), duration(case.queue_age), case.assignee or "Unassigned",
             status_html(case))
            for case in matching
        ], markup=(8,))
        if not matching:
            st.caption("No cases match the selected filters.")
        else:
            ids = [case.scenario_id for case in matching]
            select, action = st.columns((2, 1), vertical_alignment="bottom")
            opened = select.selectbox("Case to inspect", ids, index=ids.index(scenario) if scenario in ids else 0,
                                      format_func=lambda rid: f'{demo.latest(rid, workflow).id} · '
                                      f'{demo.latest(rid, workflow).intake.profile["legal_name"]}', key=f"queue-open-{workflow}-{scenario}")
            action.button("Open case", type="primary", on_click=open_case, args=(opened,))
    st.caption("Counts reflect submissions in this demo session.")


def queue_reason(case):
    if case.workflow == BEFORE:
        return "Document verification"
    if case.job:
        return "Verification processing"
    if case.run is None:
        return "Recording unavailable"
    if case.active:
        return "Verification complete"
    if case.outcome == "resubmit" and integrity_replacement_required(case.record):
        return "Visual integrity check failed"
    if case.outcome in {"resubmit", "more_evidence"}:
        return "Additional evidence"
    if case.outcome == "error":
        return "Execution unavailable"
    return "Policy exception"


def evidence_type(case):
    kind = as_mapping(case.checks.get("document")).get("kind")
    if not kind:
        stages = stages_for(case)
        kind = as_mapping(as_mapping(stages.get("extraction")).get("output")).get("document_kind")
    if kind and kind != "other":
        return title_case(kind)
    return file_info(case.intake).split(" · ", 1)[0]


def save_checks(case, key, values, label):
    saved = case.checks.get(key)
    changed = saved != values
    can_save = changed and (key != "manual_matches" or saved is not None
                            or any(value != "Select result" for value in values.values()))
    if st.button(f"Save {label}", key=f"save-{case.id}-{key}", disabled=not can_save):
        case.checks[key] = values
        record_event(case.record, REVIEWER, f"Saved {label}")
        st.rerun()
    if saved is not None:
        if changed:
            st.warning(f"Unsaved changes to {label}.")
        else:
            st.success(f"{label.capitalize()} saved successfully.")


def inspection_form(case):
    config = document_config(case)
    values = case.checks.get("document", {})
    types = ["Select document type", *dict.fromkeys(POLICY["document_headings"].values()),
             *[kind for kind in config["types"] if kind not in POLICY["document_headings"].values()]]
    issuers = ["Select issuing authority", *config["issuers"], "Other or unknown"]
    with st.container(key=f"inspection-{case.id}"):
        first, second = st.columns(2)
        kind = first.selectbox("Document type", types, key=f"doc-{case.id}-kind", index=types.index(values.get("kind", types[0])),
                               format_func=lambda value: title_case(value) if value != types[0] else value)
        issuer = second.selectbox("Issuing authority", issuers, key=f"doc-{case.id}-issuer", index=issuers.index(values.get("issuer", issuers[0])))
        first, second = st.columns(2)
        jurisdictions = ["Unconfirmed", *config["jurisdictions"], "Other"]
        jurisdiction = first.selectbox("Issuing jurisdiction", jurisdictions, key=f"doc-{case.id}-jurisdiction",
                                       index=jurisdictions.index(values.get("jurisdiction", "Unconfirmed")))
        languages = ("Unconfirmed", "English", "Spanish", "Other")
        language = second.selectbox("Source language", languages, key=f"doc-{case.id}-language", index=languages.index(values.get("language", "Unconfirmed")))
        visual_options = ("Needs assessment", "No unresolved visual concerns", "Unclear or unreadable", "Possible alteration")
        visual = st.selectbox("Visual evidence", visual_options, key=f"doc-{case.id}-visual",
                              index=visual_options.index(values.get("visual", visual_options[0])))
        resolution = st.text_area("Evidence and resolution notes", value=values.get("resolution", ""), max_chars=700, key=f"doc-{case.id}-notes",
                                  placeholder="Cite the page and note how you confirmed the issuer or resolved a concern.")
        confirmed = st.checkbox("I inspected every page and assessed the document against the policy.",
                                value=values.get("confirmed", False), key=f"doc-{case.id}-confirmed")
        save_checks(case, "document", {"kind": kind, "issuer": issuer, "jurisdiction": jurisdiction,
                    "language": language, "visual": visual, "resolution": resolution.strip(),
                    "confirmed": confirmed}, "document checks")


def field_form(case):
    values = case.checks.get("fields", {})
    with st.form(f"fields-{case.id}"):
        observed = {}
        for field, label in FIELDS.items():
            if case.intake.document.pages > 1:
                cell, page_cell = st.columns([2.4, 1])
            else:
                cell, page_cell = st, None
            observed[field] = cell.text_input(label, value=values.get(field, ""), max_chars=240).strip()
            if page_cell:
                observed[f"{field}_page"] = page_cell.number_input(f"{label} page", min_value=1,
                    max_value=case.intake.document.pages, step=1, value=values.get(f"{field}_page", 1))
        observed["address_absent"] = st.checkbox("I confirmed that no street address is printed.",
                                                 value=values.get("address_absent", False))
        st.caption("Record the source wording. Use independent research only when the street address is absent.")
        with st.expander("Explain equivalent wording"):
            st.caption("A reviewer may document equivalent name or address wording. Registration and expiry must agree.")
            for field in ("legal_name", "address"):
                key = f"{field}_equivalence"
                observed[key] = st.text_input(f"{label_for(field)} equivalence notes", max_chars=300,
                                              value=values.get(key, "")).strip()
        if st.form_submit_button("Save source fields"):
            case.checks["fields"] = observed
            record_event(case.record, REVIEWER, "Saved reviewer-transcribed fields")
            st.rerun()
    if values:
        table(("Field", "Submitted", "Reviewer evidence", "Comparison"), [
            (label, case.intake.profile[field], confirmed_field(case, field),
             compare(field, confirmed_field(case, field), case.intake.profile[field]))
            for field, label in FIELDS.items()
        ])
    with st.expander("Translation handoff"):
        st.caption("Use a translation specialist when source wording is outside your language expertise. "
                   "Record the English reading and its document page.")
        translation = case.checks.get("translation", {})
        with st.form(f"translation-{case.id}"):
            page = 1
            if case.intake.document.pages > 1:
                page = st.number_input("Source page", 1, case.intake.document.pages, translation.get("page", 1), step=1)
            original = st.text_area("Original passage", value=translation.get("original", ""), max_chars=800)
            english = st.text_area("English rendering", value=translation.get("english", ""), max_chars=800)
            origin = st.text_input("Translation reviewed by", value=translation.get("reviewed_by", ""), max_chars=100)
            if st.form_submit_button("Save translation"):
                if not all(text.strip() for text in (original, english, origin)):
                    st.error("Provide the original passage, English rendering and translator or reviewer.")
                else:
                    case.checks["translation"] = {"page": page, "original": original.strip(), "english": english.strip(),
                                                  "reviewed_by": origin.strip()}
                    record_event(case.record, REVIEWER, "Saved translation and source reference")
                    st.rerun()


def research(case):
    st.caption("Search the demonstration registry using the identity read from the original document.")
    query = registry_query(case)
    if not query:
        st.info("Record document eligibility, the printed identity and expiry, and confirm that the street address is absent.")
        return
    pairs((("Search name", query["legal_name"]), ("Registration", query["registration_number"]),
           ("Country", query["country"])))
    if st.button("Search demo registry", key=f"registry-{case.id}"):
        lookup_registry(case)
    if not case.registry or case.registry["query"] != query:
        return
    receipt = case.registry["receipt"]
    if receipt.get("status") == "found":
        finding(receipt["legal_name"], receipt.get("address"), badge=chip("Demo registry"))
        pairs((("Registration", receipt.get("registration_number")),
               ("Locality", f'{receipt.get("locality")}, {receipt.get("region")}')))
        if supported_registry(case):
            accepted = case.registry["accepted"]
            if st.button("Use registry address as evidence", key=f"accept-registry-{case.id}", disabled=accepted):
                case.registry["accepted"] = True
                record_event(case.record, REVIEWER, "Accepted matching demo registry evidence")
                st.rerun()
            if accepted:
                st.success("Registry evidence recorded.")
        else:
            st.warning("This record does not corroborate the submitted address.")
    else:
        finding("No corroborating registry address", title_case(receipt.get("status")), badge=chip("Unresolved", "amber"))


def reviewer_decision(case, demo):
    manual = case.workflow == BEFORE
    issues = [] if manual else approval_issues(case)
    if issues:
        with st.expander(f"Verification requirements · {len(issues)} outstanding"):
            for issue in issues:
                st.write(f"• {issue}")
    options = {"review": "Keep in review", "resubmit": "Request replacement evidence", "human_verified": "Verified"}
    latest = case.reviews[-1] if case.reviews else None
    with st.container(key=f"review-decision-{case.id}"):
        decision_key = f"decision-{case.id}"
        rationale_key = f"rationale-{case.id}"
        disposition = st.selectbox("Verification decision", list(options), format_func=options.get,
                                   key=decision_key, index=list(options).index(latest["outcome"]) if latest else 0)
        replacement_reason = None
        if disposition == "resubmit":
            reasons = list(REPLACEMENT_REASONS)
            previous_reason = (latest or {}).get("replacement_reason") or DOCUMENT_EVIDENCE
            replacement_reason = st.selectbox("Reason for replacement", reasons, format_func=REPLACEMENT_REASONS.get,
                                              index=reasons.index(previous_reason), key=f"replacement-reason-{case.id}")
        note = st.text_area("Reviewer rationale", max_chars=350, placeholder="Record the basis for this decision.",
                            key=rationale_key, value=latest["rationale"] if latest else "")
        if latest:
            saved_reason = latest.get("replacement_reason")
            if latest["outcome"] == "resubmit" and saved_reason is None:
                saved_reason = DOCUMENT_EVIDENCE
            if (disposition, note.strip(), replacement_reason) != (latest["outcome"], latest["rationale"], saved_reason):
                st.warning("Unsaved changes to the reviewer decision.")
            else:
                st.success("Reviewer decision recorded successfully.")
        if st.button("Record reviewer decision", type="primary", disabled=bool(case.job), key=f"submit-decision-{case.id}"):
            if disposition == "human_verified" and issues:
                st.error("Complete and resolve the verification requirements before verifying.")
            else:
                try:
                    save_review(case, disposition, note, manual_demo=manual, replacement_reason=replacement_reason)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    demo.pages[(case.scenario_id, case.workflow)] = "Home"
                    st.rerun()
    if case.reviews:
        with st.expander("Reviewer decision history"):
            for decision in reversed(case.reviews):
                reason = REPLACEMENT_REASONS.get(decision.get("replacement_reason"))
                history = f'<p>{e(decision["reviewer"])} · {e(local_time(decision["decided"]))}</p>'
                if reason:
                    history += f"<p>{e(reason)}</p>"
                finding(OUTCOMES[decision["outcome"]], decision["rationale"], body=history)
                with st.popover("Checks and evidence recorded"):
                    st.json({"checks": decision["checks"], "registry": decision["registry"],
                             "source_sha256": decision["source_sha256"]}, expanded=False)


def checks(case, demo):
    tab_document, tab_fields, tab_research, tab_decide = st.tabs(("Document", "Business fields", "Research", "Decision"))
    with tab_document:
        with st.expander("Document eligibility policy"):
            st.caption(document_config(case)["rule"])
        inspection_form(case)
    with tab_fields:
        field_form(case)
    with tab_research:
        research(case)
    with tab_decide:
        reviewer_decision(case, demo)


def exception_summary(case):
    if case.job:
        finding("Verification checks in progress", "Findings appear as the workflow returns them.",
                badge=chip("Live execution", "blue"))
        return
    if not case.run:
        finding("Reviewer assessment required", "There is no applicable recording for this submission.",
                badge=chip("Recording unavailable", "amber"))
        return
    stages = stages_for(case)
    result = case.run
    completed = sum(stage_status(case, key, stages)[0] == "Completed" for key in stages)
    detail = decision_text(result["reason"])
    if case.outcome != result["actual"]:
        detail = f'{OUTCOMES[result["actual"]]} in the original execution. {detail}'
        if recheck := as_mapping(result.get("replay_policy")):
            detail += f' Current policy outcome · {OUTCOMES[recheck["outcome"]]}. {decision_text(recheck["reason"])}'
    elif result.get("replay_policy") and case.active:
        detail = f"{detail} The current verification policy confirms the recorded approval."
    next_step = "Review the policy exception"
    if case.active:
        next_step = "Verification decision recorded"
    elif case.outcome in {"resubmit", "more_evidence"}:
        next_step = "Wait for replacement evidence"
    finding(next_step, detail, badge=chip(f"{completed} completed stages · {case.execution.lower()}",
                                        "green" if case.active else "amber"))


def correction_actions(case):
    corrections = [item for item in case.record["corrections"] if not item["reversed"]]
    if not corrections:
        return
    with st.expander("Address standardization history"):
        for item in corrections:
            pairs((("Merchant submitted", item["old"]), ("Standardized from source", item["new"]),
                   ("Source page", item["page"])))
        if st.button("Restore submitted address and review"):
            reverse_corrections(case.record)
            case.record["outcome"] = "review"
            record_event(case.record, REVIEWER, "Returned to review after restoring the submitted address")
            st.rerun()


def manual_match_checklist(case):
    section("Compare with the submitted document", "Check the declared details against the original document.")
    saved = case.checks.get("manual_matches", {})
    options = ("Select result", "Matches", "Does not match", "Missing or unclear")
    answers = {}
    columns = st.columns(2)
    for index, field in enumerate(("legal_name", "address", "registration_number")):
        choices = (*options, "Missing from document") if field == "address" else options
        answers[field] = columns[index % 2].selectbox(FIELDS[field], choices, index=choices.index(saved.get(field, choices[0])),
                                      key=f"match-{case.id}-{field}")
    expiry = ("Select result", "No — document is valid.", "Yes — document has expired.", "Unable to determine.")
    answers["expiry_date"] = columns[1].selectbox("Is the supporting document expired?", expiry,
                                         index=expiry.index(saved.get("expiry_date", expiry[0])),
                                         key=f"match-{case.id}-expiry")
    save_checks(case, "manual_matches", answers, "match checks")


def manual_review(case, demo):
    show_research = (case.checks.get("manual_matches", {}).get("address") == "Missing from document"
                     and document_config(case).get("allow_address_lookup"))
    tabs = st.tabs(["Match checks", "Document", *(["Research"] if show_research else []), "Decision"])
    with tabs[0]:
        manual_match_checklist(case)
    with tabs[1]:
        spanish_heading = "Constancia de domicilio comercial"
        if case.scenario_id == "CP-V202" and spanish_heading in case.intake.document.source_text(1):
            with st.expander("Manual translation example · page 1"):
                pairs((("Original Spanish", spanish_heading), ("English reading", "Business address certificate")))
                st.caption("Compare the translation with the original page and check the submitted fields separately.")
        inspection_form(case)
    if show_research:
        with tabs[2]:
            research(case)
    with tabs[-1]:
        reviewer_decision(case, demo)


def case_workbench(demo, case, show_queue, show_hosted):
    if not case:
        heading("Case workbench", "Choose a submitted case from the queue.")
        st.button("Open review queue", on_click=show_queue)
        return
    if case.reviewer_opened is None:
        case.reviewer_opened = now()
        record_event(case.record, REVIEWER, "Opened case workbench")
    with st.container(key="demo-case-context"):
        header, owner = st.columns([4.1, 1], vertical_alignment="center")
        with header:
            heading(case.intake.profile["legal_name"], f'{case.id} · {case.intake.profile["requirement"]}', status_html(case))
        if case.assignee:
            owner.caption(f"Assigned to {case.assignee}")
        else:
            owner.button("Assign to me", on_click=case.assign, width="stretch")
        facts, actions = st.columns([3.4, 1.25], gap="small", vertical_alignment="center")
        with facts:
            pairs((("Review reason", queue_reason(case)), ("Country", case.intake.profile["country"]),
                   ("Submitted", local_time(case.submitted)), ("Queue age", duration(case.queue_age))))
        with actions:
            st.button("← Review queue", on_click=show_queue, type="tertiary")
        section("Declared details")
        business_fields(case.intake.profile)
    if case.workflow == AFTER:
        exception_summary(case)
    review, source = st.columns([1.18, 1], gap="large")
    with review:
        if case.workflow == BEFORE:
            manual_review(case, demo)
        else:
            views = ["Agent findings", "Execution trace"]
            if (case.outcome in {"review", "error", "more_evidence", "resubmit"} and not case.job
                    or case.record["audit"] == "Selected for audit"):
                views.insert(1, "Review checks")
            view = st.segmented_control(
                "Case view", views, default="Agent findings",
                key=f"demo-case-view-{case.id}", label_visibility="collapsed",
            ) or "Agent findings"
            if view == "Agent findings":
                agent_findings(case, show_hosted)
            elif view == "Review checks":
                checks(case, demo)
            else:
                trace(case)
        if case.record["audit"] != "Not selected":
            st.caption(case.record["audit"])
        correction_actions(case)
        with st.expander("Case activity"):
            activity([(decision_text(row["action"]), f'{row["actor"]} · {local_time(row["time"])}')
                      for row in reversed(case.record["history"])])
        prior = demo.cases[(case.scenario_id, case.workflow)][:-1]
        if prior:
            with st.expander("Previous submissions"):
                table(("Case", "Original document", "Submitted", "Disposition"), [
                    (item.id, item.intake.document.name, local_time(item.submitted), status_html(item))
                    for item in reversed(prior)
                ], markup=(3,))
    with source:
        source_view(case)
