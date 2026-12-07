"""CedarGuard comparison, benchmark coverage, and recorded request evidence."""

from html import escape

import streamlit as st

from kyb.core import ROOT
from kyb.phase1_results import (benchmark_route_and_cost, compare_row, comparison_table, historical_comparison,
                                recorded_outcome, recorded_traces, selected_model_section, sort_configurations)
from kyb.scoring_methodology import render_scoring_methodology


PHASE2_RUNS = ROOT.parent / "runs" / "kyb-phase2"


def receipt_rate(correct, total):
    return f"{correct}/{total} ({correct / total:.0%})" if total else "—"


def guard_tradeoff(configurations, route):
    top = configurations[0]
    selected = next((config for config in configurations if (config["model"], config["reasoning"]) == route), None)
    if selected is None or selected is top:
        return
    groups = []
    for group, metric in (("manipulated", "Manipulation detected"), ("unmanipulated", "Unmanipulated cleared")):
        rows = []
        for config, color in ((top, "#17745d"), (selected, "#57738f")):
            counts = config["accuracy"][group]
            if not counts["documents"]:
                return
            rate = 100 * counts["correct"] / counts["documents"]
            label = escape(f'{config["model"]} · {config["reasoning"]}')
            text = receipt_rate(counts["correct"], counts["documents"])
            rows.append(
                f'<div class="guard-rate-row"><span>{label}</span>'
                f'<span class="guard-rate-track" aria-hidden="true"><span style="width:{rate}%;background:{color}"></span></span>'
                f'<strong>{text}</strong></div>'
            )
        groups.append(f'<div class="guard-rate-group"><strong>{metric}</strong>{"".join(rows)}</div>')
    st.html(
        """<style>
        .guard-rate-chart { max-width: 55rem; font-size: .83rem; line-height: 1.35; }
        .guard-rate-group { margin: .6rem 0 .85rem; }
        .guard-rate-row, .guard-rate-axis { display: grid; grid-template-columns: minmax(6rem, 12rem) 1fr 6rem;
          gap: .55rem; align-items: center; margin-top: .35rem; }
        .guard-rate-track { height: .65rem; border-radius: .2rem; background: #e4ebe8; }
        .guard-rate-track span { display: block; height: 100%; border-radius: inherit; }
        .guard-rate-axis div { display: flex; justify-content: space-between; }
        .guard-rate-axis { font-size: .74rem; }
        </style>
        <div class="guard-rate-chart" role="group" aria-label="Share of receipts in each benchmark class">
        <div>Share of receipts in each benchmark class</div>
        <div class="guard-rate-axis" aria-hidden="true"><span></span>
        <div><span>0%</span><span>50%</span><span>100%</span></div><span></span></div>"""
        + "".join(groups) + "</div>"
    )


def guard_measurements(configurations):
    rows = []
    for config in configurations:
        counts = config["accuracy"]
        detected = counts["manipulated"]
        cleared = counts["unmanipulated"]
        measured = config["measurements"]
        unanswered = detected["documents"] + cleared["documents"] - (
            detected["correct"] + cleared["correct"] + counts["missed_manipulation"] + counts["false_tampering_flags"]
        )
        rows.append({
            "Model": config["model"], "Reasoning effort": config["reasoning"],
            "Manipulations detected": receipt_rate(detected["correct"], detected["documents"]),
            "Manipulations missed (LOW)": receipt_rate(counts["missed_manipulation"], detected["documents"]),
            "Unmanipulated receipts cleared": receipt_rate(cleared["correct"], cleared["documents"]),
            "False positives (HIGH)": receipt_rate(counts["false_tampering_flags"], cleared["documents"]),
            "Inconclusive or unavailable": f'{unanswered}/{detected["documents"] + cleared["documents"]}',
            "P50 (s)": measured.get("p50_seconds"), "P90 (s)": measured.get("p90_seconds"),
            "Estimated US$ per receipt": measured.get("average_cost_usd"),
        })
    st.caption("LOW means the agent found insufficient visual evidence of manipulation. "
               "Each rate uses all receipts in its class, including any inconclusive or unavailable results.")
    st.dataframe(rows, hide_index=True, width="stretch", column_config={
        "P50 (s)": st.column_config.NumberColumn(format="%.2f"),
        "P90 (s)": st.column_config.NumberColumn(format="%.2f"),
        "Estimated US$ per receipt": st.column_config.NumberColumn(format="%.5f"),
    })


