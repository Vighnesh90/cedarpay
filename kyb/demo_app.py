"""Streamlit entry point for the CedarPay product demonstration."""

from pathlib import Path

import streamlit as st

from kyb.app import lab
from kyb.demo.evidence import hosted_example, stage_status, timeline
from kyb.demo.execution import poll_live, recorded_run, smoke_report, stages_for, validation_report
from kyb.demo.merchant import merchant
from kyb.demo.review import review_progress
from kyb.demo.state import (AFTER, BEFORE, LIVE, PROFILES, RECORDED, REPLACEABLE, SCENARIOS, WORKFLOWS,
                            DemoSession, duration, fixture_intake)
from kyb.demo.ui import chip, e, heading, notice, section, status, table
from kyb.demo.workbench import case_workbench, queue

STYLE = Path(__file__).with_name("demo") / "styles.css"
MERCHANT = "Merchant"
RISK = "Risk Operations"
HOME = "Home"
QUEUE = "Review queue"
CASE = "Case workbench"
HOSTED = "Hosted search"
LAB = "Evaluation Lab"
COMPARE = "Compare workflows"


ILLUSTRATIVE = "Illustrative walkthrough"
WALKTHROUGH = {
    "CP-V202": ("Complete submission", "Approved in 24–48 hours", "A specialist verifies the complete submission.",
                 "Approved in 1 minute", "The agents verify the submission and activate payments."),
    "CP-V206": ("Altered document", "Incorrectly approved", "A specialist misses the alteration and lets the submission through.",
                 "Automatically held", "The agents flag the alteration and automatically request a replacement document."),
    "CP-V205": ("Missing street address", "Approval can take longer than 48 hours",
                 "A specialist must obtain and verify the missing address before approving.",
                 "Automatically requests the address",
                 "The agents look for a verified address and ask the merchant for evidence when they cannot confirm it."),
}


def walkthrough(scenario, workflow, perspective):
    name, manual, manual_detail, automated, automated_detail = WALKTHROUGH[scenario]
    heading(name, perspective, chip("Illustrative walkthrough"))
    if workflow == BEFORE:
        notice(manual, manual_detail, label="Manual review", color="amber")
    else:
        notice(automated, automated_detail, label="No manual review in this scenario",
               color="green" if scenario == "CP-V202" else "amber")
    table(("Before agent implementation", "After agent implementation"), [(manual, automated)])
    if scenario == "CP-V202":
        translation_example(scenario, workflow)
    st.caption("These are scripted outcomes and illustrative timings. Recorded execution shows what the agents actually did.")


def translation_example(scenario, workflow):
    section("Translation check", "Spanish address document · page 1")
    original = "Constancia de domicilio comercial"
    if workflow == BEFORE:
        label, english = "Manual translation example", "Business address certificate"
        check = "The reviewer compares the English wording with the Spanish original before using it."
    else:
        run = recorded_run(scenario, fixture_intake(scenario))
        extraction = (run or {}).get("stages", {}).get("extraction", {}).get("output") or {}
        label = "CedarLens · recorded translation"
        english = extraction.get("document_heading_translation") or "Recorded translation unavailable"
        check = "CedarLens keeps the source wording and its page reference with the translation."
    table(("Original Spanish", label), [(original, english)])
    st.caption(check + " The heading helps identify the document. Name, address and registration still need to match.")


def set_risk_view(view, scenario=None):
    st.session_state["demo-perspective"] = RISK
    st.session_state["demo-risk-nav"] = view
    if scenario is not None:
        st.session_state["demo-scenario"] = scenario


def go_home():
    if st.session_state.get("demo-merchant-nav") != HOME:
        st.session_state["demo-merchant-nav"] = HOME


def controls():
    with st.container(key="demo-controls"):
        perspective, workflow, scenario = st.columns([1, 1.6, 1.6], gap="medium")
        perspective = perspective.selectbox("Perspective", [MERCHANT, RISK], key="demo-perspective")
        workflow = workflow.selectbox("Workflow", WORKFLOWS, key="demo-workflow")
        options = [*WALKTHROUGH, "CP-V203"]
        scenario = scenario.selectbox("Scenario", options,
                                      format_func=lambda rid: WALKTHROUGH[rid][0] if rid in WALKTHROUGH else SCENARIOS[rid].name,
                                      key="demo-scenario")
    return perspective, workflow, scenario


