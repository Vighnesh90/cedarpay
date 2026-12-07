"""Merchant dashboard, shared verification intake and outcome screens."""

from dataclasses import replace
from datetime import datetime, timedelta

import streamlit as st

from kyb.demo.evidence import timeline
from kyb.demo.execution import apply_recording, live_ready, recorded_run, start_live
from kyb.submission_smoke import BUDGET
from kyb.demo.state import AFTER, BEFORE, FIELDS, RECORDED, REPLACEABLE, SGT, duration, fixture_intake, local_time
from kyb.demo.ui import activity, business_fields, chip, e, file_info, heading, notice, pairs, section, source_image, state

STEPS = ("Business details", "Supporting document", "Review submission")


def status_message(case):
    current = state(case)
    if current == "not_started":
        return ("Verify your business to accept payments",
                "Confirm your business details and submit a supporting document to activate your account.",
                "Action required", "amber")
    if current == "running":
        return ("We’re checking your business details",
                "You can leave this page while verification is underway.",
                "Verification in progress", "blue")
    if case.active:
        return ("Your business is verified",
                "Your account is ready to accept simulated payments.",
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
                "A specialist will review your submitted details and supporting document. No action is needed right now.",
                "Payments disabled", "amber")
    return ("Your evidence is with a specialist",
            "We need to review the business details and document before activating payments. No action is needed right now.",
            "Payments disabled", "amber")


def status_banner(case):
    title, description, label, color = status_message(case)
    notice(title, description, label=label, color=color)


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
        "verified": "Business verified · simulated payments enabled",
        "human_verified": "Business verified · simulated payments enabled",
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


def home(profile, case, set_page):
    heading("Home", f'{profile["legal_name"]} · US business account', chip("Sandbox · USD", "dark"))
    with st.container(key="demo-readiness"):
        copy, action = st.columns([3.4, 1], gap="medium", vertical_alignment="center")
        with copy:
            status_banner(case)
        if case:
            action.button("View verification status", on_click=set_page, args=("Status",), width="stretch")
        else:
            action.button("Verify business", on_click=set_page, args=(STEPS[0],), type="primary", width="stretch")
    stats, updates = st.columns([1.66, 1], gap="large")
    with stats:
        with st.container(border=True):
            section("Gross payment volume", "Last 7 days")
            payment_chart()
            st.caption("No payment activity yet.")
    with updates:
        with st.container(border=True):
            section("Recent account activity")
            activity(merchant_activity(case))
            if state(case) == "pending":
                st.caption("Estimated manual review time · 24 hours (illustrative)")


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


def intake_document(demo, scenario, intake, set_page):
    with st.container(border=True):
        section("Supporting document", "Upload current business evidence showing your legal name, registration, address and expiry.")
        st.html(f'<div class="cedar-file"><strong>{e(intake.document.name)}</strong><span>{e(file_info(intake))}</span></div>')
        with st.expander("Preview document"):
            preview_page = 1
            if intake.document.pages > 1:
                preview_page = st.number_input("Preview page", 1, intake.document.pages, 1, step=1)
            source_image(intake, preview_page, 410)
        uploaded = st.file_uploader("Replace selected document", type=["pdf", "png", "jpg", "jpeg"],
                                    key=f"replace-file-{scenario}",
                                    help="Use disclosure-safe demonstration files. PDF, PNG or JPEG, up to 12 MB.")
        if uploaded:
            if st.button(f"Use {uploaded.name}", key=f"apply-document-{scenario}"):
                try:
                    demo.drafts[scenario] = intake.with_document(uploaded.name, uploaded.getvalue())
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
        left, right = st.columns(2)
        left.button("Review submission", on_click=set_page, args=(STEPS[2],), type="primary")
        if intake.source_hash != fixture_intake(scenario).source_hash:
            if right.button("Restore scenario document"):
                original = fixture_intake(scenario)
                demo.drafts[scenario] = replace(original, profile=intake.profile)
                st.rerun()


def intake_review(demo, scenario, workflow, execution, intake, set_page):
    with st.container(border=True):
        section("Review your submission")
        business_fields(intake.profile)
        st.html(f'<div class="cedar-file"><strong>{e(intake.document.name)}</strong><span>{e(file_info(intake))}</span></div>')
        archive = None
        permitted = True
        if workflow == BEFORE:
            st.caption("A specialist will review your submission. Illustrative review estimate · 24 hours.")
        elif execution == RECORDED:
            archive = recorded_run(scenario, intake)
            if archive:
                st.caption("This demonstration will open the saved checks for this exact submission.")
            else:
                st.warning("No saved run matches these details and document. This submission will go to a specialist.")
        elif not live_ready():
            permitted = False
            st.info("Live execution is disabled. Choose Recorded execution to continue without API requests.")
        else:
            permitted = st.checkbox(
                f"I authorize paid execution on disclosure-safe demo evidence, with up to US${BUDGET:.2f} reserved.",
                key=f"live-consent-{scenario}-{len(demo.cases.get((scenario, workflow), ())) + 1}",
            )
        if st.button("Submit for verification", type="primary", disabled=not permitted):
            case = demo.submit(scenario, workflow)
            if workflow == AFTER:
                if execution == RECORDED:
                    apply_recording(case, archive)
                else:
                    start_live(case)
            set_page("Status")
            st.rerun()


