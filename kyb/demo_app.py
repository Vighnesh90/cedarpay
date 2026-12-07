"""Streamlit entry point for the CedarPay product demonstration."""

from pathlib import Path
import sys

# Streamlit Cloud adds the entrypoint directory, not necessarily its parent.
# Resolve package imports independently of the server working directory.
_PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st

from kyb.app import lab
from kyb.demo.evidence import hosted_example, stage_status
from kyb.demo.execution import poll_live, smoke_report, stages_for, validation_report
from kyb.demo.merchant import merchant
from kyb.demo.monitor import execution_monitor
from kyb.demo.review import review_progress
from kyb.demo.state import (AFTER, BEFORE, LIVE, PROFILES, RECORDED, REPLACEABLE, SCENARIOS, WORKFLOWS,
                            DemoSession, duration)
from kyb.demo.ui import chip, e, heading, section, status, table
from kyb.demo.workbench import case_workbench, queue
from kyb.display_text import decision_text

STYLE = Path(__file__).with_name("demo") / "styles.css"
MERCHANT = "Merchant"
RISK = "Risk Operations"
HOME = "Home"
QUEUE = "Review queue"
CASE = "Case workbench"
HOSTED = "Hosted search"
LAB = "Evaluation Lab"
COMPARE = "Compare workflows"


DEMO_SCENARIOS = {
    "CP-V202": "Complete submission",
    "CP-V206": "Altered document",
    "CP-V205": "Missing street address",
    "CP-V203": "Reordered street address",
}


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
        if st.session_state.get("demo-scenario", next(iter(DEMO_SCENARIOS))) not in DEMO_SCENARIOS:
            st.session_state["demo-scenario"] = next(iter(DEMO_SCENARIOS))
        scenario = scenario.selectbox("Scenario", list(DEMO_SCENARIOS), format_func=DEMO_SCENARIOS.get,
                                      key="demo-scenario")
    return perspective, workflow, scenario


def reset_demo(demo):
    if not demo.running_cases():
        st.session_state.clear()


def remember_execution_mode():
    st.session_state["demo-preferred-execution"] = st.session_state["demo-execution-mode"]


def remember_monitor_preference():
    st.session_state["demo-monitor-preference"] = st.session_state["demo-monitor"]


def demo_settings(demo, workflow):
    mode, monitor = RECORDED, False
    with st.sidebar.expander("Demo Settings"):
        st.caption("Included sample documents are synthetic. Payment activity is simulated.")
        if workflow == AFTER:
            preference = st.session_state.get("demo-preferred-execution", RECORDED)
            mode = st.radio("Execution mode", [RECORDED, LIVE], index=[RECORDED, LIVE].index(preference),
                            format_func=str.title, key="demo-execution-mode", on_change=remember_execution_mode)
        if mode == LIVE:
            monitor = st.checkbox("Show Demo Execution Monitor", key="demo-monitor",
                                  value=st.session_state.get("demo-monitor-preference", False),
                                  on_change=remember_monitor_preference)
        st.button("Reset demo", on_click=reset_demo, args=(demo,), disabled=bool(demo.running_cases()),
                  help="Reset is available after active verifications finish.")
    return mode, monitor


def set_panel_open(open_panel):
    st.session_state["demo-panel-open"] = open_panel


def select_monitor_case(case, enabled):
    st.session_state["demo-monitor-case"] = case.id
    set_panel_open(enabled)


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
        ("Verification processing time", "Manual review", duration(after.verification_seconds)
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
        if case.run and case.reviewer_decided is None:
            return duration(case.verification_seconds)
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
        return decision_text(case.run["reason"])
    return "Inspect the document and complete the checklist"


def poll_executions(demo):
    updated = set()
    finished = False
    for case in demo.running_cases():
        event_count = len(case.events)
        finished |= poll_live(case)
        if len(case.events) != event_count:
            updated.add(case.id)
    return finished, updated


def watch_executions(demo, *, monitor_case=None, risk_case=None):
    @st.fragment(run_every=.5 if demo.running_cases() else None)
    def refresh():
        finished, updated = poll_executions(demo)
        if finished or (risk_case and risk_case.id in updated):
            st.rerun()
        if monitor_case:
            execution_monitor(monitor_case)

    refresh()


def main():
    st.set_page_config(page_title="CedarPay · Verification demo", layout="wide", initial_sidebar_state="expanded")
    st.html(STYLE)
    demo = st.session_state.setdefault("demo-session", DemoSession())
    # Settle queued updates before the dashboard reads case state on a full run.
    poll_executions(demo)
    perspective, workflow, scenario = controls()
    execution, monitor = demo_settings(demo, workflow)
    monitored_id = st.session_state.get("demo-monitor-case")
    monitored = next((case for cases in demo.cases.values() for case in cases
                      if case.id == monitored_id and case.execution == LIVE), None)
    panel_open = monitor and monitored is not None and st.session_state.get("demo-panel-open", False)
    case = demo.latest(scenario, workflow)
    profile = case.intake.profile if case else demo.draft(scenario).profile
    page = sidebar(perspective, profile, demo)
    risk_case = case if perspective == RISK and page == CASE else None

    with st.container(key="demo-execution-layout"):
        product, panel = st.columns([3, 1.15], gap="medium")
        with product:
            if perspective == MERCHANT:
                merchant(demo, scenario, workflow, execution, page, go_home, lambda: set_risk_view(CASE),
                         lambda submitted: select_monitor_case(submitted, monitor))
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
        # Streamlit identifies a timed fragment by its container path.
        # Keep that path in the same column when the presenter hides the panel.
        with panel, st.container(border=panel_open, key="demo-monitor-slot"):
            with st.container(key="demo-monitor-panel" if panel_open else "demo-monitor-hidden"):
                if panel_open:
                    section("Demo Execution Monitor — Presenter Only", f"{monitored.id} · Live Execution")
                    st.button("Collapse monitor", key="monitor-collapse", on_click=set_panel_open, args=(False,))
                else:
                    st.html('<span hidden></span>')
            watch_executions(demo, monitor_case=monitored if panel_open else None, risk_case=risk_case)
        if monitor and monitored is not None and not panel_open:
            st.button("Execution monitor", key="monitor-reopen", on_click=set_panel_open, args=(True,))


if __name__ == "__main__":
    main()
