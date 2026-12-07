"""Build offline holdout review packets and record the implementation to freeze before inference."""

import argparse
import hashlib
import json
from pathlib import Path

import pymupdf

from kyb.agents import cedar_guard_contract, cedarmatch_contract, extraction_contract, routing_settings
from kyb.cedarlocate import PROMPT, SEARCH_CALLS, VERBATIM_EVIDENCE
from kyb.core import ROOT, read_json
from kyb.evaluate import workflow_fingerprint
from kyb.holdout_guard import REGISTER_CONTROL, ROUTES, packet, write_json
from kyb.submission_results import reconciled_report
from kyb.submission_validation import specimen_pdf

LOCATE_CAPABILITY = ROOT / "data/evaluations/cedarlocate-v1/2026-12-07-approved-compatibility-v1.json"
DATA = ROOT / "data"
VERSION = "cedarpay-independent-holdouts-draft-v1"
SOURCES = {
    "holdout-elliott": "Named Seattle storefront confirmed by the tourism authority. Registration identifier and another scoped corroboration are pending.",
    "holdout-changing": "Merchant page and shopping-center source agree on Phoenix. Distinguish Tempe and corroborate the legal identifier.",
    "holdout-books-magic": "The literary directory independently describes the Montague Street branch and its separate flagship. Verify the legal entity and branch scope.",
    "holdout-flyleaf": "The merchant site confirms the Chapel Hill street location. Obtain a registry identity and an independent source.",
    "holdout-barnes": "The merchant store finder shows multiple locations. The case query supplies no branch, office type or locality.",
    "holdout-fictional": "The test name was authored for this suite. Before sign-off, record exact-name and registry searches and the sources searched. Abstention applies to the documented search scope.",
}
LENS_DRAFT_SOURCES = (
    {
        "id": "lens-fresh-ch-15729236", "file": "cedar-ch-15729236-incorporation.pdf",
        "url": "https://find-and-update.company-information.service.gov.uk/company/15729236/filing-history/MzQyMTgzOTIxMmFkaXF6a2N4/document",
        "sha256": "1596d69d33b6692d772f1575e2e69a63cd8bcc206633047a0e4e20c1630cdf18",
        "page": 1, "language": "en", "jurisdiction": "GB", "scope": "Published certificate page",
        "proposed_fields": {"legal_name": "RENOVATE COMMUNITY REPAIR C.I.C.", "registration_number": "15729236",
                            "address": None, "issue_date": "2024-05-19", "expiry_date": None,
                            "issuing_authority": "Companies House"},
        "proposed_classification": "incorporation_certificate",
    },
    {
        "id": "lens-fresh-borme-435794", "file": "cedar-boe-2026-189-28.pdf",
        "url": "https://www.boe.es/borme/dias/2026/09/30/pdfs/BORME-A-2026-189-28.pdf",
        "sha256": "b1c4d6bbbe5ce8412b9fd4c63d3a76af58163f38e856e4165441fc49452f2707",
        "page": 1, "language": "es", "jurisdiction": "ES",
        "scope": "Whole publisher page, multiple unrelated legal entities. Review abstention when no target entity is supplied.",
        "proposed_fields": {"legal_name": None, "registration_number": None, "address": None, "expiry_date": None,
                            "issuing_authority": "Registro Mercantil"},
        "proposed_classification": "Reviewer to resolve ambiguity under the existing classification rubric.",
        "translation_anchors": [{"source": "Constitución", "expected": "Incorporation"},
                                {"source": "Domicilio", "expected": "Registered address"}],
    },
)
END_TO_END = (
    ("E2E-H01", "Spanish document and matching fields", "Vivero del Risco Azul LLC", "CS-81431",
     "560 Sendero de Prueba, Mesa, AZ 85201", "es", False, "verified"),
    ("E2E-H02", "Visually altered registration", "Mica Harbor Calibration LLC", "CS-81432",
     "194 Foundry Walk, Tacoma, WA 98402", "en", True, "resubmit"),
    ("E2E-H03", "Missing address and no credible public match", "Quartz Swallow Cartography LLC", "CS-81433",
     "31 Model Quay, Portland, OR 97205", "en", False, "more_evidence"),
    ("E2E-H04", "Grounded public address recovery", None, None, None, None, False, "verified"),
    ("E2E-H05", "Genuinely ambiguous operating address", None, None, None, None, False, "review"),
)


