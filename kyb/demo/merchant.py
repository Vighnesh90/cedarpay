"""Merchant dashboard, shared verification intake and outcome screens."""

from dataclasses import replace
from datetime import datetime, timedelta

import streamlit as st

from kyb.demo.execution import apply_recording, live_blocker, recorded_run, start_live
from kyb.demo.state import AFTER, BEFORE, FIELDS, RECORDED, REPLACEABLE, SGT, fixture_intake, local_time
from kyb.demo.ui import activity, business_fields, chip, e, file_info, heading, notice, pairs, section, source_image, state

STEPS = ("Business details", "Supporting document")


def status_message(case):
    current = state(case)
    if current == "not_started":
        return ("Verify your business to accept payments",
                "Confirm your business details and submit a supporting document to activate your account.",
                "Action required", "amber")
    if current == "running":
        return ("Business verification in progress",
                "We’re verifying your business details and supporting document. This typically takes a few minutes. "
                "No action is needed right now. You can return to your dashboard while we complete the verification.",
                "Verification in progress", "blue")
    if case.active:
        return ("Your business is verified.",
                "Your account is ready to accept payments.",
                "Payments enabled", "green")
    if current in {"resubmit", "more_evidence"}:
        return ("We need another document",
                "Submit a current document with the required business details so we can continue.",
                "Action required", "amber")
    if current == "error":
        return ("Verification is temporarily unavailable",
                "Our team can review your submission. You can also upload replacement evidence.",
                "Payments disabled", "red")
    if current == "rejected":
        return ("We couldn’t verify your business",
                "Contact support for help with your business verification.",
                "Payments disabled", "red")
    if current == "pending" and case.workflow == BEFORE:
        return ("Business verification pending",
                "A specialist will review your submitted details and supporting document. No action is needed right now. "
                "Verification typically takes 24–48 hours.",
                "Payments disabled", "amber")
    return ("Your evidence is with a specialist",
            "We need to review the business details and document before activating payments. No action is needed right now.",
            "Payments disabled", "amber")


def status_banner(case, *, action_label=None, on_action=None, view_status=None):
    title, description, label, color = status_message(case)

    def actions():
        st.button(action_label, on_click=on_action, type="primary", width="stretch")
        if view_status:
            st.button("View verification status", on_click=view_status, type="tertiary", width="stretch")

    notice(title, description, label=label, color=color, actions=actions if on_action else None)


def merchant_activity(case):
    if not case:
        return [("Account opened", "Complete business verification to start accepting payments.")]
    entries = [("Business evidence submitted", local_time(case.submitted))]
    title = {
        "review": "Sent for specialist review",
        "more_evidence": "Additional evidence requested",
        "resubmit": "Replacement document requested",
        "error": "Verification checks unavailable",
        "rejected": "Verification could not be completed",
        "verified": "Business verified · payments enabled",
        "human_verified": "Business verified · payments enabled",
    }.get(case.outcome)
    if title:
        entries.insert(0, (title, local_time(case.resolved or case.submitted)))
    if any(not item["reversed"] for item in case.record["corrections"]):
        entries.insert(0, ("Address format standardized", local_time(case.resolved or case.submitted)))
    return entries


def payment_chart():
    today = datetime.now(SGT).date()
    ticks = "".join(f"<span>{e((today - timedelta(days=offset)).strftime('%d %b'))}</span>"
                    for offset in (6, 5, 4, 3, 2, 1, 0))
    st.html(
        '<div class="cedar-amount">$0.00 <small>USD</small></div>'
        '<div class="cedar-chart" role="img" aria-label="Gross payment volume was zero dollars on each of the last seven days">'
        '<div class="cedar-chart-grid"><span style="top:0">$4.00</span><span style="top:50%">$2.00</span>'
        '<span style="top:100%">$0.00</span></div>'
        f'<div class="cedar-chart-ticks">{ticks}</div></div>'
    )


def payment_dashboard(case):
    stats, updates = st.columns([1.66, 1], gap="large")
    with stats:
        with st.container(border=True):
            section("Gross Payment Volume", "Last 7 days")
            payment_chart()
            st.caption("No payment activity yet.")
    with updates:
        with st.container(border=True):
            section("Account Activity")
            activity(merchant_activity(case))


def home(name, profile, case, set_page, open_review, replace_evidence):
    heading(name, f'{profile["legal_name"]} · US business account', chip("Sandbox · USD", "dark"))
    if case is None:
        status_banner(case, action_label="Verify business", on_action=lambda: set_page(STEPS[0]))
    elif state(case) in REPLACEABLE:
        status_banner(case, action_label="Replace evidence", on_action=replace_evidence,
                      view_status=lambda: set_page("Status"))
    else:
        with st.container(key="demo-readiness"):
            copy, action = st.columns([3.4, 1], gap="medium", vertical_alignment="center")
            with copy:
                status_banner(case)
            if case.active:
                action.button("Open in Risk Operations", on_click=open_review)
            else:
                action.button("View verification status", on_click=set_page, args=("Status",), width="stretch")
    payment_dashboard(case)


def steps(current):
    items = []
    for index, item in enumerate(STEPS, start=1):
        css_class = "cedar-step current" if item == current else "cedar-step"
        current_attr = ' aria-current="step"' if item == current else ""
        items.append(f'<span class="{css_class}"{current_attr}><span>{index}</span>{e(item)}</span>')
    st.html('<div class="cedar-steps" aria-label="Verification steps">' + "".join(items) + "</div>")


