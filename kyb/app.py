"""CedarPay KYB merchant onboarding, reviewer workspace, evaluation and impact."""
import hashlib
import json
import os
from datetime import date, datetime
from statistics import median
from zoneinfo import ZoneInfo

import streamlit as st

from kyb.agent_matrix import OUTPUT_DIRECTORY as MATRIX_RUNS
from kyb.agents import (BASELINE_MODEL, BASELINE_REASONING, MODEL_STAGES, STAGES, cedarmatch_contract,
                        investigate, redact, routing_settings, settings)
from kyb.cedarmatch import HYBRID_CONTRACT
from kyb.core import (DECISION_ENGINE, OUTCOMES, ROOT, apply_result, ingest, integrity_replacement_required, mask, new_case, read_json,
                      record_event, review_case, reverse_corrections, valid_evidence)
from kyb.demo_replay import recorded_result, validation_replay_cases
from kyb.display_text import decision_text, integrity_text
from kyb.evaluate import RUNS, current_golden, route_invocations, run, save, workflow_counts, workflow_fingerprint
from kyb.eval_shared import RETRY_POLICY, percentile
from kyb.impact import impact
from kyb.manual_review import manual_review
from kyb.merchant_dashboard import merchant_dashboard
from kyb.phase1_results import (compare_row, comparison_table, historical_agent_results, phase1_results,
                                recorded_traces, reliability_cells, reliability_columns, result_section,
                                selected_model_section, sort_configurations)
from kyb.phase2_results import guard_results
from kyb.policy_replay import replay_workflow_receipts
from kyb.submission_results import load_report, locate_report, reconciled_report
from kyb.scoring_methodology import render_scoring_methodology
from kyb.submission_validation import PANEL, PUBLIC_REFERENCE_CASE, load_panel, panel_manifest

POLICY = read_json("policies")
PROFILES = {p["account_id"]: p for p in read_json("profiles")}
ARCHIVED_EVALUATIONS = ROOT / "data" / "evaluations"
REPOSITORY_FILES = "https://github.com/Vighnesh90/cedarpay/blob/codex/kyb-submission/kyb/data"
HISTORICAL_GOLD = f"{REPOSITORY_FILES}/golden.json"
PANEL_GOLD = f"{REPOSITORY_FILES}/evaluations/submission-validation-v2/golden.json"
STAGE_NAMES = {
    "extraction": "CedarLens — Extraction, classification and translation",
    "identification": "Document eligibility",
    "cedar_guard": "CedarGuard — Visual tampering detection",
    "fraud_quality": "Fraud and quality check",
    "address_verification": "CedarLocate — Independent address verification",
    "validation": "CedarMatch — Merchant information validation",
    "decision": DECISION_ENGINE,
    "classification": "Classification",
    "quality": "Document quality",
    "integrity": "Integrity assessment",
    "matching": "Information matching",
}
VALIDATION_CASES = {case["id"]: case for case in panel_manifest()["cases"]}
DEMO_PROFILES = {**PROFILES, **{rid: record["profile"] for rid, record in VALIDATION_CASES.items()
                              if rid != PUBLIC_REFERENCE_CASE}}
SCENARIOS = {
    "Check a matching document": ("CP-V201", "A complete fictional registration with four matching fields."),
    "Translate a Spanish document": ("CP-V202", "Review the original Spanish evidence and its English translation."),
    "Reconcile a reordered address": ("CP-V203", "Both addresses contain the same details in a different order."),
    "Look up a missing address": ("CP-V205", "Try independent research for a fictional merchant with no corroborated address."),
    "Inspect a suspicious registration": ("CP-V206", "The registration number has a visual alteration."),
    "Check an expired document": ("CP-V207", "Review the labeled expiry on otherwise complete evidence."),
    "Recorded smoke · Northstar Goods": ("CP-K102", "Original receipt: the issuer’s jurisdiction could not be corroborated."),
    "Recorded smoke · Mar Azul Imports": ("CP-K103", "Original receipt: the visual check triggered review of Spanish evidence."),
    "Recorded smoke · Opal Bike Works": ("CP-K126", "Original receipt: CedarGuard flagged possible alteration."),
}
REPLAY_CASES = {"CP-K102", "CP-K103", "CP-K126"}
WORKFLOW_MODES = ("Before AI", "After AI")
BUSINESS_FIELDS = {
    "legal_name": "Legal business name",
    "registration_number": "Registration number",
    "address": "Registered business address",
    "expiry_date": "Document expiry date",
}
SOURCE_FIELDS = {**BUSINESS_FIELDS, "issue_date": "Document issue date", "issuing_authority": "Issuing authority"}

CSS = """
<style>
:root {--cedar-ink:#17382f;--cedar-green:#156d52;--cedar-muted:#526860;}
[data-testid="stSidebar"] {border-right:1px solid #e2ebe7;}
[data-testid="stSidebar"] [data-testid="stMarkdown"] p {color:var(--cedar-muted);}
[data-testid="stAppDeployButton"] {display:none;}
[data-testid="stMainBlockContainer"] {padding-top:2rem;max-width:1350px;}
h1,h2,h3 {letter-spacing:-.035em;color:var(--cedar-ink);}
[data-testid="stMetric"] {background:#f0f7f3;border:1px solid #e1ebe5;padding:.75rem 1rem;border-radius:10px;}
[data-testid="stMetricValue"] {font-size:1.3rem;letter-spacing:-.035em;white-space:normal;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px;}
[data-testid="stSidebar"] h2 {font-weight:800}
[data-testid="stText"] {white-space:pre-wrap;overflow-wrap:anywhere}

.st-key-cedar-steps {background:#edf4ef;}
.cedar-completed {display:flex;align-items:center;gap:.55rem;margin:.4rem 0;color:#4e645b;font-size:.85rem;}
.cedar-completed span {display:grid;place-items:center;width:1.42rem;height:1.42rem;
    border-radius:50%;background:#dcebe1;color:#246047;}
.cedar-completed .sr-only {position:absolute;width:1px;height:1px;padding:0;overflow:hidden;clip-path:inset(50%);}
.st-key-cedar-steps button {justify-content:flex-start;text-align:left;font-size:.86rem;}
.st-key-cedar-business-summary {background:#fbfcf9;}
@media(max-width:650px) {
    [data-testid="stMainBlockContainer"] {padding-top:2.75rem}
    [data-testid="stMetricValue"] {font-size:1.05rem}
}
</style>
"""


def documents_path(profile):
    directory = PANEL if profile["account_id"] in VALIDATION_CASES else ROOT / "data"
    return directory / "documents" / profile["file"]


def money(amount):
    return "Unpriced" if amount is None else f"US${amount:.5f}"


def saved_reports():
    reports = []
    local_paths = sorted([*RUNS.glob("*.json"), *RUNS.glob("*/submission-validation-v2.json")])
    archived_paths = sorted(ARCHIVED_EVALUATIONS.glob("registry-layout-*.json"))
    archived_paths.extend(sorted((ARCHIVED_EVALUATIONS / "submission-smoke").glob("*.json")))
    archived_paths.extend(sorted(PANEL.glob("live-*.json")))
    seen = set()
    for path in [*local_paths, *archived_paths]:
        try:
            report = json.loads(path.read_text())
            identity = (report["timestamp"], report.get("corpus_sha256"),
                        tuple(sorted(report["models"].items())), tuple(sorted(report.get("reasoning", {}).items())))
        except (KeyError, ValueError, OSError):
            continue
        if identity not in seen:
            reports.append(report)
            seen.add(identity)
    return sorted(reports, key=lambda report: report["timestamp"], reverse=True)


def document_digests():
    return {rid: hashlib.sha256(documents_path(profile).read_bytes()).hexdigest()
            for rid, profile in {**PROFILES, **{rid: case["profile"] for rid, case in VALIDATION_CASES.items()}}.items()}


def report_matches_documents(report, digests):
    recorded = report.get("document_sha256") or {
        row["id"]: row.get("document_sha256") for row in report.get("rows", ())
    }
    return bool(recorded) and all(digest and digests.get(rid) == digest for rid, digest in recorded.items())


def outcome_label(outcome):
    return OUTCOMES.get(outcome, outcome)


def open_review(rid, mode):
    st.session_state["workspace"] = "Risk Operations"
    st.session_state["risk_workflow"] = mode
    st.session_state["risk-workflow"] = mode
    st.session_state[f"review-case-{mode}"] = rid


def merchant_status(case, mode):
    outcome = case["outcome"]
    result = case["decision"]
    if case.get("replay"):
        st.info(f'Historical decision · {outcome_label(result["outcome"])}. Payments stay disabled in this replay.')
        show_current_policy(result)
    elif outcome in {"verified", "human_verified"}:
        st.success("Your business is verified.")
    elif mode == "Before AI" and outcome == "pending":
        st.info("Risk Operations will review your application and document.")
    elif outcome == "error":
        st.error("Verification is temporarily unavailable. Risk Operations can review your submission.")
    elif outcome in {"resubmit", "more_evidence"}:
        message = (result["reason"] if result and outcome == result["outcome"]
                   else "Risk Operations requested a replacement document.")
        st.warning(decision_text(message))
    elif outcome == "rejected":
        st.error("This verification could not be completed under the current policy. Contact Risk Operations for next steps.")
    else:
        st.info("Risk Operations will review the evidence. You can check this page for the decision.")


VERIFY_BUSINESS = "Verify business"
REVIEW_AND_ACTIVATE = "Review & activate"
DASHBOARD_HOME = "Dashboard home"


def onboarding_rail(step, pages, account):
    with st.container(border=True, key="cedar-steps"):
        st.markdown("**Account setup**")
        st.html('<p class="cedar-completed"><span aria-hidden="true">✓</span>Business details'
                '<span class="sr-only">Completed</span></p>')
        for title in (VERIFY_BUSINESS, REVIEW_AND_ACTIVATE):
            active = title == step
            if st.button(title, key=f"cedar-progress-{title}", width="stretch",
                         type="primary" if active else "secondary",
                         help="Current step" if active else None):
                pages[account] = title
                st.rerun()