def verification_status(demo, case, set_page, open_review):
    heading("Business verification", f"{case.intake.profile['legal_name']} · {case.id}")
    status_banner(case)
    left, right = st.columns([1.45, 1], gap="large")
    with left:
        with st.container(border=True):
            section("Verification progress")
            if case.job:
                job = case.job

                @st.fragment(run_every=1)
                def elapsed():
                    st.caption(f"Live elapsed time · {duration(job.elapsed())}")

                elapsed()
                timeline(case, merchant=True)
            elif case.run:
                run = case.run
                label = "Recorded processing" if run["mode"] == RECORDED else "Processing duration"
                st.caption(f'{label} · {duration(run["latency_ms"] / 1000)}')
                if run.get("replay_policy") and case.active:
                    st.caption("The recorded approval passed the current sandbox policy checks.")
                timeline(case, merchant=True)
            elif case.outcome == "pending":
                pairs((("Estimated manual review", "24 hours (illustrative)"), ("Your next step", "No action required")))
                st.caption("We’re checking your document, business details and account eligibility.")
            if case.outcome in REPLACEABLE:
                def replace_evidence():
                    key = case.scenario_id, case.workflow
                    demo.editing.add(key)
                    set_page(STEPS[0])
                st.button("Replace evidence", on_click=replace_evidence, type="primary")
    with right:
        with st.container(border=True):
            section("Account activity")
            activity(merchant_activity(case))
            st.caption(f'{case.intake.document.name} · {file_info(case.intake)}')
    actions = st.columns([1, 1, 2])
    actions[0].button("Return to dashboard", type="primary" if case.active else "secondary",
                      on_click=set_page, args=("Home",))
    actions[1].button("Open in Risk Operations", type="tertiary", on_click=open_review)


def other_merchant_page(name, profile, case, set_page):
    heading(name, f'{profile["legal_name"]} · US business account')
    if name == "Payments":
        status_banner(case)
        with st.container(border=True):
            section("Payment activity", "No payments have been recorded.")
            st.button("View verification" if case else "Verify business", on_click=set_page,
                      args=(("Status" if case else STEPS[0]),), type="primary")
    elif name in {"Transactions", "Customers"}:
        with st.container(border=True):
            section(f"No {name.lower()} yet")
            st.caption("New payment activity will appear here.")
            st.button("Return to dashboard", on_click=set_page, args=("Home",))
    else:
        with st.container(border=True):
            section("Business account")
            business_fields(profile)
            st.button("Open business verification", on_click=set_page, args=(("Status" if case else STEPS[0]),))


def merchant(demo, scenario, workflow, execution, navigation, go_home, open_review):
    key = (scenario, workflow)
    case = demo.latest(*key)
    page = demo.pages.get(key, "Home")
    intake = demo.draft(scenario)

    def set_page(value):
        demo.pages[key] = value
        go_home()

    if navigation != "Home":
        other_merchant_page(navigation, case.intake.profile if case else intake.profile, case, set_page)
    elif page == "Home":
        home(case.intake.profile if case else intake.profile, case, set_page)
    elif case and (page == "Status" or key not in demo.editing):
        verification_status(demo, case, set_page, open_review)
    else:
        heading("Business verification", f'{intake.profile["legal_name"]} · {intake.profile["requirement"]}')
        steps(page)
        form, context = st.columns([1.85, 1], gap="large")
        with form:
            if page == STEPS[0]:
                intake_details(demo, scenario, intake, set_page)
            elif page == STEPS[1]:
                intake_document(demo, scenario, intake, set_page)
            else:
                intake_review(demo, scenario, workflow, execution, intake, set_page)
            if page != STEPS[0]:
                st.button("Back a step", on_click=set_page, args=(STEPS[STEPS.index(page) - 1],), type="tertiary")
        with context:
            with st.container(border=True):
                section("Account readiness")
                pairs((("Country", "United States"), ("Requirement", intake.profile["requirement"]),
                       ("Payments", "Disabled until verified")))
                st.button("Back to dashboard", on_click=set_page, args=("Home",), type="tertiary")
            if page == STEPS[1]:
                with st.container(border=True):
                    section("Business details on file")
                    business_fields(intake.profile)