def intake_details(demo, scenario, intake, set_page):
    with st.form(f"intake-details-{scenario}"):
        section("Business information", "Use the details that appear on your business records.")
        columns = st.columns(2)
        values = {}
        for index, (key, label) in enumerate(FIELDS.items()):
            values[key] = columns[index % 2].text_input(label, value=intake.profile[key], max_chars=240,
                                                          help="Use YYYY-MM-DD." if key == "expiry_date" else None)
        if st.form_submit_button("Continue to document", type="primary"):
            try:
                demo.drafts[scenario] = intake.with_details(values)
            except ValueError as error:
                st.error(str(error))
            else:
                set_page(STEPS[1])
                st.rerun()


def intake_document(demo, scenario, workflow, execution, intake, set_page, on_live_submit):
    key = (scenario, workflow)
    selected = demo.documents.get(key)
    with st.container(border=True):
        section("Supporting document", "Add current business evidence showing your legal name, registration, address and expiry.")
        if selected:
            st.html(f'<div class="cedar-file"><strong>{e(selected.document.name)}</strong><span>{e(file_info(selected))}</span></div>')
            if st.button("Remove document"):
                demo.documents.pop(key)
                st.rerun()
        elif st.button("Add sample document", type="primary"):
            demo.documents[key] = fixture_intake(scenario)
            st.rerun()

        uploaded = st.file_uploader("Replace document" if selected else "Upload a document",
                                    type=["pdf", "png", "jpg", "jpeg"], key=f"document-{key}",
                                    help="PDF, PNG or JPEG up to 12 MB.")
        if uploaded and st.button("Use uploaded document"):
            try:
                demo.documents[key] = intake.with_document(uploaded.name, uploaded.getvalue())
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.rerun()

        submitted = replace(selected, profile=intake.profile) if selected else None
        archive = recorded_run(scenario, submitted) if submitted and workflow == AFTER and execution == RECORDED else None
        blocker = live_blocker() if workflow == AFTER and execution != RECORDED else None
        if blocker:
            st.info(blocker)
        elif submitted and workflow == AFTER and execution == RECORDED and not archive:
            st.warning("No saved verification matches these details and document. This submission will go to a specialist.")
        if st.button("Submit for verification", type="primary", disabled=not submitted or bool(blocker)):
            case = demo.submit(scenario, workflow, intake=submitted)
            if workflow == AFTER:
                if execution == RECORDED:
                    apply_recording(case, archive)
                else:
                    start_live(case)
                    on_live_submit(case)
            demo.documents.pop(key, None)
            set_page("Status")
            st.rerun()
        if selected:
            with st.expander("Preview document", expanded=True):
                page = 1
                if selected.document.pages > 1:
                    page = st.number_input("Preview page", 1, selected.document.pages, 1, step=1)
                source_image(selected, page, 410)


def verification_status(case, set_page, open_review, replace_evidence):
    heading("Business verification", f"{case.intake.profile['legal_name']} · {case.id}")
    if state(case) in REPLACEABLE:
        status_banner(case, action_label="Replace evidence", on_action=replace_evidence)
    else:
        status_banner(case)
    payment_dashboard(case)
    actions = st.columns([1, 1, 2])
    actions[0].button("Return to dashboard", on_click=set_page, args=("Home",))
    actions[1].button("Open in Risk Operations", type="tertiary", on_click=open_review)


def other_merchant_page(name, profile, case, set_page):
    heading(name, f'{profile["legal_name"]} · US business account')
    if name in {"Transactions", "Customers"}:
        with st.container(border=True):
            section(f"No {name.lower()} yet")
            st.caption("New payment activity will appear here.")
            st.button("Return to dashboard", on_click=set_page, args=("Home",))
    else:
        with st.container(border=True):
            section("Business account")
            business_fields(profile)
            st.button("Open business verification", on_click=set_page, args=(("Status" if case else STEPS[0]),))


def merchant(demo, scenario, workflow, execution, navigation, go_home, open_review, on_live_submit):
    key = (scenario, workflow)
    case = demo.latest(*key)
    page = demo.pages.get(key, "Home")
    intake = demo.draft(scenario)

    def set_page(value):
        demo.pages[key] = value
        go_home()

    def replace_evidence():
        demo.editing.add(key)
        demo.documents.pop(key, None)
        demo.drafts[scenario] = case.intake
        set_page(STEPS[0])

    if navigation == "Payments":
        home("Payments", case.intake.profile if case else intake.profile, case, set_page, open_review, replace_evidence)
    elif navigation != "Home":
        other_merchant_page(navigation, case.intake.profile if case else intake.profile, case, set_page)
    elif page == "Home":
        home("Home", case.intake.profile if case else intake.profile, case, set_page, open_review, replace_evidence)
    elif case and (page == "Status" or key not in demo.editing):
        verification_status(case, set_page, open_review, replace_evidence)
    else:
        heading("Business verification", intake.profile["legal_name"])
        steps(page)
        form, context = st.columns([1.85, 1], gap="large")
        with form:
            if page == STEPS[0]:
                intake_details(demo, scenario, intake, set_page)
            else:
                intake_document(demo, scenario, workflow, execution, intake, set_page, on_live_submit)
            if page != STEPS[0]:
                st.button("Back a step", on_click=set_page, args=(STEPS[STEPS.index(page) - 1],), type="tertiary")
        with context:
            with st.container(border=True):
                section("Account readiness")
                pairs((("Business name", "Provided"), ("Business address", "Provided"),
                       ("Business registration number", "Provided"),
                       ("Supporting document verification", "Awaiting verification" if key in demo.documents else "Document needed")))
                st.button("Back to dashboard", on_click=set_page, args=("Home",), type="tertiary")
            if page == STEPS[1]:
                with st.container(border=True):
                    section("Business details on file")
                    business_fields(intake.profile)