def business_summary(current, edit_key=None):
    with st.container(border=True, key="cedar-business-summary"):
        st.markdown("**Business details**")
        if any(not current.get(field) for field in BUSINESS_FIELDS):
            st.warning("Required information is missing")
        for field, label in BUSINESS_FIELDS.items():
            if current.get(field):
                st.caption(label)
                st.text(current[field])
        if edit_key is not None:
            with st.popover("Edit business details", width="stretch"):
                with st.form(f"business-{edit_key}"):
                    values = {
                        field: st.text_input(
                            label, current.get(field, ""), max_chars=240,
                            help="Use YYYY-MM-DD." if field == "expiry_date" else None,
                        ).strip()
                        for field, label in BUSINESS_FIELDS.items()
                    }
                    if st.form_submit_button("Save business details", type="primary"):
                        if not all(values.values()):
                            st.error("Enter all four business details.")
                            return
                        try:
                            values["expiry_date"] = date.fromisoformat(values["expiry_date"]).isoformat()
                        except ValueError:
                            st.error("Enter the expiry date in YYYY-MM-DD format.")
                            return
                        st.session_state.setdefault("business_drafts", {})[edit_key] = values
                        st.rerun()


def submit_evidence(profile, case, rid, mode, pages, *, replay):
    st.subheader("Verify your business")
    st.markdown(f'**{profile["requirement"]}**')
    if case and (case.get("replay") or case["outcome"] not in {"resubmit", "more_evidence"}):
        st.success("Document submitted")
        if st.button("View verification status", type="primary"):
            pages[(rid, mode)] = REVIEW_AND_ACTIVATE
            st.rerun()
        return
    st.write("Use a current document that shows your legal business name, registration number, "
             "registered address, and expiry date.")
    st.caption("PDF, PNG or JPEG, up to 12 MB.")
    uploaded = st.file_uploader("Document", type=["pdf", "png", "jpg", "jpeg"], key=f"upload-{rid}-{mode}")
    other_mode = WORKFLOW_MODES[0] if mode == WORKFLOW_MODES[1] else WORKFLOW_MODES[1]
    other_case = st.session_state.cases.get((rid, other_mode))
    if replay:
        st.caption("Replay uses the exact original submission and saved provider receipts. No API request is made.")
    first, second = st.columns(2)
    submit_upload = first.button("Submit uploaded document", disabled=uploaded is None, type="primary")
    submit_seed = second.button("Submit included sample", key=f"sample-{rid}-{mode}")
    submit_same = False
    if other_case:
        submit_same = st.button("Submit same application and document", key=f"same-{rid}-{mode}")
        st.caption(f"Copies the original submission from {other_mode}, including any application edits.")
    if not (submit_upload or submit_seed or submit_same):
        return
    try:
        if submit_same:
            profile = other_case["submitted_profile"]
            doc = other_case["document"]
        elif submit_upload:
            doc = ingest(uploaded.name, uploaded.getvalue())
        else:
            doc = ingest(profile["file"], documents_path(profile).read_bytes())
    except (ValueError, OSError) as exc:
        st.error(str(exc))
        return
    submitted = new_case(profile, doc)
    submitted["submitted_profile"] = profile.copy()
    submitted["history"][-1]["action"] += f" · {doc.name}"
    if replay:
        result = recorded_result(profile, doc, DEMO_PROFILES[rid])
        if result is None:
            st.warning("Replay requires the exact original application values and document. Use Live AI for a changed submission.")
            return
        current = result["replay_policy"]["outcome"]
        effective = result["outcome"] if current == "verified" else current
        submitted.update(decision=result, outcome=effective, replay=True)
        record_event(submitted, "Recorded replay", result["reason"])
    elif mode == "After AI":
        with st.status("Analyzing the submitted evidence", expanded=True) as status:
            slots = {name: st.empty() for name in STAGES}

            def show_finding(name, item, skip_reason=None):
                with slots[name].container():
                    if item is None:
                        st.caption(f"{STAGE_NAMES[name]} · Skipped. {skip_reason}")
                    else:
                        with st.expander(finding_headline(name, item), expanded=True):
                            stage_display(name, item)

            result = investigate(doc, submitted["profile"], POLICY, on_finding=show_finding)
            apply_result(submitted, result, POLICY)
            status.update(label=outcome_label(result["outcome"]),
                          state="error" if result["outcome"] == "error" else "complete")
    st.session_state.cases[(rid, mode)] = submitted
    pages[(rid, mode)] = REVIEW_AND_ACTIVATE
    st.session_state["risk_workflow"] = mode
    st.session_state["risk-workflow"] = mode
    st.session_state[f"review-case-{mode}"] = rid
    st.rerun()


def activation_review(case, rid, mode, pages):
    def go_home():
        pages[(rid, mode)] = DASHBOARD_HOME

    st.subheader("Review and activate")
    if case:
        result = case["decision"]
        if case.get("replay"):
            st.caption(f"Recorded replay · {recorded_time(result['recorded_at']):%d %b %Y} SGT · {result['replay_source']}")
            shown_key = f"replay-steps-{rid}"

            def reveal_next():
                st.session_state[shown_key] = st.session_state.get(shown_key, 0) + 1

            shown = st.session_state.get(shown_key, 0)
            if shown < len(STAGES):
                st.button("Show next recorded finding", key=f"next-replay-{rid}", on_click=reveal_next)
            if shown:
                investigation_timeline(result, count=shown)
            if shown == len(STAGES):
                merchant_status(case, mode)
        else:
            merchant_status(case, mode)
            if case["outcome"] in {"resubmit", "more_evidence"}:
                st.button("Replace evidence", on_click=pages.__setitem__, args=((rid, mode), VERIFY_BUSINESS))
            if result:
                with st.expander("Investigation timeline", expanded=True):
                    investigation_timeline(result)
        st.button("View in Risk Operations", on_click=open_review, args=(rid, mode))
    else:
        st.info("Submit a business document to start verification.")
    st.button("Go to home", type="primary", on_click=go_home)
    if not case and st.button("Submit a document"):
        pages[(rid, mode)] = VERIFY_BUSINESS
        st.rerun()


def dashboard_home(profile, case, enabled, pages, account):
    def show_setup():
        pages[account] = REVIEW_AND_ACTIVATE if case else VERIFY_BUSINESS

    merchant_dashboard(profile, case, account[1], enabled, show_setup)


def merchant():
    header = st.container()
    pages = st.session_state.setdefault("onboarding_pages", {})
    was_dashboard = pages.get(st.session_state.get("merchant_account")) == DASHBOARD_HOME
    with st.expander("Demo settings", expanded=not was_dashboard):
        st.caption("Use sample evidence in this workspace. Included documents are synthetic and payment activity is simulated.")
        toggle, selection = st.columns([1, 1.25])
        preferred = st.session_state.get("merchant_workflow", "After AI")
        mode = toggle.radio("Verification workflow", WORKFLOW_MODES, horizontal=True,
                            key="workflow", index=WORKFLOW_MODES.index(preferred))
        st.session_state["merchant_workflow"] = mode
        options = list(SCENARIOS)
        preferred_case = st.session_state.get("selected_demo_case", options[0])
        label = selection.selectbox("Use case", options, index=options.index(preferred_case), key="demo-scenario")
        st.session_state["selected_demo_case"] = label
        rid, description = SCENARIOS[label]
        selection.caption(description)
        replay = False
        if mode == "After AI" and (rid in REPLAY_CASES or rid in validation_replay_cases()):
            replay = toggle.radio("Investigation source", ["Recorded replay", "Live AI"], horizontal=True,
                                  key=f"investigation-{rid}", disabled=(rid, mode) in st.session_state.cases) == "Recorded replay"
    profile = DEMO_PROFILES[rid]
    account = rid, mode
    st.session_state["merchant_account"] = account
    case = st.session_state.cases.get(account)
    default = REVIEW_AND_ACTIVATE if case else VERIFY_BUSINESS
    step = pages.get(account, default)
    current = case["profile"] if case else {**profile, **st.session_state.get("business_drafts", {}).get(account, {})}
    outcome = case["outcome"] if case else "pending"
    enabled = outcome in {"verified", "human_verified"} and not case.get("replay")
    with header:
        st.title("Home" if step == DASHBOARD_HOME else "Accept payments", anchor=False)
        if step != DASHBOARD_HOME:
            st.caption("CedarPay onboarding · US verification")
    if step == DASHBOARD_HOME:
        dashboard_home(current, case, enabled, pages, account)
        return
    rail, form, summary = st.columns([1.05, 2.35, 1.25], gap="large", vertical_alignment="top")
    with rail:
        onboarding_rail(step, pages, account)
    with form:
        if step == VERIFY_BUSINESS:
            submit_evidence(current, case, rid, mode, pages, replay=replay)
        else:
            activation_review(case, rid, mode, pages)
    with summary:
        business_summary(current, edit_key=account if not case and step == VERIFY_BUSINESS else None)
        if case and any(not change["reversed"] for change in case["corrections"]):
            st.caption("CedarPay standardized the address format using the submitted document.")


def evidence_choices(result):
    choices = {}
    if result:
        for name, item in result["stages"].items():
            out = item.output
            if not out:
                continue
            if getattr(out, "evidence", None):
                choices[STAGE_NAMES[name]] = (out.evidence, None)
            if getattr(out, "heading_evidence", None):
                choices["Information extraction · Document heading"] = (
                    out.heading_evidence, getattr(out, "document_heading_translation", None))
            for field in getattr(out, "fields", []):
                if field.evidence:
                    choices[f"{STAGE_NAMES[name]} · {SOURCE_FIELDS.get(field.name, field.name)}"] = (
                        field.evidence, getattr(field, "translation", None))
                for index, alternative in enumerate(getattr(field, "alternatives", []), start=1):
                    choices[f"{SOURCE_FIELDS.get(field.name, field.name)} · Reading {index}"] = (
                        alternative.evidence, alternative.translation)
            integrity = getattr(out, "integrity", out)
            for index, signal in enumerate(getattr(integrity, "signals", []), start=1):
                if signal.evidence:
                    choices[f"Integrity finding {index}"] = (signal.evidence, None)
    return choices


