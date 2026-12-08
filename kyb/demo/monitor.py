"""Presenter-only timeline backed by the active case and its execution receipt."""

import streamlit as st

from kyb.demo.evidence import output, skip_reason, stage_status
from kyb.demo.execution import STAGE_TITLES, stages_for
from kyb.demo.state import duration
from kyb.demo.ui import STATUSES, chip, e, title_case
from kyb.display_text import agent_display_text, decision_text

MONITORED_STAGES = ("extraction", "cedar_guard", "address_verification", "validation", "decision")
TERMINAL = {"Completed", "Skipped", "Failed", "Unavailable", "Partial result", "Not reached"}


def monitor_stage_status(case, stage, stages):
    if (case.run and case.run["actual"] == "error" and stage not in stages
            and not any(event["stage"] == stage and event["state"] == "skipped" for event in case.events)):
        return "Not reached", "dark"
    return stage_status(case, stage, stages)


def stage_outcome(case, stage, stages, state):
    result = stages.get(stage, {})
    if state == "Skipped":
        return skip_reason(case, stage, stages)
    if result.get("error"):
        return result["error"]
    if state == "Unavailable":
        return "No usable result was returned."
    if state != "Completed":
        return ""
    finding = output(stages, stage)
    if stage == "extraction":
        kind = finding.get("document_kind")
        return f"Document classified · {title_case(kind)}" if kind else "Document fields extracted."
    if stage == "cedar_guard":
        risk = (finding.get("visual_tampering") or {}).get("risk_level")
        return {"HIGH": "Material visual signals flagged.", "LOW": "No material visual signals reported.",
                "UNABLE_TO_ASSESS": "Visual evidence was inconclusive."}.get(risk, "Visual assessment returned.")
    if stage == "address_verification":
        return f"Address evidence · {title_case(finding.get('status'))}"
    if stage == "validation":
        result_code = (result.get("tool_result") or {}).get("outcome")
        return f"Field comparison · {title_case(result_code)}" if result_code else "Field comparison returned."
    return decision_text(finding.get("rationale")) or "Verification decision recorded."


def execution_monitor(case):
    stages = stages_for(case)
    states = {key: monitor_stage_status(case, key, stages) for key in MONITORED_STAGES}
    finished = sum(label in TERMINAL for label, _ in states.values())
    if case.job:
        st.caption(f"Running · Elapsed {duration(case.job.elapsed())}")
    elif case.run:
        overall = "Failed" if case.run["actual"] == "error" else "Finished"
        st.caption(f'{overall} · Elapsed {duration(case.verification_seconds)}')
    st.progress(finished / len(MONITORED_STAGES), text=f"{finished} of {len(MONITORED_STAGES)} stages resolved")

    rows = []
    for key, (label, color) in states.items():
        latency = stages.get(key, {}).get("latency_ms")
        timing = f'<small>{e(duration(latency / 1000))}</small>' if latency is not None else ""
        detail = agent_display_text(stage_outcome(case, key, stages, label))
        kind = "<small>Deterministic policy</small>" if key == "decision" else ""
        rows.append(f'<li class="monitor-stage {color}"><div><strong>{e(STAGE_TITLES[key])}</strong>{kind}'
                    f'{chip(label, color)}{timing}</div>{f"<p>{e(detail)}</p>" if detail else ""}</li>')
    st.html('<ol class="monitor-timeline">' + "".join(rows) + "</ol>")
    if case.run and not case.job:
        label, color = STATUSES[case.run["actual"]]
        st.html(f'<div class="monitor-decision"><strong>Final verification decision</strong>{chip(label, color)}</div>')
