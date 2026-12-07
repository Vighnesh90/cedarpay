"""Streamlit entry point for the CedarPay product demonstration."""

from pathlib import Path

import streamlit as st

from kyb.app import lab
from kyb.demo.evidence import hosted_example, stage_status
from kyb.demo.execution import poll_live, smoke_report, stages_for, validation_report
from kyb.demo.merchant import merchant
from kyb.demo.review import review_progress
from kyb.demo.state import (AFTER, BEFORE, LIVE, POLICY, PROFILES, RECORDED, REPLACEABLE, SCENARIOS, WORKFLOWS,
                            DemoSession, duration)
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


def set_risk_view(view, scenario=None):
    st.session_state["demo-perspective"] = RISK
    st.session_state["demo-risk-nav"] = view
    if scenario is not None:
        st.session_state["demo-scenario"] = scenario


def go_home():
    if st.session_state.get("demo-merchant-nav") != HOME:
        st.session_state["demo-merchant-nav"] = HOME


def controls():
    st.html('<div class="cedar-top"><p>Verification demo</p>'
            f'{chip("US policy · " + POLICY["version"])}</div>')
    with st.container(key="demo-controls"):
        perspective, workflow, scenario, execution = st.columns([1, 1.6, 1.6, 1.05], gap="medium")
        perspective = perspective.selectbox("Perspective", [MERCHANT, RISK], key="demo-perspective")
        workflow = workflow.selectbox("Workflow", WORKFLOWS, key="demo-workflow")
        scenario = scenario.selectbox("Scenario", list(SCENARIOS), format_func=lambda rid: SCENARIOS[rid].name,
                                      key="demo-scenario")
        execution = execution.selectbox("Execution", [RECORDED, LIVE], key="demo-execution",
                                        help="Execution mode applies when submitting in After agent implementation.")
    return perspective, workflow, scenario, execution


def reset_demo():
    st.session_state.clear()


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
        st.button("Reset demo", type="tertiary", on_click=reset_demo, disabled=bool(demo.running_cases()))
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
    left, right = st.columns(2)
    with left:
        notice("24 hours", "Illustrative baseline for the manual verification queue.", label="Baseline", color="amber")
    with right:
        notice("1 minute", "Illustrative decision target for eligible merchants.", label="Target")
    section("Merchant experience")
    table(("Measure", BEFORE, AFTER), [
        ("Verification status", status(before)[0] if before else "Awaiting submission",
         status(after)[0] if after else "Awaiting submission"),
        ("Merchant action", merchant_action(before), merchant_action(after)),
        ("Simulated payments", "Enabled" if before and before.active else "Disabled",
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
        ("Final disposition", status(before)[0] if before else "—", status(after)[0] if after else "—"),
    ])
    st.caption("Processing time measures the workflow run. Time to merchant resolution includes human review where required.")
    if current := validation_report():
        summary = current[0]["workflow_observed_counts"]
        table(("Recorded validation v2", "Observed"), [
            (label, f"{summary[label][0]}/{summary[label][1]}") for label in
            ("Exact disposition", "Eligible approval rate", "Automation coverage", "Manual-review rate")
        ])
    if historical := smoke_report("scored"):
        correct, total = historical[0]["metrics"]["Final · correct disposition"]
        st.caption(f"Historical scored smoke · {correct}/{total} expected dispositions matched. "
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


def watch_executions(demo, scenario, workflow):
    if not demo.running_cases():
        return

    @st.fragment(run_every=.45)
    def watch():
        update_view = False
        any_finished = False
        for case in demo.running_cases():
            event_count = len(case.events)
            any_finished |= poll_live(case)
            if case.scenario_id == scenario and case.workflow == workflow:
                update_view |= len(case.events) != event_count
        if any_finished or update_view:
            st.rerun()

    watch()


def main():
    st.set_page_config(page_title="CedarPay · Verification demo", layout="wide", initial_sidebar_state="expanded")
    st.html(STYLE)
    demo = st.session_state.setdefault("demo-session", DemoSession())
    perspective, workflow, scenario, execution = controls()
    watch_executions(demo, scenario, workflow)
    case = demo.latest(scenario, workflow)
    profile = case.intake.profile if case else demo.draft(scenario).profile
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