def stage_display(name, item):
    responses = [exchange["response"] for exchange in item.exchanges if exchange.get("response")]
    models = ", ".join(dict.fromkeys(response["model"] for response in responses))
    efforts = ", ".join(dict.fromkeys(exchange["request"].get("reasoning", {}).get("effort", "model default")
                                     for exchange in item.exchanges))
    if item.tool_result.get("execution") == "deterministic":
        st.caption(f"Local policy rules · {seconds(item.latency_ms)} s · No OpenAI request")
    else:
        st.caption(" · ".join(part for part in (
            models or ("Local comparison · No model request" if name == "validation" and item.output
                       else "No provider response"), f"{efforts} reasoning" if efforts else "",
            f"{item.latency_ms / 1000:.1f} s", money(item.estimated_cost),
        ) if part))
    if item.output is None:
        st.warning(item.error or "No validated output was returned.")
        return
    out = item.output
    if name in {"identification", "classification"}:
        issuer = out.issuer or "Authority unconfirmed"
        st.text(redact(f'{out.kind.replace("_", " ").title()} · {issuer}'))
        st.text(redact(f'{out.verdict.title()} · {out.policy_id} · Issuing jurisdiction {out.jurisdiction}'))
        if out.uncertainty:
            st.text(redact(out.uncertainty))
        if name == "identification" and item.tool_result:
            st.caption("Applied policy")
            st.json(redact(item.tool_result), expanded=False)
    elif name == "cedar_guard":
        assessment = out.visual_tampering
        st.markdown(f'**Visual assessment** · {assessment.risk_level.replace("_", " ").title()}')
        if rationale := integrity_text(assessment.rationale):
            st.text(redact(rationale))
        for finding in assessment.signals:
            field = f" · {finding.affected_field}" if finding.affected_field else ""
            st.caption(redact(f"Page {finding.page_number}{field}"))
            if signal := integrity_text(finding.signal):
                st.text(redact(signal))
            if evidence := integrity_text(finding.supporting_evidence):
                st.text(redact(evidence))
    elif name in {"fraud_quality", "quality", "integrity"}:
        quality = out.quality if name == "fraud_quality" else out if name == "quality" else None
        integrity = out.integrity if name == "fraud_quality" else out if name == "integrity" else None
        if name == "fraud_quality":
            st.markdown(f"**Recommendation:** {out.recommendation.title()}")
        if quality:
            st.text(redact(f"Clarity {quality.blur}/5 · {quality.readability}"))
            for flag in quality.flags:
                st.text(redact(flag))
        if integrity:
            st.text(redact(f"Integrity: {integrity.concern.replace('_', ' ').title()}"))
            st.text(redact(integrity.rationale))
            for signal in integrity.signals:
                st.text(f'{signal.risk.title()} · {redact(signal.description)}')
        signals = item.tool_result
        if signals:
            provider = signals.get("third_party", {})
            font_analysis = signals.get("font_analysis", {})
            if provider:
                st.text(redact(f'{provider.get("source", "Risk provider")}: {provider.get("status", "unreported")}'))
            if font_analysis.get("status") == "measured":
                st.caption(f'{font_analysis.get("mixed_style_line_count", 0)} lines with mixed typography. '
                           "Inspect the source before interpreting a style variation.")
            st.caption("Metadata, typography and provider signals")
            st.json(redact(signals), expanded=False)
    elif name == "extraction":
        if getattr(out, "document_kind", None) and out.jurisdiction:
            st.caption(f'{out.document_kind.replace("_", " ").title()} · {out.language} · {out.jurisdiction}')
        if uncertainty := getattr(out, "classification_uncertainty", None):
            st.text(redact(uncertainty))
        st.dataframe([{"Field": SOURCE_FIELDS.get(f.name, f.name.replace("_", " ")), "Source value": mask(f.name, f.value),
                       "Normalized value": f.normalized,
                       "Status": f.certainty, "Page": f.evidence.page if f.evidence else None,
                       **({"Translation": redact(f.translation)} if f.translation else {})}
                      for f in out.fields], hide_index=True, width="stretch")
        if translation := getattr(out, "document_heading_translation", None):
            st.text(redact(f"English heading: {translation}"))
        if out.translation_uncertainty:
            st.text(redact(out.translation_uncertainty))
    elif name == "address_verification":
        st.text(redact(f"Lookup result: {out.status.replace('_', ' ').title()}"))
        if out.address:
            st.text(redact(out.address))
        st.text(redact(out.rationale))
        if evidence := item.tool_result.get("evidence"):
            st.dataframe([{"Source URL": row.get("url"), "Quality": row.get("quality"),
                           "Support": row.get("support"), "Quoted evidence": redact(row.get("evidence")),
                           "Consulted": row.get("consulted")}
                          for row in evidence], hide_index=True)
    elif name == "decision":
        st.text(f"Verification outcome · {outcome_label(out.disposition)}")
        st.text(redact(decision_text(out.rationale)))
        if fraud_check := item.tool_result.get("fraud_check"):
            st.caption(f'Document integrity policy action · {fraud_check.replace("_", " ").title()}')
    elif name in {"validation", "matching"}:
        evidence_rows = {row["field"]: row for row in item.tool_result.get("fields", [])} if (
            item.tool_result.get("contract") == HYBRID_CONTRACT) else {}
        if evidence_rows:
            st.caption(f'CedarMatch outcome · {item.tool_result["outcome"].title()}')
        st.dataframe([{"Field": BUSINESS_FIELDS.get(f.name, f.name.replace("_", " ")), "Result": f.state,
                       "Submitted": mask(f.name, f.submitted), "Observed": mask(f.name, f.observed),
                       **({"Reason": evidence_rows[f.name]["reason"],
                           "Failure reason": evidence_rows[f.name].get("failure_reason")} if f.name in evidence_rows else {})}
                      for f in out.fields], hide_index=True, width="stretch")
        if out.address_interpretation:
            st.text(redact(out.address_interpretation))
    if name in {"address_verification", "matching"} and item.tool_result:
        st.caption(f'{item.tool_result.get("source", "Address lookup")} · {item.tool_result.get("status", "Unreported")}')
        if item.tool_result.get("detail"):
            st.text(redact(item.tool_result["detail"]))


def request_details(stages):
    requests = {name: item.exchanges for name, item in stages.items() if item.exchanges}
    if not requests:
        return
    with st.expander("What was sent to OpenAI?"):
        name = st.selectbox("Agent request", list(requests), format_func=STAGE_NAMES.get)
        first = requests[name][0]["request"]
        st.caption(f'{first["model"]} · {first.get("reasoning", {}).get("effort", "model default")} reasoning')
        st.text(first["instructions"])
        pages = [part["source_page"] for part in first["input"] if isinstance(part, dict)
                 and part.get("type") == "input_image" and "source_page" in part]
        if pages:
            st.caption("Uploaded page images · " + ", ".join(map(str, pages)))
        st.caption("The request metadata below omits image bytes.")
        st.json([exchange["request"] for exchange in requests[name]], expanded=False)


def document_preview(doc, key, width="stretch"):
    page = (st.number_input("Source page", min_value=1, max_value=doc.pages, value=1,
                            key=f"page-{key}") if doc.pages > 1 else 1)
    try:
        st.image(doc.preview(page, 2), width=width)
    except (ValueError, RuntimeError):
        st.warning("The selected document page could not be rendered.")



def finding_headline(name, item):
    output = item.output
    if not output:
        finding = "Unavailable"
    elif name == "extraction":
        finding = "Classification uncertain" if getattr(output, "classification_uncertainty", None) else "Findings returned"
    elif name == "cedar_guard":
        finding = output.visual_tampering.risk_level.replace("_", " ").title()
    elif name == "identification":
        finding = output.verdict.title()
    elif name == "address_verification":
        finding = output.status.replace("_", " ").title()
    elif name == "validation":
        finding = item.tool_result.get("outcome", "Findings returned").title()
    else:
        finding = outcome_label(output.disposition)
    return f"{STAGE_NAMES[name]} · {finding} · {seconds(item.latency_ms)} s"


def investigation_timeline(result, *, count=None):
    stages = result["stages"]
    timing = (result.get("parallel_execution") or {}).get("stages", {})
    visual = sorted(STAGES[:2], key=lambda name: timing.get(name, {}).get("finished_ms", 0))
    ordered = [*visual, *STAGES[2:]]
    st.caption(f"End-to-end time {seconds(result['latency_ms'])} s · Estimated provider cost {money(result['estimated_cost'])}")
    if not stages:
        st.write(decision_text(result["reason"]))
        return
    for name in ordered[:count]:
        item = stages.get(name)
        if not item:
            reason = "The earlier checks did not support this step."
            if name == "address_verification":
                extraction = stages.get("extraction")
                if extraction and extraction.output and any(field.name == "address" and field.value
                                                             for field in extraction.output.fields):
                    reason = "The document supplies an address."
            st.caption(f"{STAGE_NAMES[name]} · Skipped. {reason}")
            continue
        with st.expander(finding_headline(name, item), expanded=name == "decision"):
            stage_display(name, item)


def record_manual_submission(case, review, outcome):
    review_case(case, outcome, f"{review['reason']} Visual finding: {review['visual_evidence']}")
    case["manual_review"] = review


def show_current_policy(result):
    if policy := result.get("replay_policy"):
        st.write(f'Current policy outcome · {policy["policy_version"]} · {outcome_label(policy["outcome"])}')
        st.caption(decision_text(policy["reason"]))


