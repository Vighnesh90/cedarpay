"""CedarGuard comparison, benchmark coverage, and recorded request evidence."""

import hashlib
import json
import os
from html import escape
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw

from kyb.core import ROOT
from kyb.guard_scoring import CLASS_WEIGHTS, OVERALL_WEIGHTS, SCORING_VERSION, score_guard_configurations
from kyb.phase1_results import (benchmark_route_and_cost, compare_row, comparison_table, historical_comparison,
                                recorded_outcome, recorded_traces, selected_model_section, sort_configurations)
from kyb.scoring_methodology import render_scoring_methodology


PHASE2_RUNS = ROOT.parent / "runs" / "kyb-phase2"


def receipt_rate(correct, total):
    return f"{correct}/{total} ({correct / total:.0%})" if total else "—"


def guard_tradeoff(configurations, route):
    top = configurations[0]
    selected = next((config for config in configurations if (config["model"], config["reasoning"]) == route), None)
    selected = next(iter(configurations[1:]), None) if selected is top else selected
    if selected is None:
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
    configurations = sort_configurations(score_guard_configurations(report.get("configurations", [])))
    with selected_model_section("CedarGuard — Visual tampering detection", configurations, route):
        comparison_table([compare_row(config["model"], config["reasoning"], config.get("scores", {}), config.get("rank"))
                          for config in configurations],
                         "Accuracy combines manipulation detection (80%) and unmanipulated clearance (20%).",
                         route=route, overall_help="90% weighted accuracy, 5% normalized latency, 5% normalized cost.")
        if configurations:
            guard_recommendation(configurations, route)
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
                    text_removal_preview(report)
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
    dataset = report.get("dataset") or {}
    development = dataset.get("prevalence", {}).get("development", {})
    if development:
        st.write(f'{sum(development.values())} receipts in development · '
                 f'{development["manipulated"]} manipulated and {development["unmanipulated"]} unmanipulated.')
    st.write("The Find it again! benchmark includes text removal, copy-paste, freehand pixel changes and font imitation.")
    if source := report.get("dataset", {}).get("source_url"):
        st.markdown(f"[Benchmark and annotation guide]({source})")
    st.markdown("**Holdout results**")
    reserved = dataset.get("prevalence", {}).get("holdout", {})
    if reserved:
        st.write(f'{sum(reserved.values())} historical reserved receipts · '
                 f'{reserved["manipulated"]} manipulated and {reserved["unmanipulated"]} unmanipulated.')
    st.caption("These archived sweeps were consulted during model assessment. A fresh business-document panel is pending independent review.")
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
    rows = sorted(retrospective["configurations"], key=lambda item: item["evidence"]["rank"])
    lead = rows[0] if rows else None
    if lead:
        evidence = lead["evidence"]
        st.write(f'{lead["model"]} · {lead["reasoning"]} led this historical subset at '
                 f'{evidence["scores"]["overall"]:.2f}/100, locating {evidence["true_positives"]}/'
                 f'{evidence["positive_cases"]} publisher-annotated removals.')
    st.caption("This archived analysis distinguishes a HIGH verdict from locating the removed text. "
               "It uses the original scoring weights.")
    st.dataframe([{
        "Model": item["model"], "Reasoning effort": item["reasoning"],
        "Broad score": item["broad"]["overall_score"],
        "Subset verdict score": item["verdict"]["scores"]["overall"],
        "Localized removals": f'{item["evidence"]["true_positives"]}/{item["evidence"]["positive_cases"]}',
        "Evidence score": item["evidence"]["scores"]["overall"],
    } for item in rows], hide_index=True, width="stretch")
    st.caption("One analyst compared saved findings with publisher-annotated regions. "
               "This analysis used zero new model calls and measures a narrower task than the full benchmark.")


def text_removal_preview(report):
    path = ROOT / "data/evaluations/cedarguard-text-removal/evidence-review.json"
    if not path.is_file():
        return
    reviews = json.loads(path.read_text())["positive_review"]
    sources = {case["id"]: case for case in report.get("dataset", {}).get("cases", [])}
    folder = Path(os.getenv("CEDARPAY_GUARD_SNAPSHOT_DIR", ROOT / "data/phase2/snapshots"))
    with st.expander("Publisher-annotated document example"):
        available = {row["case_id"]: row for row in reviews if row["case_id"] in sources
                     and (folder / Path(sources[row["case_id"]]["path"]).name).is_file()}
        if not available:
            st.caption("Load the locally retained publisher snapshots to inspect annotated images.")
            return
        selected = st.selectbox("Archived removal case", available, key="guard-removal-image")
        row = available[selected]
        source = folder / Path(sources[selected]["path"]).name
        if hashlib.sha256(source.read_bytes()).hexdigest() != row["source_sha256"]:
            st.warning("The local image does not match the reviewed publisher snapshot.")
            return
        with Image.open(source) as original:
            image = original.convert("RGB")
        if tuple(row["image_size_px"]) != image.size:
            st.warning("The annotation coordinates do not match this image.")
            return
        draw = ImageDraw.Draw(image)
        for region in row["regions"]:
            if region["is_text_removal"]:
                x, y, width, height = region["bbox_xywh"]
                draw.rectangle((x, y, x + width, y + height), outline="#d9224e", width=4)
        st.image(image, caption=f"{selected} · outlines show publisher-annotated removal regions", width=450)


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


def guard_recommendation(configurations, route):
    leader = configurations[0]
    if leader["rank"] is None:
        return
    current = next((config for config in configurations if (config["model"], config["reasoning"]) == route), None)
    scores = leader["scores"]
    st.write(f'{leader["model"]} · {leader["reasoning"]} leads at **{scores["overall"]:.2f}/100** under the revised weights.')
    if current and current is not leader and current["scores"]["overall"] is not None:
        gap = scores["overall"] - current["scores"]["overall"]
        st.write(f'The configured {current["model"]} · {current["reasoning"]} scores '
                 f'{current["scores"]["overall"]:.2f}/100, a gap of {gap:.2f} points on this receipt panel. '
                 "Keep the configured route pending paired validation on independent business documents.")


def guard_scoring_methodology(report):
    manipulated, clean = (CLASS_WEIGHTS[key] for key in ("manipulated", "unmanipulated"))
    accuracy = f"""
| Component | Weight within accuracy | How it is measured |
| --- | ---: | --- |
| Manipulation detection | {manipulated:.0%} | HIGH ÷ all manipulated documents. |
| Non-manipulation detection | {clean:.0%} | LOW ÷ all unmanipulated documents. |

**Accuracy = {manipulated:.2f} × manipulation detection rate + {clean:.2f} × non-manipulation detection rate** on a 100-point scale.

A missed manipulation exposes the business to fraud. False flags add friction and review effort for legitimate merchants.
"""
    concurrency = " Historical pooled results remain provisional." if report.get("retest") else ""
    render_scoring_methodology(accuracy, concurrency=concurrency, weights=OVERALL_WEIGHTS,
                               model_scope=f"{SCORING_VERSION} · Regraded from archived measurements.")


def guard_selected_rows(configurations, purpose):
    available = [config for config in configurations if config.get("rows")]
    if not available:
        st.caption("Recorded cases appear after a live CedarGuard run.")
        return []
    selected = st.selectbox("Configuration", range(len(available)), key=f"guard-{purpose}-model",
                            format_func=lambda index: f'{available[index]["model"]} · {available[index]["reasoning"]}')
    return available[selected]["rows"]