def guard_results(report, historical=None, *, route=None, earlier_holdouts=(), retrospective=None):
    report = report or {}
    configurations = sort_configurations(report.get("configurations", []))
    with selected_model_section("CedarGuard — Visual tampering detection", configurations, route):
        comparison_table([compare_row(config["model"], config["reasoning"], config.get("scores", {}), config.get("rank"))
                          for config in configurations],
                         "Equal average of manipulation detection and correct classification of unmanipulated receipts.",
                         route=route)
        if configurations:
            st.write("GPT-6.1 Terra with no reasoning provides a favorable balance of accuracy, speed and cost. "
                     "It correctly classified 45/50 unmanipulated receipts (90%) but detected only 22/50 "
                     "manipulated receipts (44%), so its assessment should supplement existing fraud controls. "
                     "Terra leads the configured GPT-6.2 Sol Medium by 0.03 points. Earlier testing on reserved receipts is summarized below.")
        guard_scoring_methodology(report)
        with st.expander("Underlying Measurements"):
            if configurations:
                guard_tradeoff(configurations, route)
                guard_measurements(configurations)
            else:
                st.caption("No recorded measurements are available.")
        with st.expander("Dataset, Holdout and Limitations"):
            guard_dataset(report, earlier_holdouts)
        with st.expander("Agent Details"):
            guard_evidence(report, configurations)
        recorded_traces(configurations, "guard", report.get("holdout"), report.get("contract"))
        if retrospective or historical:
            with st.expander("Additional Experiments"):
                if retrospective:
                    text_removal_results(retrospective)
                if historical:
                    with st.expander("Earlier fraud and quality comparison"):
                        historical_comparison("fraud_quality", historical)
        if configurations:
            with st.expander("Evaluation Cost and Reproducibility"):
                benchmark_route_and_cost(report, None, None)
                st.write("The original comparison ran up to three receipts across 33 workers. The Astra extension "
                         "processed one receipt at a time across five workers. Latency comparisons across those runs are directional.")
                if budget := report.get("budget"):
                    st.caption(f'Historical comparison expenditure · US${budget["known_estimated_spend_usd"]:.4f} '
                               "in recorded usage for the extension.")
                if conditions := report.get("operating_conditions"):
                    st.markdown("**Recorded execution settings**")
                    st.json(conditions, expanded=False)
                if sensitivity := report.get("ranking_sensitivity"):
                    st.markdown("**Ranking sensitivity to estimated costs**")
                    st.json(sensitivity, expanded=False)
                if ledger := report.get("ledger"):
                    st.markdown("**Cost reconciliation and missing usage receipts**")
                    st.json(ledger, expanded=False)


def guard_dataset(report, earlier_holdouts):
    st.markdown("**Evaluation dataset**")
    st.write("The model comparison used 100 publicly sourced receipt images from the Find it again! (ICDAR 2023) "
             "benchmark, with 50 manipulated and 50 unmanipulated receipts. Volunteers created edits using "
             "text removal, copy-paste within or across receipts, freehand pixel changes, font imitation and other techniques.")
    if source := report.get("dataset", {}).get("source_url"):
        st.markdown(f"[Benchmark and annotation guide]({source})")
    st.markdown("**Holdout results**")
    st.write("Twenty receipts were reserved, with ten in each class. The table shows the configurations tested "
             "live on those same receipts. Terra and Sol were tested during earlier sweeps. The combined ranking has no new holdout run.")
    runs = [*earlier_holdouts, report.get("holdout") or {}]
    rows = []
    for index, run in enumerate(runs):
        if config := run.get("configuration"):
            accuracy = config["accuracy"]
            rows.append({
                "Model": config["model"], "Reasoning effort": config["reasoning"],
                "Run": "Earlier sweep" if index < len(earlier_holdouts) else "Baseline sweep",
                "Manipulations detected": receipt_rate(accuracy["manipulated"]["correct"], accuracy["manipulated"]["documents"]),
                "Unmanipulated receipts cleared": receipt_rate(accuracy["unmanipulated"]["correct"], accuracy["unmanipulated"]["documents"]),
            })
    if rows:
        st.table(rows)
    st.markdown("**Production considerations**")
    st.write("The receipt results establish a baseline for this implementation. The current implementation has not "
             "been tailored to CedarPay’s fraud patterns, historical fraud cases or business registration documents.")
    st.write("Internal fraud data and Risk Operations expertise would inform domain-specific instructions and "
             "detection criteria. Evaluate those refinements on representative documents before deciding whether to fine-tune.")
    st.caption("HIGH requests replacement evidence. LOW continues verification. Inconclusive or unavailable assessments go to human review.")