def json_at(path):
    return json.loads(path.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stage_lens_review(folder, sources):
    case_dir = folder / "cedarlens-documents"
    case_dir.mkdir()
    rows = []
    for source in LENS_DRAFT_SOURCES:
        original = (sources / source["file"]).read_bytes()
        if sha(original) != source["sha256"]:
            raise ValueError(f'The local original differs from the pinned source for {source["id"]}.')
        with pymupdf.open(stream=original, filetype="pdf") as pdf, pymupdf.open() as excerpt:
            page = source["page"] - 1
            excerpt.insert_pdf(pdf, from_page=page, to_page=page)
            payload = excerpt.tobytes(no_new_id=True)
        target = case_dir / f'{source["id"]}.pdf'
        target.write_bytes(payload)
        rows.append({**source, "status": "pending_independent_review", "document": str(target.relative_to(folder)),
                     "document_sha256": sha(payload), "input_preparation": "Single full publisher page copied into a test PDF."})
    return rows


def stage_end_to_end(folder):
    specimens = folder / "end-to-end-documents"
    specimens.mkdir(exist_ok=True)
    rows = []
    for cid, title, name, registry_id, street, lang, alteration, expected in END_TO_END:
        row = {"id": cid, "title": title, "expected_outcome": expected, "annotation_status": "pending_independent_review"}
        if not name:
            row.update(status="blocked", reason="Requires verified public identity, eligible evidence and source/decision sign-off.")
        else:
            spanish = lang == "es"
            profile = {"account_id": cid, "legal_name": name, "registration_number": registry_id, "address": street,
                       "expiry_date": "2029-12-30", "country": "US",
                       "requirement": "Business address" if spanish else "Business registration"}
            data = specimen_pdf({"id": cid, "specimen": {
                "heading": "Constancia de domicilio comercial" if spanish else "Registration certificate",
                "issuer": "Cedar State Business Registry", "language": lang, "legal_name": name,
                "registration_number": f"{registry_id[:-1]}9" if alteration else registry_id,
                "address": street if cid != "E2E-H03" else None,
                "expiry_date": profile["expiry_date"], "altered_registration": alteration,
            }})
            document = specimens / f"{cid}.pdf"
            document.write_bytes(data)
            row.update(status="blocked", provenance="New synthetic training specimen, created before model exposure.",
                       document=str(document.relative_to(folder)), document_sha256=sha(data), profile=profile,
                       reason="Independent approval of the specimen, expected fields and decision is pending.")
            if cid == "E2E-H03":
                row["reason"] = "Independent registry and public-search scope must be recorded before the abstention label is approved."
            if spanish:
                row["translation"] = {"source": "Constancia de domicilio comercial", "expected": "Business address certificate"}
        rows.append(row)
    return rows


def prepare_match_review(folder, snapshots):
    panel = json_at(DATA / "evaluations/cedarmatch-ambiguous-v0.3.json")
    case = next(row for row in panel["cases"] if row["case_id"] == "CM3-N11")
    provenance = case["provenance"]
    source = panel["sources"][provenance["source_id"]]
    payload = (snapshots / Path(source["snapshot"]).name).read_bytes()
    if sha(payload) != source["snapshot_sha256"]:
        raise ValueError("The local TEKenable snapshot differs from the frozen certificate.")
    with pymupdf.open(stream=payload, filetype="pdf") as pdf:
        page = pdf[provenance["snapshot_page"] - 1]
        page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).save(folder / "CM3-N11-review-page.png")
        has_text = bool(page.get_text().strip())
    review = {"case_id": case["case_id"], "source_sha256": sha(payload), "page": provenance["snapshot_page"],
              "proposed_transcription": case["document_value"], "merchant_submitted_value": case["merchant_submitted_value"],
              "original_text_layer_present": has_text, "image": "CM3-N11-review-page.png",
              "status": "awaiting_independent_transcription_review",
              "use": "Review the original page against the proposed transcription. Do not substitute the proposal for grounded evidence."}
    write_json(folder / "CM3-N11-review.json", review)
    return "CM3-N11-review.json"