def reset_demo(demo):
    if not demo.running_cases():
        st.session_state.clear()


def remember_execution_mode():
    st.session_state["demo-preferred-execution"] = st.session_state["demo-execution-mode"]


def demo_settings(demo, workflow, scenario):
    with st.sidebar.expander("Demo Settings"):
        illustrative = st.checkbox("Illustrative walkthrough", disabled=scenario not in WALKTHROUGH)
        illustrative = illustrative and scenario in WALKTHROUGH
        mode = RECORDED
        if workflow == AFTER and not illustrative:
            preference = st.session_state.get("demo-preferred-execution", RECORDED)
            mode = st.selectbox("Execution", [RECORDED, LIVE], index=[RECORDED, LIVE].index(preference),
                                key="demo-execution-mode", on_change=remember_execution_mode)
        monitor = st.checkbox("Show Demo Execution Monitor", key="demo-monitor")
        busy = bool(demo.running_cases())
        st.button("Reset demo", on_click=reset_demo, args=(demo,), disabled=busy,
                  help="Reset is available after active verifications finish.")
    return (ILLUSTRATIVE if illustrative and scenario in WALKTHROUGH else mode), monitor


def execution_monitor(demo, scenario):
    cases = [case for history in demo.cases.values() for case in history if case.execution == LIVE]
    with st.container(border=True, key="execution-monitor"):
        section("Demo Execution Monitor", "Presenter view · live API executions")
        if not cases:
            st.info("Submit a verification in Live execution to start monitoring.")
            return
        ids = {case.id: case for case in sorted(cases, key=lambda case: (case.scenario_id != scenario, -case.submitted.timestamp()))}
        case = ids[st.selectbox("Execution case", list(ids))]
        if case.job:
            @st.fragment(run_every=1)
            def elapsed():
                if case.job:
                    st.caption(f"Elapsed · {duration(case.job.elapsed())}")
            elapsed()
        elif case.run:
            st.caption(f'Elapsed · {duration(case.run["latency_ms"] / 1000)} · Decision · {status(case)[0]}')
        timeline(case)


def sidebar(perspective, profile, demo):
    with st.sidebar:
        st.html('<div class="cedar-brand"><span class="cedar-logo" aria-hidden="true">C</span>CedarPay</div>')
        st.html(f'<div class="cedar-account">{e(profile["legal_name"])}'
                f'<span>{e(profile["account_id"])} · US sandbox</span></div>')
        if perspective == MERCHANT:
            st.html('<div class="cedar-sidebar-label">Merchant account</div>')
            page = st.radio("Merchant navigation", [HOME, "Payments", "Transactions", "Customers", "Account settings"],
                            label_visibility="collapsed", key="demo-merchant-nav")
        else:
            st.html('<div class="cedar-sidebar-label">Risk workspace</div>')
            page = st.radio("Risk navigation", [QUEUE, CASE, HOSTED, LAB, COMPARE],
                            label_visibility="collapsed", key="demo-risk-nav")
        st.divider()
        st.caption("Fictional merchant data")
    return page


def compare_case(demo, scenario):
    before = demo.latest(scenario, BEFORE)
    after = demo.latest(scenario, AFTER)
    same = not (before and after) or before.intake.same_evidence(after.intake)
    heading("Compare workflows", f'{PROFILES[scenario]["legal_name"]} · {SCENARIOS[scenario].name}',
            chip("Shared evidence", "green") if before and after and same else "")
    if not same:
        st.warning("The two cases have different submissions. Use the same document and business details for a like-for-like comparison.")
    elif not before or not after:
        st.caption("Submit the same case in each workflow to compare its outcomes here.")
    section("Merchant experience")
    table(("Measure", BEFORE, AFTER), [
        ("Verification status", status(before)[0] if before else "Awaiting submission",
         status(after)[0] if after else "Awaiting submission"),
        ("Merchant action", merchant_action(before), merchant_action(after)),
        ("Payments", "Enabled" if before and before.active else "Disabled",
         "Enabled" if after and after.active else "Disabled"),
        ("Time to merchant resolution", elapsed_resolution(before), elapsed_resolution(after)),
        ("Verification processing time", "Manual review", duration(after.run["latency_ms"] / 1000)
         if after and after.run else None),
    ])
    section("Risk Operations")
    table(("Measure", BEFORE, AFTER), [
        ("Evidence gathering", "Reviewer reads and records original evidence", assisted_evidence(after)),
        ("Reviewer checks recorded", manual_count(before), manual_count(after)),
        ("Unresolved work", next_action(before), next_action(after)),
        ("Final decision", status(before)[0] if before else "—", status(after)[0] if after else "—"),
    ])
    st.caption("Processing time measures the workflow run. Time to merchant resolution includes human review where required.")
    if current := validation_report():
        summary = current[0]["workflow_observed_counts"]
        table(("Recorded validation v2", "Observed"), [
            (label.replace("disposition", "decision"), f"{summary[label][0]}/{summary[label][1]}") for label in
            ("Exact disposition", "Eligible approval rate", "Automation coverage", "Manual-review rate")
        ])
    if historical := smoke_report("scored"):
        correct, total = historical[0]["metrics"]["Final · correct disposition"]
        st.caption(f"Historical scored smoke · {correct}/{total} expected decisions matched. "
                   "Reviewer time savings have yet to be measured.")

