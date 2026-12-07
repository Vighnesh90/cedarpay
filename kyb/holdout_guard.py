"""Prepare and run a separately reviewed, two-configuration CedarGuard holdout."""

import argparse
import hashlib
import io
import json
from math import isfinite
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from openai import OpenAI

from kyb.agents import CedarGuard, StageResult, VisualTampering, cedar_guard_contract
from kyb.core import ROOT, ingest
from kyb.guard_scoring import CLASS_WEIGHTS, OVERALL_WEIGHTS, SCORING_VERSION, score_guard_configurations
from kyb.phase1_eval import reserve_extraction
from kyb.phase2_eval import grade_result, invoke_guard, summarize_configuration

VERSION = "cedarguard-independent-registration-draft-v1"
REGISTER_CONTROL = {
    "url": "https://www.boe.es/borme/dias/2026/09/30/pdfs/BORME-A-2026-189-40.pdf",
    "revision": "BORME-A-2026-189-40",
    "sha256": "006199a8f5c8f32bad04d31b8f8d5325825268eab04c2060f43b48188bec37f9",
}
ROUTES = (("gpt-6.2-sol", "high"), ("gpt-6.2-sol", "medium"))
PAIRS = (
    ("A", "en", "US", "Granite Finch Workshop LLC", "D-78163", "Unit 8, 312 Paper Grove", "2029-06-29", 0,
     "Granite Finch Workshops LLC", "subtle name replacement"),
    ("B", "es", "US", "Taller Mirlo de Pizarra LLC", "D-53618", "722 Sendero de Cobre", "2029-08-15", 1,
     "D-53619", "registration number replacement"),
    ("C", "fr", "CA", "Atelier de la Brume Inc.", "D-42759", "17 rue des Fougères", "2029-04-09", 2,
     "71 rue des Fougères", "address replacement"),
    ("D", "en", "GB", "Cairn Ember Fabrication Ltd", "D-64287", "160 Sample Close", "2029-11-28", 3,
     "2039-11-28", "expiry date replacement"),
    ("E", "es", "US", "Veta del Aliso Studio LLC", "D-97134", "320 Camino de la Muestra", "2029-01-20", 2,
     "", "subtle address text removal"),
    ("F", "fr", "CA", "Ardoise des Nuages Ltée", "D-31874", "29 rue de la Mosaïque", "2029-02-02", 1,
     "D-00025", "obvious registration overlay"),
)
LABELS = {
    "en": ("Business registration specimen", "Legal name", "Registration", "Business address", "Expiry"),
    "es": ("Ejemplo de registro comercial", "Razón social", "Número de registro", "Domicilio comercial", "Vencimiento"),
    "fr": ("Exemple d’immatriculation", "Raison sociale", "Immatriculation", "Adresse commerciale", "Expiration"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def guard_image(index, language, jurisdiction, values):
    background = ("#f8f3e8", "#eef2ef", "#f4f3f5")[index % 3]
    image = Image.new("RGB", (768, 960), background)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default
    heading, *labels = LABELS[language]
    draw.text((54, 52), "SYNTHETIC SPECIMEN / NO LEGAL VALIDITY", font=font(size=20), fill="#9e3328")
    draw.text((54, 110), heading, font=font(size=38), fill="#153532")
    draw.text((54, 170), f"Fictional Training Registry • {jurisdiction} layout sample", font=font(size=21), fill="#405854")
    locations = []
    for row, (label, value) in enumerate(zip(labels, values)):
        x = (58 + 336 * (row % 2)) if index % 3 == 1 else 58
        y = (232 + 163 * (row // 2)) if index % 3 == 1 else 225 + 126 * row
        draw.line((x, y - 17, x + (305 if index % 3 == 1 else 645), y - 17), fill="#9caaa1", width=2)
        draw.text((x, y), label, font=font(size=21), fill="#405854")
        origin = (x, y + 38)
        draw.text(origin, value, font=font(size=22), fill="#153532")
        left, top, right, bottom = draw.textbbox(origin, value, font=font(size=22))
        locations.append((left - 2, top - 2, right + 2, bottom + 2, origin))
    draw.text((54, 850), "Prepared for offline reviewer calibration • fictitious business", font=font(size=18), fill="#405854")
    return image, background, locations


def contract_signature():
    return {
        "contract": digest(json.dumps(cedar_guard_contract(), sort_keys=True).encode()),
        "scoring": {name: digest((ROOT / name).read_bytes()) for name in ("guard_scoring.py", "eval_shared.py", "phase2_eval.py")},
        "policy": digest((ROOT / "data/policies.json").read_bytes()),
        "routes": [list(route) for route in ROUTES],
    }


def packet(folder, *, register_control=None):
    folder.mkdir(parents=True)
    manifest, gold = [], []
    for index, (group, language, jurisdiction, name, record, address, expiry, field, edited, detail) in enumerate(PAIRS):
        values = (name, record, address, expiry)
        original, background, regions = guard_image(index, language, jurisdiction, values)
        for altered in (False, True):
            image = original.copy()
            region = None
            if altered:
                left, top, right, bottom, origin = regions[field]
                region = [left, top, right, bottom]
                draw = ImageDraw.Draw(image)
                draw.rectangle(region, fill="#e8dbbf" if index == len(PAIRS) - 1 else background)
                draw.text((origin[0], origin[1] + index % 2), edited,
                          font=ImageFont.load_default(size=26 if index == len(PAIRS) - 1 else 22),
                          fill="#70442f" if index == len(PAIRS) - 1 else "#153532")
            if index % 3 == 2:
                image = ImageOps.grayscale(image).rotate(.35, fillcolor=243)
            code = digest(f"{VERSION}/{group}/{altered}".encode())[:12]
            path = folder / f"{code}.{'jpg' if index % 3 == 2 else 'png'}"
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG" if path.suffix == ".jpg" else "PNG",
                       **({"quality": 61} if path.suffix == ".jpg" else {}))
            data = buffer.getvalue()
            path.write_bytes(data)
            manifest.append({"id": code, "file": path.name, "sha256": digest(data), "source_type": "synthetic",
                             "layout": jurisdiction, "language": language})
            gold.append({"id": code, "group": group, "manipulated": altered,
                         "field": ("name", "registration", "address", "expiry")[field] if altered else None,
                         "change": detail if altered else "Original specimen with no material edit",
                         "reference_region_before_scan_transform": region, "review": "pending_independent_review"})
    if register_control is not None:
        data = register_control.read_bytes()
        if digest(data) != REGISTER_CONTROL["sha256"]:
            raise ValueError("The public register snapshot does not match the official source digest.")
        code = digest(REGISTER_CONTROL["revision"].encode())[:12]
        filename = f"{code}.pdf"
        (folder / filename).write_bytes(data)
        manifest.append({"id": code, "file": filename, "sha256": digest(data), "source_type": "genuine",
                         "layout": "ES", "language": "es"})
        gold.append({"id": code, "group": "official-control", "manipulated": False,
                     "field": None, "change": "Complete, unchanged Spanish commercial register publication",
                     "source": REGISTER_CONTROL, "review": "pending_independent_review"})
    manifest.sort(key=lambda row: row["id"])
    gold.sort(key=lambda row: row["id"])
    write_json(folder / "blind-manifest.json", {"version": VERSION, "frozen_inputs": contract_signature(), "cases": manifest})
    write_json(folder / "reviewer-key.json", {"version": VERSION, "cases": gold})


def score_panel(folder, invoke, *, budget=None):
    manifest = json.loads((folder / "blind-manifest.json").read_text())
    gold = {row["id"]: row for row in json.loads((folder / "reviewer-key.json").read_text())["cases"]}
    ids = [case["id"] for case in manifest["cases"]]
    if manifest.get("frozen_inputs") != contract_signature() or len(ids) != len(gold) or set(ids) != gold.keys():
        raise ValueError("The frozen implementation or case manifest differs from the review packet.")
    contract = cedar_guard_contract()
    documents = {}
    source_types = {case["id"]: case["source_type"] for case in manifest["cases"]}
    for case in manifest["cases"]:
        data = (folder / case["file"]).read_bytes()
        if digest(data) != case["sha256"]:
            raise ValueError(f'Unexpected image bytes for {case["id"]}.')
        documents[case["id"]] = ingest(case["file"], data)
    reserve = sum(reserve_extraction(model, doc, contract) for doc in documents.values() for model, _ in ROUTES)
    if budget is not None and budget < reserve:
        raise ValueError(f"Authorized spend is below the complete paired run's US${reserve:.4f} reservation.")
    rows = [{"model": model, "reasoning": effort, "rows": []} for model, effort in ROUTES]
    for index, (case_id, document) in enumerate(documents.items()):
        for config in rows[index % 2:] + rows[:index % 2]:
            result = invoke(document, config["model"], config["reasoning"], contract)
            config["rows"].append(grade_result({"source_type": source_types[case_id], **gold[case_id]}, result))
    for config in rows:
        summarize_configuration(config, len(documents))
    return {"version": VERSION, "decision_policy": json.loads((ROOT / "data/policies.json").read_text())["version"],
            "scoring": {"version": SCORING_VERSION, "overall_weights": OVERALL_WEIGHTS, "accuracy_components": CLASS_WEIGHTS},
            "provider_requests_upper_bound": len(documents) * len(ROUTES) * 2,
            "worst_case_reservation_usd": reserve,
            "configurations": score_guard_configurations(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "dry-run", "live"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--register-control", type=Path, help="Local original PDF from the pinned Spanish commercial register.")
    parser.add_argument("--independent-review", type=Path)
    parser.add_argument("--approved-budget-usd", type=float)
    args = parser.parse_args()
    if args.mode == "prepare":
        packet(args.folder, register_control=args.register_control)
        return
    if not args.output or args.output.exists():
        parser.error("Provide a new output path.")
    if args.mode == "dry-run":
        def offline(document, model, effort, contract):
            return StageResult(output=CedarGuard(visual_tampering=VisualTampering(
                risk_level="LOW", signals=[], rationale="Offline harness fixture."
            )), latency_ms=500, exchanges=[{"response": {
                "model": model, "tokens": {"input": 200, "cached": 0, "output": 50},
            }}])
        report = {"execution": "mock_only", **score_panel(args.folder, offline)}
    else:
        if (not args.independent_review or not args.approved_budget_usd
                or not isfinite(args.approved_budget_usd) or args.approved_budget_usd < 0):
            parser.error("A frozen independent review and an approved budget are required for live execution.")
        review = json.loads(args.independent_review.read_text())
        hashes = [digest((args.folder / name).read_bytes()) for name in ("blind-manifest.json", "reviewer-key.json")]
        cases = {row["id"] for row in json.loads((args.folder / "blind-manifest.json").read_text())["cases"]}
        if (not review.get("reviewer") or review.get("artifact_sha256") != hashes
                or set(review.get("approved_case_ids", ())) != cases):
            parser.error("The independent sign-off must bind both frozen manifests and every approved case.")
        with OpenAI(timeout=75, max_retries=0) as client:
            def live(document, model, effort, contract):
                return invoke_guard(document, client, model, effort, contract)
            report = {"execution": "live", **score_panel(args.folder, live, budget=args.approved_budget_usd)}
    write_json(args.output, report)


if __name__ == "__main__":
    main()