def workbench():
    st.title("Risk Operations")
    preferred = st.session_state.get("risk_workflow", st.session_state.get("merchant_workflow", "After AI"))
    mode = st.radio("Review workflow", WORKFLOW_MODES, horizontal=True, key="risk-workflow",
                    index=WORKFLOW_MODES.index(preferred))
    st.session_state["risk_workflow"] = mode
    available = {rid: case for (rid, case_mode), case in st.session_state.cases.items() if case_mode == mode}
    if not available:
        st.info(f"Submit a document in {mode} from Merchant onboarding to review it here.")
        return
    needs_review = sum(case["outcome"] in {"pending", "review", "more_evidence", "error"}
                       for case in available.values())
    open_audits = sum(case["audit"] == "Selected for audit" for case in available.values())
    st.caption(f"{len(available)} submitted · {needs_review} awaiting review or evidence · {open_audits} open audits")
    rid = st.selectbox("Business", list(available), key=f"review-case-{mode}",
                       format_func=lambda account: available[account]["profile"]["legal_name"])
    case = available[rid]
    if mode == "Before AI":
        manual_review(case, POLICY, document_preview,
                      lambda review, outcome: record_manual_submission(case, review, outcome))
        return
    result = case["decision"]
    doc = case["document"]
    findings = evidence_choices(result)
    left, right = st.columns([1, 1.07], gap="large")
    with left:
        st.subheader(case["profile"]["legal_name"])
        version = result.get("policy_version", POLICY["version"]) if result else POLICY["version"]
        st.caption(f'{case["profile"]["requirement"]} · {version} · {case["audit"]}')
        st.metric("Current disposition", outcome_label(case["outcome"]))
        if result:
            if result["outcome"] != case["outcome"]:
                st.caption(f'Original automated disposition · {outcome_label(result["outcome"])}')
            st.write(decision_text(result["reason"]))
            st.caption(f'{result["latency_ms"] / 1000:.1f} s end to end · {money(result["estimated_cost"])}')
            if case.get("replay"):
                st.info(f"Recorded replay · {result['replay_source']}. This case is read-only.")
                show_current_policy(result)
            investigation_timeline(result)
            request_details(result["stages"])
            with st.expander("What information was received from OpenAI?"):
                for name, item in result["stages"].items():
                    if item.exchanges:
                        st.markdown(f"**{STAGE_NAMES[name]}**")
                        st.json([exchange.get("response") for exchange in item.exchanges], expanded=False)
        if not case.get("replay"):
            st.subheader("Human review & audit")
            if case["outcome"] == "verified" and case["audit"] == "Not selected":
                if st.button("Select this decision for demo audit"):
                    case["audit"] = "Selected for audit"
                    case.pop("manual_review", None)
                    record_event(case, "Risk Operations", "Selected for audit by explicit demo action.")
                    st.rerun()
            if integrity_replacement_required(case):
                st.info("The submitted document failed the visual integrity check. Wait for replacement evidence.")
            elif case["outcome"] in {"review", "more_evidence", "error", "resubmit", "rejected"} or case["audit"] == "Selected for audit":
                manual_review(case, POLICY, document_preview,
                              lambda review, outcome: record_manual_submission(case, review, outcome),
                              show_source=False, key_prefix="assisted-review")
            if case["corrections"]:
                st.dataframe(case["corrections"], hide_index=True, width="stretch")
                if any(not item["reversed"] for item in case["corrections"]) and st.button("Reverse standardization"):
                    reverse_corrections(case)
                    case["outcome"] = "review"
                    case.pop("manual_review", None)
                    record_event(case, "Risk Operations", "Returned to review after record restoration.")
                    st.rerun()
        st.subheader("Action history")
        st.dataframe([{**row, "action": decision_text(row["action"])} for row in case["history"]],
                     hide_index=True, width="stretch")
    with right:
        st.subheader("Source document")
        st.text(doc.name)
        if doc.pages == len(doc.selected):
            st.caption(f"Full document analyzed · {doc.pages} page(s)")
        else:
            st.caption(f"Analyzed {len(doc.selected)} of {doc.pages} pages · {', '.join(map(str, doc.selected))}")
        document_preview(doc, f"{rid}-{hash(doc.data)}")
        st.caption("Open the preview fullscreen to inspect small text.")
        if findings:
            with st.expander("Source excerpts and translations"):
                for label, (ref, translation) in findings.items():
                    st.write(label)
                    if ref.page not in doc.selected:
                        st.caption(f"Page {ref.page} · Outside the pages analyzed")
                    elif not valid_evidence(ref, doc, require_text=True):
                        st.caption(f"Page {ref.page} · Excerpt unconfirmed")
                    else:
                        st.caption(f"Page {ref.page} · Original excerpt")
                    st.text(redact(ref.snippet))
                    if translation:
                        st.caption("English translation")
                        st.text(redact(translation))


def stage_run_rows(report):
    rules = report.get("deterministic_stages", [])
    stages = dict.fromkeys([*STAGE_NAMES, *report["models"], *rules])
    for name in stages:
        if name not in report["models"] and name not in rules:
            continue
        samples = [row["stages"][name] for row in report["rows"] if name in row["stages"]]
        costs = [sample["estimated_cost"] for sample in samples if sample["estimated_cost"] is not None]
        versions = {
            exchange["response"]["model"] for sample in samples for exchange in sample["exchanges"]
            if exchange.get("response")
        }
        yield {
            "Stage": STAGE_NAMES.get(name, name),
            "Model or rule": "Local policy rules" if name in rules else
            ", ".join(sorted(versions)) or report["models"].get(name, "—"),
            "Reasoning": "—" if name in rules else report.get("reasoning", {}).get(name, "Unrecorded"),
            "Cases attempted": f'{len(samples)}/{len(report["rows"])}',
            "Structured outputs": f'{sum(sample["output"] is not None for sample in samples)}/{len(samples)}' if samples else "—",
            "Median s · attempted": round(median(sample["latency_ms"] for sample in samples) / 1000, 3) if samples else None,
            "Mean estimated cost": money(sum(costs) / len(costs) if costs else None),
            "Priced stages": f"{len(costs)}/{len(samples)}",
        }


WORKFLOW_METRICS = {
    "Exact disposition": "Final decision equals the predeclared outcome.",
    "Eligible approval rate": "Verified cases divided by all cases expected to be verified.",
    "Automation coverage": "Verified, rejected or resubmission dispositions divided by all cases.",
    "Manual-review rate": "Cases routed to a human divided by all cases. Requests for evidence are counted separately.",
    "False approvals": "Verified cases among cases expected to remain unverified.",
    "False rejections": "Rejection or resubmission among cases expected to verify. Human review is separate.",
}


def rate_text(count, total):
    return f"{count / total:.1%} ({count}/{total})" if total else "No eligible cases"


def workflow_source(report):
    if report.get("dataset"):
        return f'{report["dataset"]["version"]} · {report["address_mode"]} · expected outcomes recorded before testing'
    panel = (report.get("submission_smoke") or {}).get("panel")
    if panel == "hosted":
        return "Smoke v1 · hosted search configured. Actual tool invocation is reported below."
    if panel == "semantic":
        return "Smoke v1 · semantic route check on a fictional specimen"
    if panel == "scored":
        return "Smoke v1 · scored panel with fixture-backed address evidence"
    return report.get("address_mode") or "Provider mode unavailable in this historical artifact"


def workflow_route_table(rows):
    attempts = [row.get("route_invocations") or route_invocations(row["stages"]) for row in rows]
    routes = {"extraction": "CedarLens", "cedar_guard": "CedarGuard", "identification": "Document eligibility",
              "address_verification": "CedarLocate stage", "hosted_request": "Hosted search request",
              "hosted_search": "Hosted search tool receipt", "validation": "CedarMatch local comparison",
              "semantic_request": "CedarMatch model request", "decision": DECISION_ENGINE}
    st.dataframe([{"Route": label, "Invoked": f"{sum(item[key] for item in attempts)}/{len(rows)}",
                   "Expected": f'{sum(row["expected"]["expected_routes"][key] for row in rows)}/{len(rows)}'
                   if all(key in row["expected"].get("expected_routes", {}) for row in rows) else "—"}
                  for key, label in routes.items()], hide_index=True)

def case_results(report, alternate, key):
    ids = {row["id"]: row for row in report["rows"]}
    different = {row["id"]: row for row in alternate["rows"]} if alternate else {}
    filter_ = st.radio("Cases to show", ["All cases", "Outcome differences", "Review or more evidence"],
                      horizontal=True, key=f"{key}-workflow-case-filter")
    if filter_ == "Outcome differences":
        ids = {rid: row for rid, row in ids.items()
               if row["actual"] != row["expected"]["outcome"]
               or (alternate and different[rid]["actual"] != row["expected"]["outcome"])}
    elif filter_ == "Review or more evidence":
        ids = {rid: row for rid, row in ids.items() if row["actual"] in {"review", "more_evidence"}
               or (alternate and different[rid]["actual"] in {"review", "more_evidence"})}
    if not ids:
        st.info("No cases match this filter.")
        return
    st.dataframe([{"Case": rid, "Scenario": row["case_type"],
                   "Expected outcome": outcome_label(row["expected"]["outcome"]), "Actual outcome": outcome_label(row["actual"]),
                   "Evaluation result": "Matched" if row["actual"] == row["expected"]["outcome"] else "Different",
                   "Processing time (s)": seconds(row["latency_ms"]), "Estimated cost": money(row["estimated_cost"]),
                   **({"Comparison outcome": outcome_label(different[rid]["actual"])} if alternate else {})}
                  for rid, row in ids.items()],
                 hide_index=True, width="stretch")
    rid = st.selectbox("Inspect a case", list(ids),
                      format_func=lambda key: f'{key} · {ids[key]["case_type"]}', key=f"{key}-workflow-case")
    row = ids[rid]
    st.caption(f'Expected outcome · {outcome_label(row["expected"]["outcome"])}')
    if basis := row["expected"].get("label_basis"):
        st.write(basis)
        st.caption(f'Expected address route · {row["address_mode"].replace("_", " ").title()} · '
                   f'{row["policy_version"]}')
    views = st.columns(2) if alternate else [st.container(border=True)]
    for view, selected_row, title in zip(views, (row, different.get(rid)), ("Selected run", "Comparison run")):
        with view:
            recommendation = selected_row["stages"].get("decision", {}).get("output") or {}
            verdict = recommendation.get("disposition")
            st.markdown(f'**{title} · {outcome_label(selected_row["actual"])}**')
            st.write(selected_row["reason"])
            eligibility = selected_row["stages"].get("identification", {})
            if eligibility.get("execution") == "deterministic" and eligibility.get("output"):
                check = eligibility["output"]
                authority = check["issuer"] or "Authority unconfirmed"
                st.caption(f'Local document eligibility · {check["verdict"].title()} · {authority}')
            if verdict and "decision" not in (report if title == "Selected run" else alternate).get("deterministic_stages", []):
                st.caption(f'Agent recommendation · {outcome_label(verdict)}')
                if recommendation.get("rationale"):
                    st.text(recommendation["rationale"])
    if st.checkbox("Show stage evidence and reference labels", key=f"{key}-workflow-show-evidence"):
        rules = report.get("deterministic_stages", [])
        stages = [name for name in STAGE_NAMES if name in report["models"] or name in rules]
        name = st.selectbox("Stage output", stages, index=stages.index("decision") if "decision" in stages else 0,
                           format_func=lambda stage: STAGE_NAMES.get(stage, stage), key=f"{key}-workflow-agent")
        if alternate:
            base, comparison = st.columns(2)
            with base:
                case_stage(row, name, "Selected run")
            with comparison:
                case_stage(different[rid], name, "Comparison run")
        else:
            case_stage(row, name, "Local policy rules" if name in rules else report["models"].get(name, name))
        st.markdown("**Synthetic reference labels**")
        st.json(row["expected"], expanded=False)