def merchant_action(case):
    if not case:
        return "Submit business evidence"
    if case.outcome in REPLACEABLE:
        return "Provide replacement evidence" if case.outcome != "error" else "Wait for review or replace evidence"
    return "No action required"


def elapsed_resolution(case):
    if not case:
        return "—"
    if case.outcome in {"verified", "human_verified", "rejected", "resubmit", "more_evidence"} and case.resolved:
        if case.run and case.run["mode"] == RECORDED and case.reviewer_decided is None:
            return "Recorded outcome"
        return duration((case.resolved - case.submitted).total_seconds())
    return "Pending"


def assisted_evidence(case):
    if not case:
        return "Awaiting submission"
    stages = stages_for(case)
    complete = sum(stage_status(case, key, stages)[0] == "Completed" for key in stages)
    return f"{complete} available workflow findings" if complete else "No available findings"


def manual_count(case):
    if case and case.workflow == BEFORE:
        return sum(value != "Select result" for value in case.checks.get("manual_matches", {}).values())
    return sum(value is True for value in review_progress(case).values()) if case else None


def next_action(case):
    if not case:
        return "—"
    if case.active:
        return "No open verification tasks"
    if case.job:
        return "Wait for the running checks"
    if case.outcome in {"more_evidence", "resubmit"}:
        return "Wait for replacement evidence"
    if case.run:
        return case.run["reason"]
    return "Inspect the document and complete the checklist"


def watch_executions(demo, scenario, workflow, show_progress):
    if not demo.running_cases():
        return

    @st.fragment(run_every=.45)
    def watch():
        update_view = False
        any_finished = False
        for case in demo.running_cases():
            event_count = len(case.events)
            any_finished |= poll_live(case)
            if show_progress and (case.scenario_id == scenario and case.workflow == workflow
                                  or st.session_state.get("demo-monitor")):
                update_view |= len(case.events) != event_count
        if any_finished or update_view:
            st.rerun()

    watch()


def main():
    st.set_page_config(page_title="CedarPay · Verification demo", layout="wide", initial_sidebar_state="expanded")
    st.html(STYLE)
    demo = st.session_state.setdefault("demo-session", DemoSession())
    perspective, workflow, scenario = controls()
    execution, monitor = demo_settings(demo, workflow, scenario)
    watch_executions(demo, scenario, workflow, monitor or perspective == RISK)
    if monitor:
        execution_monitor(demo, scenario)
    case = demo.latest(scenario, workflow)
    profile = case.intake.profile if case else demo.draft(scenario).profile
    if execution == ILLUSTRATIVE:
        walkthrough(scenario, workflow, perspective)
        return
    page = sidebar(perspective, profile, demo)
    if perspective == MERCHANT:
        merchant(demo, scenario, workflow, execution, page, go_home, lambda: set_risk_view(CASE))
    elif page == QUEUE:
        queue(demo, scenario, workflow, lambda rid: set_risk_view(CASE, rid))
    elif page == CASE:
        case_workbench(demo, case, lambda: set_risk_view(QUEUE), lambda: set_risk_view(HOSTED))
    elif page == HOSTED:
        hosted_example(lambda: set_risk_view(CASE))
    elif page == LAB:
        lab(allow_live=False)
    else:
        compare_case(demo, scenario)


if __name__ == "__main__":
    main()
