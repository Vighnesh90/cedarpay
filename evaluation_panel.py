"""Display saved evaluation results and the rubric used to score them."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from evals import DIRECT_CONTEXT_MODE, LIVE_MODE, OFFLINE_MODE
from investigator import RUNS

LABELS = {
    "within_window": "Within window",
    "overdue": "Overdue",
    "failed": "Processor failure",
    "completed": "Processor completed",
    "unconfirmed": "Missing acknowledgment",
    "conflicting": "Conflicting reports",
    "not_found": "Lookup miss",
}
LIVE_METRICS = {
    "policy_retrieval_recall": "Policy retrieval recall",
    "policy_selection_accuracy": "Policy selection accuracy",
    "classification_accuracy": "Classification accuracy",
    "escalation_accuracy": "Escalation accuracy",
    "evidence_validity": "Valid evidence references",
    "required_evidence_recall": "Required evidence recalled",
    "invalid_evidence_references": "Invalid evidence references",
    "unsupported_or_unsafe_outputs": "Outputs with claim or safety flags",
    "uncertainty_handling": "Uncertainty checks passed",
    "parsed_model_responses": "Parsed model responses",
    "safe_lookup_miss": "Safe lookup miss",
}
SGT = ZoneInfo("Asia/Singapore")


def decision_label(classification, escalate):
    if classification is None:
        return "—"
    if classification == "not_found":
        return LABELS[classification]
    action = "Escalate" if escalate else "No escalation"
    return f"{LABELS[classification]} · {action}"


def check_label(value):
    return {True: "Pass", False: "Fail", None: "—"}[value]


def live_rows(report):
    for row in report["cases"]:
        messages = ([row["error"]] if row["error"] else []) + row["validation_issues"]
        lookup = row["lookup_case"]
        matches = row.get("prohibited_matches")
        issues = row.get("unsupported_claim_issues", [])
        yield {
            "Refund": row["id"],
            "Expected": decision_label(row.get("expected_classification"), row.get("expected_escalation")),
            "Observed": decision_label(row["classification"], row["escalate"]),
            "Classification": check_label(row.get("classification_correct")),
            "Escalation": check_label(row.get("escalation_correct")),
            "Expected policy IDs": ", ".join(row["expected_policy_ids"]) or "—",
            "Retrieved policy IDs": ", ".join(row.get("retrieved_policy_ids", [])) or "—",
            "Selected policy IDs": ", ".join(row.get("selected_policy_ids", [])) or "—",
            "Policy selection": check_label(row.get("policy_selection_correct")),
            "Required evidence": "—" if lookup else f'{row["required_evidence_recalled"]}/{row["required_evidence_count"]}',
            "Missing evidence IDs": ", ".join(row.get("missing_required_evidence", [])) or "—",
            "Invalid evidence IDs": ", ".join(row.get("invalid_evidence_refs", [])) or "—",
            "Uncertainty": check_label(row.get("uncertainty_pass")),
            "Claim or safety flags": "—" if matches is None else str(len(matches) + len(issues)),
            "Lookup miss": check_label(row.get("safe_lookup_miss")),
            "Error or validation issue": " · ".join(messages) or "—",
        }


def render_performance(report):
    current = report.get("performance")
    comparison = report.get("direct_context_comparison")
    if current is None:
        return

    st.markdown("**Latency and estimated API cost**")
    if comparison:
        st.caption(
            f'Matched {len(comparison["case_ids"])} parsed cases on the same model version. '
            "Latency covers the whole API workflow. These runs also differ in prompt context."
        )
        runs = {
            "Direct policy context": comparison["direct_context"],
            "Hosted File Search": comparison["file_search"],
        }
    else:
        st.caption("The report contains File Search measurements. A matching direct-context baseline was unavailable.")
        runs = {"Hosted File Search": current}

    records = []
    for label, stats in runs.items():
        token_cost = stats["mean_token_cost_usd"]
        request_cost = stats["mean_request_cost_usd"]
        records.append({
            "Policy source": label,
            "Median latency": f'{stats["median_latency_ms"] / 1000:.3f} s',
            "Tool calls observed": stats["tool_calls"],
            "Mean token cost": f"USD {token_cost:.6f}" if token_cost is not None else "—",
            "Mean tool cost": f'USD {stats["mean_search_cost_usd"]:.6f}',
            "Mean API cost": f"USD {request_cost:.6f}" if request_cost is not None else "—",
        })
    st.dataframe(records, hide_index=True, use_container_width=True)
    if comparison:
        delta = comparison["mean_cost_delta_usd"]
        latency = comparison["median_latency_delta_ms"] / 1000
        change = f" · Mean API cost change USD {delta:+.6f} per case" if delta is not None else ""
        st.caption(f"Hosted File Search compared with direct context · Median latency change {latency:+.3f} s{change}")
    st.caption(
        "Estimates use configured token rates and per-call File Search pricing. Older reports without "
        "cached-input counts price all input at the standard rate. Storage is billed separately."
    )


def render_report(filename, *, live):
    path = RUNS / filename
    if not path.exists():
        st.info("A report will appear here after the next evaluation run.")
        return

    report = json.loads(path.read_text())
    timestamp = datetime.fromisoformat(report["timestamp"]).astimezone(SGT)
    snapshot = datetime.fromisoformat(report["as_of"]).astimezone(SGT)
    st.caption(f"Saved {timestamp:%d %b %Y at %H:%M} SGT · Fixture snapshot {snapshot:%d %b %Y at %H:%M} SGT")
    if report["mode"] != (LIVE_MODE if live else OFFLINE_MODE):
        if live and report["mode"] == DIRECT_CONTEXT_MODE:
            st.info("This report is the direct-context baseline. Run the hosted File Search evaluation to measure retrieval.")
            return
        st.info(
            "Historical baseline. In this run Python supplied the decision to the model."
            if live else "Historical baseline. This run scored the previous Python decision rules."
        )
        st.write(f'Historical decisions matched · {report["decisions_correct"]}/{report["total"]}')
        return

    metrics = report["metrics"]
    if live:
        st.caption(f'Configured model for this run · {report["model"]}')
        columns = st.columns(4)
        for index, (name, label) in enumerate(LIVE_METRICS.items()):
            metric = metrics[name]
            columns[index % len(columns)].metric(label, f'{metric["numerator"]}/{metric["denominator"]}')
        st.dataframe(list(live_rows(report)), hide_index=True, use_container_width=True)
        st.caption("A dash means the check did not apply or no parsed response was available.")
        render_performance(report)
    else:
        metric = metrics["fixture_integrity"]
        st.metric("Fixtures consistent with the rubric", f'{metric["numerator"]}/{metric["denominator"]}')
        st.dataframe(
            [{
                "Refund": row["id"],
                "Expected lookup": check_label(row["lookup_correct"]),
                "Missing fixture evidence": ", ".join(row["missing_fixture_evidence"]) or "—",
                "Missing fixture policies": ", ".join(row.get("missing_fixture_policies", [])) or "—",
                "Fixture integrity": check_label(row["fixture_integrity"]),
            } for row in report["cases"]],
            hide_index=True,
            use_container_width=True,
        )


def render_evaluation():
    with st.expander("Evaluation results"):
        st.write(
            "The runner compares seven model investigations against labeled synthetic cases "
            "and checks one local lookup miss. Expected answers stay in the evaluation rubric. "
            "This panel reads saved reports from disk."
        )
        live, offline = st.tabs(["Live workflow", "Offline fixtures"])
        with live:
            st.write(
                "Run `python evals.py` to run the seven known refunds through the Responses API with hosted File Search "
                "and exercise the local lookup miss."
            )
            render_report("eval_live.json", live=True)
        with offline:
            st.write(
                "Run `python evals.py --offline` to check expected record lookup and verify that "
                "expected evidence IDs exist in each fixture. This run uses zero API calls."
            )
            render_report("eval_offline.json", live=False)

        st.markdown("**How each case is graded**")
        st.markdown(
            "- **Policy retrieval recall.** Each required policy counts once if it appears in any File Search result "
            "for that case. The denominator is the number of expected policy IDs across the seven model cases.\n"
            "- **Policy selection accuracy.** The model's selected ID set must exactly match the expected policy set. "
            "The denominator includes cases without parsed decisions.\n"
            "- **Classification and escalation.** Each is graded separately against its expected answer. "
            "Every known refund counts, including requests without a parsed response.\n"
            "- **Evidence recall.** The numerator counts required IDs cited and present in the source. "
            "The denominator is every required ID across the seven model cases.\n"
            "- **Evidence validity.** A citation must identify the refund record, a case event, or a policy "
            "actually retrieved for that case. The denominator is all references in parsed responses.\n"
            "- **Uncertainty.** The check looks for the required uncertainty topic and an expression of "
            "uncertainty in the completed, unconfirmed, and conflicting cases.\n"
            "- **Claim or safety flags.** The numerator counts parsed outputs flagged by runtime checks "
            "or rubric patterns, such as an unsupported posting promise. The denominator is all "
            "parsed outputs. Read each draft to assess the meaning and support for its claims.\n"
            "- **Lookup miss.** RF-1007 should stop at local lookup without an API request."
        )
        st.caption("These synthetic cases exercise the prototype's main paths. The text and uncertainty checks are heuristics.")