def recorded_time(timestamp):
    return datetime.fromisoformat(timestamp).astimezone(ZoneInfo("Asia/Singapore"))


def workflow_run_label(report, setup):
    recorded = recorded_time(report["timestamp"])
    case_count = len(report["rows"])
    return f"{setup} · {case_count} {'sample' if case_count == 1 else 'samples'} · {recorded:%d %b %Y %H:%M:%S} SGT"


def baseline_settings():
    return dict.fromkeys(MODEL_STAGES, BASELINE_MODEL), dict.fromkeys(MODEL_STAGES, BASELINE_REASONING)


def comparable_runs(report, alternate):
    return (all(report.get(key) == alternate.get(key) for key in
                ("policy_version", "address_mode", "report_schema", "corpus_sha256", "workflow_sha256"))
            and {row["id"] for row in report["rows"]} == {row["id"] for row in alternate["rows"]})


def workflow_methodology():
    with st.expander("Scoring Methodology and Rationale"):
        st.markdown(
            "#### Accuracy\n"
            "Compare the enforced disposition with the golden decision for every workflow case. "
            "False acceptance uses expected non-approvals as the denominator. False rejection uses expected approvals. "
            "Workflow v2 uses predeclared agreement labels independent of the Python comparator. "
            "The exact policy outcome is counted even if a provider failed. Model task success separately "
            "penalizes failed or unusable output. "
            f"[Versioned answer key]({PANEL_GOLD}) · [Historical gold]({HISTORICAL_GOLD})\n\n"
            "#### Latency and cost\n"
            "Workflow timing covers parallel stages, conditional lookup, local policy, and any evaluation retries. "
            "Use terminal latency and the sum of priced model exchanges, including timed waits and billable retries. "
            "A run with missing usage has incomplete cost coverage.\n\n"
            "#### Evaluation retry policy\n"
            f"{RETRY_POLICY} Grade recovered answers normally and record terminal service failures separately from wrong answers.\n\n"
            "#### Comparison and selection\n"
            "Compare saved runs with matching case IDs, policy, report schema, corpus, workflow revision, "
            "and provider mode. These workflow reports show measured outcomes, timings, and cost. "
            "The agent matrices provide the 80/10/10 scores for isolated model selection."
        )


def workflow_runs(reports, digests, historical_matrix_report, *, key="current"):
    if not reports:
        st.info("No results yet. Open Run a test to evaluate a sample document.")
        with st.expander("Underlying Measurements"):
            st.caption("Measurements appear after a recorded run.")
        workflow_methodology()
        with st.expander("Agent Details"):
            st.caption("Case details appear after a recorded run.")
        with st.expander("Request and Response Traces"):
            st.caption("No workflow traces are recorded.")
        return
    configured, baseline = routing_settings(), baseline_settings()

    def setup_name(report):
        recorded = report["models"], report.get("reasoning", {})
        if report.get("submission_smoke") or report.get("dataset"):
            return report.get("routing_label") or report["dataset"]["version"]
        if recorded == configured:
            return "CedarPay setup"
        if recorded == baseline:
            return "GPT-5.4 baseline"
        recorded_models = ", ".join(dict.fromkeys(report["models"].values()))
        return report.get("routing_label") or recorded_models or "Recorded setup"

    workflow = workflow_fingerprint()
    current = [idx for idx, report in enumerate(reports)
               if report["policy_version"] == POLICY["version"] and report.get("workflow_sha256") == workflow
               and report_matches_documents(report, digests)]
    current.sort(key=lambda idx: (len(reports[idx]["rows"]), setup_name(reports[idx]) == "CedarPay setup"),
                 reverse=True)
    summary = st.container()
    measurements = st.expander("Underlying Measurements")
    workflow_methodology()
    details = st.expander("Agent Details")
    with details:
        historical = [idx for idx in range(len(reports)) if idx not in current]
        show_all = bool(historical) and (
            not current or reports[0].get("dataset") or st.checkbox("Include previous revisions", key=f"{key}-include-previous")
        )
        choices = [idx for idx in range(len(reports)) if idx in current or show_all]
        labels = {idx: workflow_run_label(reports[idx], setup_name(reports[idx])) for idx in choices}
        picked = st.selectbox("Recorded run", choices, format_func=labels.__getitem__, key=f"{key}-workflow-run")
        report = reports[picked]
        comparable = [idx for idx in choices if idx != picked and comparable_runs(report, reports[idx])]
        alternate = None
        if comparable:
            preferred = "GPT-5.4 baseline" if setup_name(report) == "CedarPay setup" else "CedarPay setup"
            suggested = next((i for i, idx in enumerate(comparable, start=1) if setup_name(reports[idx]) == preferred), 0)
            other = st.selectbox("Compare with", [None, *comparable], index=suggested,
                                 format_func=lambda idx: "No comparison" if idx is None else labels[idx],
                                 key=f"{key}-workflow-comparison")
            if other is not None:
                alternate = reports[other]
    with summary:
        st.subheader(setup_name(report))
        st.caption(labels[picked].removeprefix(f"{setup_name(report)} · "))
        st.caption(workflow_source(report))
        if picked not in current:
            st.info("Live results from an earlier workflow version.")
        counts = workflow_counts(report["rows"])
        for offset in (0, 3):
            for col, label in zip(st.columns(3), list(counts)[offset:offset + 3]):
                col.metric(label, rate_text(*counts[label]), help=WORKFLOW_METRICS[label])
        times = [row["latency_ms"] / 1000 for row in report["rows"] if row.get("latency_ms") is not None]
        if times:
            st.caption(f"End-to-end latency · P50 {percentile(times, .5):.2f} s · P90 {percentile(times, .9):.2f} s")
        priced = report.get("priced_requests")
        attempts = report.get("attempted_requests")
        coverage = f" · {priced}/{attempts} priced exchanges" if priced is not None else ""
        st.caption(f'Estimated provider cost · {money(report["total_estimated_cost"])}{coverage}')
        st.caption("Dispositions · " + " · ".join(f"{outcome_label(outcome)} {count}" for outcome, count in
                   sorted({outcome: sum(row["actual"] == outcome for row in report["rows"])
                           for outcome in {row["actual"] for row in report["rows"]}}.items())))
        if alternate:
            st.dataframe([{"Run": setup_name(item),
                           **{label: rate_text(*count) for label, count in workflow_counts(item["rows"]).items()}}
                          for item in (report, alternate)], hide_index=True)
    with details:
        case_results(report, alternate, key)
        if historical_matrix_report:
            with st.expander("Earlier decision model comparison"):
                historical_agent_results("Historical decision recommendation", "decision",
                                         historical_matrix_report, details=False)
    with measurements:
        st.markdown("**Route invocation coverage**")
        workflow_route_table(report["rows"])
        st.caption("A hosted tool receipt confirms execution. Invocation or a citation alone does not establish corroboration.")
        reliability = report.get("evaluation_reliability", {})
        if reliability:
            st.dataframe([
                {"Scope": label, **reliability_cells(values),
                 "Usable-response P50 (s)": values.get("success_p50_seconds"),
                 "Usable-response P90 (s)": values.get("success_p90_seconds"),
                 "Failure P50 (s)": values.get("failure_p50_seconds"),
                 "Failure P90 (s)": values.get("failure_p90_seconds")}
                for label, values in [("End-to-end workflow", reliability.get("workflow", {})),
                                      *((STAGE_NAMES.get(stage, stage), values)
                                        for stage, values in reliability.get("stages", {}).items())]
            ], column_config=reliability_columns(
                "Synthetic CedarPay golden cases. Correct usable responses divided by gradable responses. "
                f"[Golden case source]({PANEL_GOLD if report.get('dataset') else HISTORICAL_GOLD})"
            ), hide_index=True, width="stretch")
        metrics = sorted(report["metrics"].keys() | alternate["metrics"].keys()) if alternate else report["metrics"]
        golden = f"[CedarPay golden cases]({PANEL_GOLD if report.get('dataset') else HISTORICAL_GOLD})"
        st.dataframe([{"Metric": name, "Selected run": count_for(report, name),
                       **({"Comparison run": count_for(alternate, name)} if alternate else {})}
                      for name in metrics],
                     column_config={"Selected run": st.column_config.TextColumn(
                         help=f'{golden} · {len(report["rows"])} synthetic documents. Each cell shows '
                              "the count meeting the listed metric over all applicable checks."),
                         **({"Comparison run": st.column_config.TextColumn(
                             help=f'{golden} · {len(alternate["rows"])} synthetic documents. Each cell shows '
                                  "the count meeting the listed metric over all applicable checks."
                         )} if alternate else {})},
                     hide_index=True, width="stretch")
        st.dataframe(list(stage_run_rows(report)), hide_index=True, width="stretch")
        if alternate:
            st.write("**Comparison stage performance**")
            st.dataframe(list(stage_run_rows(alternate)), hide_index=True, width="stretch")
        st.caption("Stage latency covers attempted stages. Average cost covers priced attempts.")

    with st.expander("Request and Response Traces"):
        available = {"Selected run": report}
        if alternate:
            available["Comparison run"] = alternate
        run = st.selectbox("Trace run", available, key=f"{key}-workflow-trace-run")
        cases = {row["id"]: row for row in available[run]["rows"]}
        case = st.selectbox("Trace case", cases, key=f"{key}-workflow-trace-case")
        if case:
            exchanges = {STAGE_NAMES.get(name, name): stage["exchanges"]
                         for name, stage in cases[case]["stages"].items() if stage.get("exchanges")}
            if exchanges:
                st.json(exchanges, expanded=False)
            else:
                st.caption("This case has no recorded API exchanges.")


def count_for(report, name):
    count = report["metrics"].get(name)
    return f"{count[0]}/{count[1]}" if count is not None else "—"


def case_stage(row, name, label):
    st.markdown(f"**{label}**")
    item = row["stages"].get(name)
    if item is None:
        st.caption("No output recorded for this agent.")
        return
    st.caption(f'{item["latency_ms"] / 1000:.1f} s · {money(item["estimated_cost"])}')
    if item.get("error"):
        st.warning(item["error"])
    if item.get("output"):
        st.json(item["output"], expanded=False)