def readiness(folder, *, phase1_snapshots=None, public_sources=None):
    folder.mkdir(parents=True, exist_ok=True)
    control = public_sources / "cedar-boe-2026-189-40.pdf" if public_sources else None
    packet(folder / "cedarguard", register_control=control)
    lens_drafts = stage_lens_review(folder, public_sources) if public_sources else []
    guard_files = ("blind-manifest.json", "reviewer-key.json")
    guard_root = folder / "cedarguard"
    guard = json_at(guard_root / guard_files[0])
    lens = json_at(DATA / "phase1/manifest.json")
    locate = json_at(DATA / "cedarlocate/golden_v1.json")
    match = json_at(DATA / "evaluations/cedarmatch-v04/holdout-evidence-audit.json")
    match_review = prepare_match_review(folder, phase1_snapshots) if phase1_snapshots else None
    lens_history, guard_history = (reconciled_report(agent)["holdout"]["configuration"]["rows"]
                                   for agent in ("lens", "guard"))
    locate_rows = [{**case, "status": "blocked", "review": SOURCES[case["id"]]} for case in locate["cases"]
                   if case["split"] == "holdout"]
    model, effort = routing_settings()
    snapshot = {
        "workflow_sha256": workflow_fingerprint(),
        "policy": read_json("policies")["version"],
        "models": model, "reasoning": effort,
        "contracts": {
            "lens": sha(json.dumps(extraction_contract(), sort_keys=True).encode()),
            "guard": sha(json.dumps(cedar_guard_contract(), sort_keys=True).encode()),
            "locate_benchmark_prompt": sha(PROMPT.encode()),
            "locate_integrated_prompt": sha((PROMPT + VERBATIM_EVIDENCE).encode()),
            "match": sha(json.dumps(cedarmatch_contract(), sort_keys=True).encode()),
        },
        "source_sha256": {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in (
            DATA / "phase1/manifest.json", DATA / "phase2/manifest.json", DATA / "cedarlocate/golden_v1.json",
            DATA / "cedarlocate_sources.json", DATA / "evaluations/cedarmatch-v04/holdout-evidence-audit.json",
            DATA / "golden_policy_v2_3.json", LOCATE_CAPABILITY, ROOT / "policy_validation.py",
            ROOT / "holdout_readiness.py", ROOT / "holdout_guard.py", ROOT / "guard_scoring.py",
        )},
        "guard_packet_sha256": {name: sha((guard_root / name).read_bytes()) for name in guard_files},
    }
    report = {
        "version": VERSION,
        "approval_state": "draft_pending_independent_review_and_code_freeze",
        "snapshot": snapshot,
        "suites": {
            "cedarlens": {
                "historical_completed": len(lens_history), "independent_ready": 0, "draft_candidates": lens_drafts,
                "cases": [{**case, "status": "historical_only", "reason": "Previously run and discussed; no new independent cohort."}
                          for case in lens["cases"] if case["split"] == "holdout"],
            },
            "cedarguard": {
                "historical_completed": len(guard_history), "independent_ready": 0, "planned_routes": ROUTES,
                "case_count": len(guard["cases"]), "reviewer_key": "cedarguard/reviewer-key.json",
                "reason": "Independently inspect every pair and validate the publisher control before sign-off.",
                "publisher_control": {**REGISTER_CONTROL, "staged": control is not None},
            },
            "cedarlocate": {
                "historical_completed": 0, "independent_ready": 0, "cases": locate_rows,
                "max_search_calls_per_attempt": SEARCH_CALLS, "max_attempts_per_case": 2,
            },
            "cedarmatch": {
                "historical_completed": 0, "independent_ready": 0,
                "cases": [{**row, "status": "blocked"} for row in match["rows"]],
                "python_baseline": match["python_baseline"], "model_results": None, "review_supplement": match_review,
            },
            "end-to-end": {"historical_completed": 0, "independent_ready": 0, "cases": stage_end_to_end(folder)},
        },
    }
    guard_count = len(guard["cases"])
    report["suites"]["cedarguard"]["plan"] = {
        "harness": "python -m kyb.holdout_guard dry-run <packet>/cedarguard --output <new-file>",
        "estimated_primary_calls": guard_count * len(ROUTES),
        "estimated_primary_cost_usd": round(guard_count * (0.00762218 + 0.00596188), 2),
        "scoring": "Two-level CedarGuard business-risk scoring. Keep failures in their class denominators.",
    }
    report["suites"]["cedarlocate"]["plan"] = {
        "harness": "python -m kyb.cedarlocate_eval prepare-holdout",
        "estimated_primary_calls": len(locate_rows), "estimated_primary_cost_usd": 0.08,
        "scoring": "Grade discovery and cited claim support separately. Use deterministic matching and policy checks for disposition.",
    }
    report["suites"]["cedarlens"]["plan"] = {
        "harness": "python -m unittest discover -s kyb/tests -p test_phase1_eval.py",
        "estimated_primary_calls": 5, "estimated_primary_cost_usd": 0.08,
        "scoring": "Frozen field extraction, source classification and translation rubrics. Independent grader review is pending.",
    }
    report["suites"]["cedarmatch"]["plan"] = {
        "harness": "python -m kyb.cedarmatch_audit --holdout --snapshot-dir <pinned-publisher-snapshots>",
        "estimated_primary_calls": len(match["rows"]), "estimated_primary_cost_usd": 0.001,
        "scoring": "Use identical source-grounded cases for Python-only and assisted outcomes. Keep uncovered cases separate.",
    }
    report["suites"]["end-to-end"]["plan"] = {
        "harness": "python -m unittest kyb.tests.test_lab_final kyb.tests.test_kyb.GateTests kyb.tests.test_address_policy",
        "estimated_primary_calls": "Two stages per early stop, up to four per case plus eligible web-search calls.",
        "estimated_primary_cost_usd_range": [0.12, 0.18],
        "scoring": "Exact disposition, incorrect approvals or failures, appropriate or unnecessary review, coverage, latency and cost.",
    }
    write_json(folder / "readiness.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--phase1-snapshots", type=Path, help="Optional original publisher directory for TEKenable review.")
    parser.add_argument("--public-sources", type=Path, help="Directory containing the pinned public originals.")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new directory to preserve the previous review packet.")
    readiness(args.out, phase1_snapshots=args.phase1_snapshots, public_sources=args.public_sources)


if __name__ == "__main__":
    main()