def text_removal_results(retrospective):
    st.markdown("**Detecting removed document text**")
    st.write("The original benchmark counted a HIGH verdict as a detection even when the model flagged a different edit. "
             "This analysis tested whether saved responses could identify where printed text was erased or masked, using "
             "all 13 annotated removals and all 50 unmanipulated receipts as controls for false alarms.")
    st.write("The broad score uses the full 100-receipt benchmark. The subset verdict score uses the saved HIGH/LOW "
             "decisions on 63 receipts. The evidence score uses correctly localized removals and removal-specific clearances, "
             "with the same latency and cost weights.")
    st.write("Sol High led the narrower evidence ranking at 68.98/100. It flagged 11/13 removal receipts as HIGH "
             "but correctly located only 5/13 removals. That result did not change the broad benchmark recommendation or the application route.")
    rows = sorted(retrospective["configurations"], key=lambda item: item["evidence"]["rank"])
    st.dataframe([{
        "Model": item["model"], "Reasoning effort": item["reasoning"],
        "Broad score": item["broad"]["overall_score"],
        "Subset verdict score": item["verdict"]["scores"]["overall"],
        "Localized removals": f'{item["evidence"]["true_positives"]}/{item["evidence"]["positive_cases"]}',
        "Evidence score": item["evidence"]["scores"]["overall"],
    } for item in rows], hide_index=True, width="stretch")
    st.caption("One analyst compared saved findings with publisher-annotated regions. "
               "This analysis used zero new model calls and measures a narrower task than the full benchmark.")


def guard_evidence(report, configurations):
    with st.expander("Evaluation documents and expected answers"):
        dataset = report.get("dataset", {})
        if dataset.get("cases"):
            st.caption("Expected assessments come from publisher annotations.")
            st.dataframe([{"Document": case["id"], "Split": case.get("split"),
                           "Manipulated": case.get("manipulated"), "Original group": case.get("group", case.get("group_id")),
                           "Source": case.get("source_url", dataset.get("source_url"))} for case in dataset["cases"]],
                         column_config={"Source": st.column_config.LinkColumn()}, hide_index=True, width="stretch")
        else:
            st.caption("Dataset provenance appears with the recorded evaluation.")
    with st.expander("Individual evaluation results and failures"):
        rows = guard_selected_rows(configurations, "cases")
        if rows:
            st.dataframe([{"Document": row["case_id"], "Expected": row.get("expected_risk"), "Observed": row.get("actual_risk"),
                           "Result": recorded_outcome(row), "Error": row.get("error")} for row in rows],
                         hide_index=True, width="stretch")
        if (holdout := report.get("holdout", {})).get("configuration"):
            candidate = holdout["configuration"]
            st.caption(f'Holdout · {candidate["model"]} · {candidate["reasoning"]} reasoning · {holdout["status"]}')
            st.json(candidate.get("accuracy", {}), expanded=False)


def guard_scoring_methodology(report):
    accuracy = """
| Metric | Weight | How it is measured |
| --- | ---: | --- |
| Manipulated detection | ½ | Correct high-risk assessments divided by all manipulated documents. |
| Unmanipulated detection | ½ | Correct low-risk assessments divided by all unmanipulated documents. |

Missing manipulated documents creates fraud risk, while incorrectly flagging legitimate documents creates unnecessary merchant friction. Both outcomes matter when selecting a model.
"""
    concurrency = " Historical pooled results remain provisional." if report.get("retest") else ""
    render_scoring_methodology(accuracy, concurrency=concurrency)


def guard_selected_rows(configurations, purpose):
    available = [config for config in configurations if config.get("rows")]
    if not available:
        st.caption("Recorded cases appear after a live CedarGuard run.")
        return []
    selected = st.selectbox("Configuration", range(len(available)), key=f"guard-{purpose}-model",
                            format_func=lambda index: f'{available[index]["model"]} · {available[index]["reasoning"]}')
    return available[selected]["rows"]