def seconds(milliseconds):
    return round(milliseconds / 1000, 3) if milliseconds is not None else None


def historical_matrix():
    paths = sorted(MATRIX_RUNS.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    path = paths[0] if paths else ARCHIVED_EVALUATIONS / "agent-matrix.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def live_lab_controls(labels):
    if message := st.session_state.get("eval_test_result"):
        st.success(message)
    documents, setup = st.columns(2)
    scope = documents.selectbox("Documents to test", ["One sample", "Choose several", "All samples"])
    setup_name = setup.selectbox("Setup", ["CedarPay setup", "GPT-5.4 baseline", "Compare both",
                                          "Custom model comparison"], key="evaluation-test-setup")

    def sample_name(rid):
        return f'{rid} · {labels[rid]["case_type"]}'

    if scope == "One sample":
        chosen = [st.selectbox("Sample to test", list(labels), format_func=sample_name)]
    elif scope == "Choose several":
        chosen = st.multiselect("Samples to test", list(labels), format_func=sample_name)
    else:
        chosen = list(labels)

    models, efforts = routing_settings()
    configurations = [("CedarPay setup", models, efforts)]
    ready = bool(chosen)
    if setup_name in {"GPT-5.4 baseline", "Compare both"}:
        baseline = ("GPT-5.4 baseline", *baseline_settings())
        configurations = [baseline] if setup_name == "GPT-5.4 baseline" else [*configurations, baseline]
    elif setup_name == "Custom model comparison":
        stage_column, model_column = st.columns(2)
        vary_all = "All OpenAI stages"
        stage = stage_column.selectbox("Model stage to vary", [vary_all, *MODEL_STAGES],
                                       format_func=lambda name: STAGE_NAMES.get(name, name))
        model = model_column.text_input("Comparison model", value=BASELINE_MODEL).strip()
        comparison = dict.fromkeys(models, model) if stage == vary_all else {**models, stage: model}
        configurations.append(("Custom model comparison", comparison, efforts))
        ready = ready and bool(model)

    st.caption("Running a test incurs OpenAI API charges. This workspace uses fictional samples and simulated address lookup responses.")
    if not st.button("Run test", type="primary", disabled=not ready):
        return
    if not os.getenv("OPENAI_API_KEY"):
        st.error("Set OPENAI_API_KEY to run live inference.")
        return
    with st.status("Running test", expanded=False) as status:
        outcomes = []
        for label, config, effort_config in configurations:
            report = run(chosen, config, lambda row: st.write(f'{row["id"]} · {row["actual"]}'),
                         efforts=effort_config)
            report["routing_label"] = label
            save(report)
            outcomes.append(f'{label} matched {count_for(report, "Final · correct disposition")} expected outcomes.')
        status.update(label="Test complete", state="complete")
    st.session_state["eval_test_result"] = " ".join([*outcomes, "Find this test in Results under Choose a run."])
    st.rerun()


def sample_documents(labels):
    options = list(labels)
    rid = st.selectbox("Sample document", options, index=options.index("CP-K126") if "CP-K126" in options else 0,
                       format_func=lambda key: f'{key} · {labels[key]["case_type"]}', key="sample-document")
    label = labels[rid]
    record = VALIDATION_CASES.get(rid)
    profile = record["profile"] if record else PROFILES[rid]
    file = documents_path(profile)
    source = file.read_bytes()
    doc = ingest(file.name, source)
    preview, notes = st.columns([1.15, 1], gap="large")
    with preview:
        document_preview(doc, f"fixture-{rid}", width=490)
    with notes:
        st.subheader(label["case_type"])
        st.write(f'Expected outcome · {outcome_label(label["outcome"])}')
        st.caption("Validation v2 · expected before inference" if record else "Historical synthetic corpus")
        if record:
            st.write(label["label_basis"])
            for link in record.get("reference_sources", []):
                st.markdown(f'[{link["basis"]}]({link["url"]})')
        st.download_button("Download source document", source, file_name=file.name,
                           mime="application/pdf" if file.suffix == ".pdf" else f"image/{file.suffix[1:]}")
    with st.expander("Golden cases and provenance"):
        st.caption("CedarPay synthetic reference labels. The v2 panel uses a public reference for its hosted positive control.")
        st.dataframe([{"Case": rid, "Scenario": item["case_type"], "Expected outcome": outcome_label(item["outcome"])}
                      for rid, item in labels.items()], hide_index=True, width="stretch")


def cedarmatch_lab(models, efforts):
    try:
        report = load_report("cedarmatch-v04/development-results.json")
    except FileNotFoundError:
        cedarmatch_offline_lab(models, efforts)
        return

    baseline = report["python_baseline"]
    eligible = report["python_baseline_for_ai_eligible_cases"]
    candidate = report["holdout_candidate"]
    configurations = report["configurations"]
    recommendation = next((
        config for config in configurations
        if candidate and (config["model"], config["reasoning"]) == (candidate["model"], candidate["reasoning"])
    ), None)
    try:
        holdout = load_report("cedarmatch-v04/holdout-evidence-audit.json")
    except FileNotFoundError:
        holdout = None
    route = models["validation"], efforts["validation"]
    with selected_model_section(STAGE_NAMES["validation"], configurations, route):
        comparison_table([compare_row(config["model"], config["reasoning"], config["scores"], config["rank"])
                          for config in sort_configurations(configurations)],
                         "Balanced match and mismatch accuracy across the complete development workflow.", route=route)
        st.write("Traditional matching logic handles straightforward matches and mismatches. AI is used for ambiguous "
                 "business names and addresses where differences in formatting or wording may otherwise cause legitimate "
                 "businesses to fail verification.")
        if recommendation:
            result = recommendation["workflow"]
            st.write(f'GPT-6 Luna Medium improved workflow accuracy from {baseline["correct"]}/{baseline["total"]} '
                     f'({baseline["accuracy"]:.1%}) to {result["correct"]}/{result["total"]} '
                     f'({result["correct"] / result["total"]:.1%}), recovering '
                     f'{result["legitimate_matches_recovered"]} legitimate matches and introducing '
                     f'{result["false_accepts_introduced"]} incorrect matches on this panel.')
        else:
            st.info("No configuration met the criteria for testing on reserved cases.")
        render_scoring_methodology(
            "The accuracy score averages the rate of correct matches and the rate of correct mismatches. "
            "Recovering legitimate matches reduces unnecessary merchant friction. Correctly rejecting mismatches "
            "helps prevent incorrect approvals. To qualify for holdout testing, a configuration had to recover "
            "matches, introduce zero incorrect matches and return usable answers for all mismatches routed to AI.",
            model_scope="This comparison tested Luna, Terra and Sol with compatible reasoning settings.",
        )
        with st.expander("Underlying Measurements"):
            st.caption(f'Python alone was correct on {eligible["correct"]}/{eligible["total"]} ambiguous comparisons '
                       "that qualified for AI. Latency and average API cost cover these comparisons, including retries.")
            st.dataframe([{
                "Model": config["model"], "Reasoning effort": config["reasoning"],
                "Workflow correct": f'{config["workflow"]["correct"]}/{config["workflow"]["total"]}',
                "Ambiguous comparisons correct": f'{config["ai_eligible"]["correct"]}/{config["ai_eligible"]["total"]}',
                "Legitimate matches recovered": config["workflow"]["legitimate_matches_recovered"],
                "Incorrect matches introduced": config["workflow"]["false_accepts_introduced"],
                "P50 (s)": config["measurements"]["p50_seconds"],
                "P90 (s)": config["measurements"]["p90_seconds"],
                "US$ per AI comparison": config["measurements"]["average_cost_usd"],
            } for config in configurations], hide_index=True, width="stretch", column_config={
                "P50 (s)": st.column_config.NumberColumn(format="%.2f"),
                "P90 (s)": st.column_config.NumberColumn(format="%.2f"),
                "US$ per AI comparison": st.column_config.NumberColumn(format="%.6f"),
            })
        with st.expander("Dataset, Holdout and Limitations"):
            st.markdown("**Evaluation approach**")
            st.write("We compared Python-only matching against AI-assisted matching using English-language, single-field "
                     "comparisons derived from public business records and controlled test cases. To isolate CedarMatch’s "
                     "performance, we used reference text from the documents rather than live CedarLens extraction results.")
            st.caption(f'{report["development_cases"]} unique comparisons across {len(configurations)} configurations, '
                       f'with {sum(config["ai_eligible"]["total"] for config in configurations)} AI-assisted case executions.')
            st.markdown("**Holdout status**")
            if holdout:
                st.write(f'{holdout["case_count"]} additional cases were reserved. Five lack supporting source documents. '
                         "One genuine registration certificate could not pass source validation because its text could "
                         "not be extracted. No model testing occurred on the reserved cases.")
                with st.expander("Source validation by case"):
                    st.dataframe([{"Case": row["case_id"], "Evidence blocker": row["evidence_gap"]}
                                  for row in holdout["rows"]], hide_index=True, width="stretch")
            else:
                st.caption("The reserved set has no recorded result.")
            st.markdown("**Limitations**")
            st.write("The results demonstrate the potential benefit of combining deterministic matching with AI. "
                     "Performance on independently validated reserved cases, multilingual comparisons and cases "
                     "involving CedarLens extraction errors remains unvalidated.")
            st.markdown(f"[Source register and snapshots]({REPOSITORY_FILES}/evaluations/cedarmatch-v04/source-register.json)")
        with st.expander("Agent Details"):
            config = st.selectbox("Evaluation configuration", range(len(configurations)),
                                  format_func=lambda i: f'{configurations[i]["model"]} · '
                                                        f'{configurations[i]["reasoning"]}',
                                  key="cedarmatch-development-config")
            selected = configurations[config]
            st.dataframe([{key: row.get(key) for key in (
                "case_id", "source_type", "source_id", "field", "expected", "python", "route", "actual",
                "evaluation_outcome", "latency_ms", "known_cost_usd", "retries",
            )} for row in selected["rows"]], hide_index=True, width="stretch")
        with st.expander("Request and Response Traces"):
            contract = report["request_contract"]
            st.caption(f'Prompt version · {contract["prompt_version"]}')
            st.code(contract["system_prompt"], language="text", wrap_lines=True)
            st.json(contract["input_structure"], expanded=False)
            st.json(contract["output_schema"], expanded=False)
            cases = {row["case_id"]: row["exchanges"] for row in selected["rows"] if row.get("exchanges")}
            if cases:
                case = st.selectbox("Case trace", list(cases), index=None, key="cedarmatch-development-trace")
                if case is not None:
                    st.json(cases[case], expanded=False)


def cedarmatch_offline_lab(models, efforts):
    offline = load_report("cedarmatch-v04/offline-audit.json")
    baseline = offline["python_baseline"]
    with result_section(STAGE_NAMES["validation"], status="v0.4 offline validation · human review pending"):
        st.caption(f'Configured app route · {models["validation"]} · {efforts["validation"]} reasoning, only for grounded ambiguous fields')
        st.write(f'Python baseline: {baseline["correct"]}/{baseline["total"]} correct. '
                 f'{baseline["false_rejects"]} false rejections and {baseline["false_accepts"]} false accepts.')
        eligible = offline["python_baseline_for_ai_eligible_cases"]
        st.write(f'{eligible["total"]} cases reach the AI comparison. The Python baseline on those cases is '
                 f'{eligible["correct"]}/{eligible["total"]}. Six holdout cases remain reserved.')
        st.caption("No model comparison was run. API spend was USD 0.00.")
        with st.expander("Underlying Measurements"):
            st.dataframe(offline["matrix"], hide_index=True, width="stretch")
        with st.expander("Scoring Methodology and Rationale"):
            st.write("Python handles exact matches and definite mismatches. The model receives only ambiguous names "
                     "and addresses with verified document evidence. Registration number and expiry remain deterministic. "
                     "The human-reviewed answer key is required before a paid comparison.")
        with st.expander("Agent Details"):
            st.dataframe(offline["cases"], hide_index=True, width="stretch")
        with st.expander("Request and Response Traces"):
            contract = cedarmatch_contract()
            st.caption(f'Prompt version · {contract["prompt_version"]} · Offline validation; no model receipts.')
            st.code(contract["system_prompt"], language="text", wrap_lines=True)
            st.json(contract["input_structure"], expanded=False)
            st.json(contract["output_schema"], expanded=False)


def cedarlocate_lab(models, efforts):
    report = locate_report()
    configurations = sort_configurations(report["configurations"])
    review = report["evidence_review"]
    development_results = sum(len(config["rows"]) for config in configurations)
    route = models["address_verification"], efforts["address_verification"]
    with selected_model_section(STAGE_NAMES["address_verification"], configurations, route):
        comparison_table(
            [compare_row(config["model"], config["reasoning"], config["scores"], config["rank"])
             for config in configurations],
            "Equal average of address discovery and high-quality evidence accuracy.", route=route,
        )
        st.write("CedarLocate independently researches a business address when the submitted document does not contain "
                 "the required address. This can reduce manual research and unnecessary requests for additional documentation.")
        if configurations:
            selected = configurations[0]
            measurements = selected["measurements"]
            address = selected["accuracy"]["address_discovery"]
            evidence = selected["accuracy"]["high_quality_evidence"]
            st.write(f'GPT-6 Luna Low led the comparison with {address["correct"]}/{address["checks"]} correct discovery outcomes '
                     f'and {evidence["correct"]}/{evidence["checks"]} supported outcomes, along with the fastest median '
                     f'processing time ({measurements["p50_seconds"]:.2f} s) and lowest estimated cost '
                     f'(US${measurements["average_cost_usd"]:.5f} per case).')
        render_scoring_methodology(
            "| Metric | Weight within accuracy | How it is measured |\n"
            "| --- | ---: | --- |\n"
            "| Address discovery | 50% | Find the correct address or correctly determine that a reliable address cannot be established. |\n"
            "| High-quality evidence | 50% | Support the result with credible source evidence about the same business. |\n\n"
            "A plausible address may belong to another business or branch. Both components credit appropriate abstention "
            "and include unusable responses in their denominators. Costs include web-search charges.",
        )
        with st.expander("Underlying Measurements"):
            st.caption("Correct outcomes include cases where the agent appropriately withheld an address.")
            rows = []
            for config in configurations:
                measured = config["measurements"]
                row = {"Model": config["model"], "Reasoning effort": config["reasoning"]}
                for key, label in (("address_discovery", "Address discovery"), ("high_quality_evidence", "High-quality evidence")):
                    counts = config["accuracy"][key]
                    correct, total = counts["correct"], counts["checks"]
                    row[label] = f"{correct}/{total} ({correct / total:.0%})"
                row.update({"P50 (s)": measured["p50_seconds"], "P90 (s)": measured["p90_seconds"],
                            "Estimated US$ per case": measured["average_cost_usd"],
                            "Priced cases": f'{measured["priced_documents"]}/{measured["attempted_documents"]}'})
                rows.append(row)
            st.dataframe(rows, hide_index=True, width="stretch", column_config={
                "P50 (s)": st.column_config.NumberColumn(format="%.2f"),
                "P90 (s)": st.column_config.NumberColumn(format="%.2f"),
                "Estimated US$ per case": st.column_config.NumberColumn(format="%.5f"),
            })
        with st.expander("Dataset, Holdout and Limitations"):
            st.markdown("**Evaluation dataset**")
            st.write(f'{len(report["development_cases"])} distinct business cases were evaluated across '
                     f'{len(configurations)} model and reasoning configurations using genuine web search, '
                     f'producing {development_results} recorded development results.')
            st.table([{"Case type": label, "Cases": count} for label, count in (
                ("Readily discoverable addresses", 10), ("More challenging addresses", 4),
                ("Ambiguous business locations", 3), ("Fictional businesses", 3), ("Total", 20),
            )])
            st.caption("Difficulty categories reflect expected search difficulty.")
            st.markdown("**Expected answers and evidence validation**")
            st.write("Expected business addresses and outcomes were established before model testing. "
                     "The expected address was withheld during discovery. Retrieved URLs and excerpts were checked "
                     "for source credibility and support for the expected business identity and physical address.")
            st.write(f'The review grouped repeated source evidence into {review["groups"]} groups. '
                     f'{review["unknown_groups"]}/{review["groups"]} groups included sources whose quality could not be established. '
                     f'For {review["inconclusive_claims"]}/{review["claims"]} source excerpts, the review could not establish '
                     "whether the excerpt supported the address. Independent human review remains pending.")
            st.markdown("**Holdout status**")
            st.write(f'{report["reserved_holdout_cases"]} additional cases were reserved. The offline checks confirmed '
                     'that the cases were distinct from development cases and that Luna Low could use web search. '
                     'Live testing on the reserved cases has not occurred.')
            st.markdown("**Limitations**")
            st.write("The dataset is relatively small and disproportionately represents US bookstores and publicly "
                     "documented business headquarters. The results do not establish performance across all industries or countries.")
            st.caption("Verification uses a discovered address only when credible evidence ties it to the same registered "
                        "business. A confirmed mismatch, no result or only low-quality sources prompts a request for address evidence. "
                       "Unclear source credibility or conflicting address types go to human review.")
            st.markdown(f"[Dataset]({REPOSITORY_FILES}/cedarlocate/golden_v1.json) · "
                        f"[Evidence audit]({REPOSITORY_FILES}/evaluations/cedarlocate-v1/final/source-audit.json)")
        with st.expander("Agent Details"):
            pick = st.selectbox("Evaluation configuration", range(len(configurations)), key="cedarlocate-case-config",
                                format_func=lambda i: f'{configurations[i]["model"]} · {configurations[i]["reasoning"]}')
            rows = {row["case_id"]: row for row in configurations[pick]["rows"]}
            definitions = report["development_cases"]
            st.dataframe([{
                "Case": rid, "Expected": definitions[rid]["expected_status"],
                "Observed": (row["discovery"] or {}).get("status"),
                "Correct address or abstention": bool(row["address_discovery_correct"]),
                "Supported result": bool(row["high_quality_evidence_correct"]),
                "Provider outcome": row["evaluation_outcome"], "Retries": row["retries"],
                "Latency (s)": seconds(row["latency_ms"]), "Estimated cost": money(row["estimated_cost_usd"]),
            } for rid, row in rows.items()], hide_index=True)
            if rows:
                rid = st.selectbox("Inspect evidence", rows, key="cedarlocate-case-evidence")
                row = rows[rid]
                st.caption(definitions[rid]["rationale"])
                st.json({"reference_address": definitions[rid]["reference_address"], "result": row["discovery"],
                         "retrieved_urls": row["retrieved_urls"], "adjudicated_evidence": row["graded_evidence"],
                         "error": row["error"]}, expanded=False)
        recorded_traces(configurations, "cedarlocate")


DECISION_MATRIX = (
    ("Visual integrity", "HIGH manipulation risk", "Fail this document and request replacement evidence"),
    ("Visual integrity", "Inconclusive or unavailable assessment", "Refer to human review"),
    ("Visual integrity", "LOW manipulation risk", "Continue remaining checks"),
    ("Eligibility", "Outside the supported US automation policy", "Refer to human review"),
    ("Eligibility", "Document type or issuer explicitly ineligible", "Request replacement evidence"),
    ("Eligibility", "Document type, issuer or eligibility cannot be corroborated", "Refer to human review"),
    ("Completeness", "Source pagination shows missing pages", "Request the complete document"),
    ("Completeness", "Only selected pages were analyzed, or required source text is unreadable or conflicting",
     "Refer to human review"),
    ("Completeness", "A required field is missing", "Request additional evidence, or check address lookup eligibility"),
    ("Expiry", "Document is expired", "Request replacement evidence"),
    ("Expiry", "No expiry date is stated", "Request a document with an expiry date"),
    ("Expiry", "Printed expiry is uncertain or disagrees with the extraction", "Refer to human review"),
    ("Address", "Required address is absent from an eligible document with LOW visual risk",
     "Research the address when source and identity checks permit"),
    ("Address", "Credible sources corroborate an address for the same registered business, with an acceptable match",
     "Continue remaining checks, including when another candidate differs"),
    ("Address", "Confirmed address discrepancy, no address found, or only low-quality evidence", "Request address evidence"),
    ("Address", "Lookup is ineligible or unavailable, source credibility is unclear, or address roles remain ambiguous",
     "Refer to human review"),
    ("Matching", "Registration number violates the required registry format", "Request replacement evidence"),
    ("Matching", "Required fields disagree, reconciliation is inconsistent or a concern remains", "Refer to human review"),
    ("Matching", "Exact or normalized match, or documented name or address wording is confirmed equivalent",
     "Continue remaining checks"),
    ("Analysis", "Required analysis stage or policy configuration is unavailable", "Stop verification and keep payments disabled"),
    ("Final approval", "All document, evidence, expiry and matching checks pass", "Verify the business"),
)


def decision_engine_lab():
    with result_section(DECISION_ENGINE, status="Verification policy"):
        st.write("The Verification Decision Engine combines agent findings with explicit verification rules to determine "
                 "whether a business can be verified, requires additional documentation or needs human review. "
                 "The final decision is implemented using deterministic Python rules, ensuring consistent and auditable "
                 "application of verification policy.")
        st.markdown("**Decision policy**")
        st.dataframe([{"Check": check, "Condition": condition, "Verification action": action}
                      for check, condition, action in DECISION_MATRIX], hide_index=True, width="stretch", height=430)
        with st.expander("Decision rule validation"):
            st.write("Decision-rule tests verify that the engine applies the intended policy correctly when provided "
                     "with specified agent findings.")
            st.table([{"Scenario": "CP-V206 · altered registration number",
                       "Expected under current policy": "Request replacement evidence",
                       "Observed in the targeted live check": outcome_label(
                           load_report("policy-v2-2/cp-v206-live-demo.json")["actual"])}])
            st.caption("The targeted US-KYB-2.2 live check matched the same visual integrity rule (1/1).")
            st.write("Passing decision-rule tests confirms correct application of verification policy. "
                     "It does not establish that the underlying AI assessments are always correct.")
        with st.expander("Replay of earlier agent findings"):
            st.write("Previously recorded agent findings were processed through the current decision rules to confirm "
                     "that the updated policy produces the intended outcomes without rerunning the AI agents.")
            try:
                replay = replay_workflow_receipts()
            except (ValueError, KeyError, OSError):
                st.warning("The archived evidence could not be replayed under the current policy.")
            else:
                matches = sum(row["current_expected"] == row["current_decision"] for row in replay)
                changed = [row for row in replay if row["historical_decision"] != row["current_decision"]]
                st.write(f'{matches}/{len(replay)} recorded executions matched the case expectations under replay. '
                         f'{len(changed)}/{len(replay)} dispositions changed from the original live records.')
                visual_changes = sum(row["visual_risk"] == "HIGH" and row["current_decision"] == "resubmit" for row in changed)
                st.caption(f'{visual_changes} changed outcomes reflect the requirement to replace a document after a HIGH visual assessment.')
                st.caption("Several saved findings still lack the evidence required for the expected outcome. "
                           "Replay uses the original findings and cannot measure how the current agents would respond.")
                st.dataframe([{
                    "Receipt": row["receipt"], "Visual risk": row["visual_risk"],
                    "Previous outcome": outcome_label(row["historical_decision"]),
                    "Expected outcome": outcome_label(row["current_expected"]),
                    "Replay outcome": outcome_label(row["current_decision"]), "Reason": row["reason"],
                } for row in replay], hide_index=True, width="stretch")


def workflow_summary(report):
    rows = report["rows"]
    counts = workflow_counts(rows)
    exact, total = counts["Exact disposition"]
    approvals, eligible = counts["Eligible approval rate"]
    automated, _ = counts["Automation coverage"]
    st.write(f'**{exact}/{total} final outcomes matched expectations.** '
             f'The workflow approved {approvals}/{eligible} cases expected to be approved and made an automated final '
             f'disposition on {automated}/{total} cases. An expected referral to human review counts as a match.')
    st.dataframe([{
        "Scenario": row["case_type"], "Expected outcome": outcome_label(row["expected"]["outcome"]),
        "Actual outcome": outcome_label(row["actual"]),
        "Evaluation result": "Matched" if row["expected"]["outcome"] == row["actual"] else "Different",
        "Processing time (s)": seconds(row["latency_ms"]),
    } for row in rows], hide_index=True, width="stretch")
    st.caption(f'Processing time covers the complete workflow, including parallel checks, conditional lookups, '
               f'local policy and any retries. Estimated API cost for this run was {money(report["total_estimated_cost"])} '
               f'across {report["priced_requests"]}/{report["attempted_requests"]} requests with recorded pricing.')
    with st.expander("Agent Details and Request and Response Traces"):
        rid = st.selectbox("Inspect a case", range(len(rows)),
                           format_func=lambda index: f'{rows[index]["id"]} · {rows[index]["case_type"]}',
                           key="workflow-summary-case")
        row = rows[rid]
        st.write(row["reason"])
        if basis := row["expected"].get("label_basis"):
            st.caption(basis)
        stage = st.selectbox("Inspect a stage", row["stages"], format_func=lambda name: STAGE_NAMES.get(name, name),
                             key="workflow-summary-stage")
        case_stage(row, stage, STAGE_NAMES.get(stage, stage))
        exchanges = row["stages"][stage].get("exchanges", [])
        if exchanges:
            st.json(exchanges, expanded=False)


def end_to_end_lab(digests, historical):
    reports = saved_reports()
    fingerprint = workflow_fingerprint()
    current = [report for report in reports if report.get("workflow_sha256") == fingerprint
               and report.get("policy_version") == POLICY["version"] and report_matches_documents(report, digests)]
    validation = [report for report in reports if (report.get("dataset") or {}).get("version") == "submission-validation-v2"]
    def complete(report):
        return {row["id"] for row in report["rows"]} == set(VALIDATION_CASES)

    current_panel = next((report for report in current if complete(report)), None)
    earlier_panel = next((report for report in validation if complete(report)), None)
    followup = next((report for report in validation if report.get("validation_scope") == "hosted_follow_up"), None)
    with result_section("End-to-End Evaluation", status="Workflow outcomes"):
        st.write("Individual agent evaluations measure how well each agent performs its assigned task. Decision engine "
                 "tests verify that the rules are applied correctly. End-to-end evaluation tests whether the complete "
                 "workflow produces the expected business verification outcome.")
        if current_panel is None:
            st.write("The current workflow has no complete live end-to-end evaluation on the seven-case panel.")
            targeted = load_report("policy-v2-2/cp-v206-live-demo.json")
            st.write(f'One targeted live check under US-KYB-2.2 exercised the replacement policy. The altered registration (CP-V206) '
                     f'received the expected request for replacement evidence in {targeted["latency_ms"] / 1000:.3f} seconds '
                     f'at an estimated API cost of {money(targeted["estimated_cost"])}.')
        primary = current_panel or earlier_panel
        if primary:
            st.markdown("**Latest complete live panel**" if current_panel else "**Latest complete live panel · earlier workflow**")
            st.write("The panel covers routine approval, translation, ambiguous matching, supported and unsupported "
                     "address searches, visual manipulation and expired evidence. They were chosen to exercise distinct "
                     "verification paths across seven cases. Expected outcomes were set before live API calls using the test documents, "
                     "policy and public records for the registry lookup.")
            workflow_summary(primary)
        previous = [report for report in reports if report is not primary and report is not followup and report not in current]
        if previous or followup:
            with st.expander("Previous workflow evaluations"):
                if followup:
                    row = followup["rows"][0]
                    st.markdown("**Columbia Sportswear address lookup · additional live workflow test**")
                    st.write("This run retried the public registry case to test whether verbatim source quotes would "
                             "corroborate the candidate address. The search found the expected address, but the Oregon "
                             "filing used a URL variant and the company FAQ quotation extended beyond the registered excerpt.")
                    st.write(f'The evidence checks left both citations inconclusive, so the workflow sent the case to '
                             f'human review instead of the expected approval. The {row["latency_ms"] / 1000:.3f} seconds '
                             f'measured the complete earlier workflow run. The case has no recorded confirmation under '
                             f'the current implementation.')
                    with st.expander("Columbia Sportswear findings and API trace"):
                        case_results(followup, None, "lookup-followup")
                        exchanges = {STAGE_NAMES.get(name, name): stage["exchanges"]
                                     for name, stage in row["stages"].items() if stage.get("exchanges")}
                        st.json(exchanges, expanded=False)
                if previous:
                    workflow_runs(previous, digests, historical, key="previous-workflow")
        other_current = [report for report in current if report is not primary and report is not followup]
        if other_current:
            with st.expander("Other current workflow tests"):
                workflow_runs(other_current, digests, historical, key="other-current-workflow")


def lab(*, allow_live=True):
    st.title("Evaluation Lab")
    labels = current_golden()
    digests = document_digests()
    tabs = st.tabs(["Results", "Sample documents", "Run a test"] if allow_live else ["Results", "Sample documents"])
    results, samples = tabs[:2]
    with results:
        historical = historical_matrix()
        models, efforts = routing_settings()
        phase1_results(reconciled_report("lens"), historical, route=(models["extraction"], efforts["extraction"]))
        guard_results(reconciled_report("guard"), historical,
                      route=(models["cedar_guard"], efforts["cedar_guard"]),
                      earlier_holdouts=load_report("cedarguard-historical-holdouts-v1.json"),
                      retrospective=load_report("cedarguard-text-removal/results.json"))
        cedarmatch_lab(models, efforts)
        cedarlocate_lab(models, efforts)
        decision_engine_lab()
        end_to_end_lab(digests, historical)
    with samples:
        revised = {rid: case["label"] for rid, case in load_panel()["cases"].items()}
        sample_documents({**revised, **labels})
    if allow_live:
        with tabs[2]:
            live_lab_controls(labels)


def main():
    st.set_page_config(page_title="CedarPay | KYB Intelligence", layout="wide")
    settings()
    st.html(CSS)
    if "cases" not in st.session_state:
        st.session_state.cases = {}
    with st.sidebar:
        st.header("CedarPay")
        st.caption("KYB Intelligence")
        view = st.radio("Workspace", ["Merchant onboarding", "Risk Operations", "Evaluation lab", "Business impact"],
                        label_visibility="collapsed", key="workspace")
        st.divider()
        st.caption(f'US POLICY · {POLICY["version"]}')
        st.caption("Sandbox workspace")
    if view == "Merchant onboarding":
        merchant()
    elif view == "Risk Operations":
        workbench()
    elif view == "Evaluation lab":
        lab()
    else:
        digests = document_digests()
        reports = [report for report in saved_reports() if report_matches_documents(report, digests)]
        impact(reports, POLICY["version"], workflow_fingerprint())


if __name__ == "__main__":
    main()
