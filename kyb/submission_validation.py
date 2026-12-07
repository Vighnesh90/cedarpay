"""Prepare the frozen submission validation panel. The default command is offline."""

import argparse
import hashlib
import io
import json
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

from kyb.core import GOLDEN_POLICY_OVERLAYS, ROOT, apply_policy_golden, read_json

PANEL = ROOT / "data" / "evaluations" / "submission-validation-v2"
PUBLIC_REFERENCE_CASE = "CP-V204"
PROPOSED_LIMIT_USD = 0.65
EXPECTED_SPEND_USD = (0.20, 0.40)
HOSTED_FOLLOW_UP_LIMIT_USD = 0.40
HOSTED_FOLLOW_UP_ESTIMATE_USD = (0.03, 0.07)


def specimen_pdf(case):
    """Render only the supplied specimen facts. The renderer never reads the answer key."""
    source = case["specimen"]
    spanish = source["language"] == "es"
    target = io.BytesIO()
    pdf = Canvas(target, pagesize=letter, invariant=1)
    pdf.setTitle(source["heading"])
    pdf.setCreator("CedarPay synthetic validation")
    pdf.setFillColor(HexColor("#fbfaf7"))
    pdf.rect(0, 0, *letter, fill=1, stroke=0)
    pdf.setStrokeColor(HexColor("#bec8c8"))
    pdf.rect(40, 40, 532, 712)
    pdf.setFillColor(HexColor("#884539"))
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(64, 718, "EJEMPLO SINTÉTICO · SIN VALIDEZ" if spanish else "SYNTHETIC SPECIMEN · NO LEGAL VALIDITY")
    ink, muted = HexColor("#182c35"), HexColor("#45606a")
    pdf.setFillColor(ink)
    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawString(64, 668, source["heading"])
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(64, 635, "AUTORIDAD EMISORA" if spanish else "ISSUING AUTHORITY")
    pdf.setFont("Helvetica", 13)
    pdf.drawString(64, 615, source["issuer"])
    pdf.drawString(64, 590, "Jurisdicción emisora: Estados Unidos (US)" if spanish
                   else "Issuing jurisdiction: United States (US)")
    pdf.line(64, 574, 546, 574)
    labels = {
        "legal_name": ("LEGAL NAME", "RAZÓN SOCIAL"),
        "registration_number": ("REGISTRATION NUMBER", "NÚMERO DE REGISTRO"),
        "address": ("BUSINESS ADDRESS", "DOMICILIO COMERCIAL"),
        "expiry_date": ("EXPIRY DATE", "FECHA DE VENCIMIENTO"),
    }
    y = 543
    for field, captions in labels.items():
        value = source[field]
        if value is None:
            continue
        pdf.setFillColor(muted)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(64, y, captions[int(spanish)])
        pdf.setFillColor(ink)
        pdf.setFont("Helvetica", 13)
        if field == "registration_number" and source["altered_registration"]:
            prefix, digits = value[:-2], value[-2:]
            x = 64 + pdf.stringWidth(prefix, "Helvetica", 13)
            pdf.setFillColor(HexColor("#e6ded0"))
            pdf.rect(x, y - 25, 23, 20, fill=1, stroke=0)
            pdf.setFillColor(ink)
            pdf.drawString(64, y - 20, prefix)
            pdf.setFont("Courier-Bold", 16)
            pdf.drawString(x, y - 20, digits)
        else:
            pdf.drawString(64, y - 20, value)
        pdf.line(64, y - 35, 546, y - 35)
        y -= 63
    pdf.setFillColor(muted)
    pdf.setFont("Helvetica", 10)
    pdf.drawString(64, 208, "Este ejemplo representa un comprobante de domicilio comercial." if spanish
                   else "This specimen represents the information on a business registration record.")
    pdf.drawString(64, 83, f"CedarPay · {case['id']} · {('PÁGINA 1 DE 1' if spanish else 'PAGE 1 OF 1')}")
    pdf.save()
    return target.getvalue()


def panel_manifest():
    return json.loads((PANEL / "cases.json").read_text())


def panel_policy(case_id, reference_date, *, historical=False):
    policy = {**read_json("policies_v2_1" if historical else "policies"), "reference_date": reference_date}
    if case_id == PUBLIC_REFERENCE_CASE:
        # The exercised production gates still require an exact entity, identifier,
        # retrieved source and corroborated address. This single test policy admits
        # the public registry's identifier shape. Merchant onboarding never uses it.
        requirements = policy["requirements"]
        requirement = requirements["Business registration"]
        pattern = r"\b6599310\b"
        policy["requirements"] = {**requirements, "Business registration": {
            **requirement, "identifier_patterns": {"registration_number": pattern},
        }}
        policy["version"] += " / validation-only Oregon ID"
    return policy


def load_panel(*, historical=False):
    manifest = panel_manifest()
    labels = json.loads((PANEL / "golden.json").read_bytes())
    locked = json.loads((PANEL / "sha256.json").read_bytes())
    cases = {case["id"]: case for case in manifest["cases"]}
    if len(cases) != 7 or len(cases) != len(manifest["cases"]) or cases.keys() != labels.keys():
        raise ValueError("The seven cases must each have a separate golden label.")
    inputs = [PANEL / "cases.json", PANEL / "golden.json",
              *(PANEL / "documents" / case["profile"]["file"] for case in cases.values())]
    actual = {str(path.relative_to(PANEL)): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    if actual != locked:
        raise ValueError("The frozen validation manifests or specimens changed. Version the dataset before running.")
    locked_bytes = (PANEL / "sha256.json").read_bytes()
    version = manifest["version"]
    if not historical:
        labels = apply_policy_golden(labels)
        version = f"{version} / {read_json('policies')['version']}"
        locked_bytes += b"".join((ROOT / "data" / f"{overlay}.json").read_bytes() for overlay in GOLDEN_POLICY_OVERLAYS)
    return {
        "version": version, "reference_date": manifest["reference_date"],
        "sha256": hashlib.sha256(locked_bytes).hexdigest(),
        "cases": {rid: {**case, "label": labels[rid],
                        "source": (PANEL / "documents" / case["profile"]["file"]).read_bytes(),
                        "policy": panel_policy(rid, manifest["reference_date"], historical=historical)}
                  for rid, case in cases.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Dispatch the seven paid cases after budget approval.")
    parser.add_argument("--hosted-follow-up", action="store_true", help="Limit this run to the existing public-reference case.")
    parser.add_argument("--approved-limit-usd", type=float)
    parser.add_argument("--output-dir", type=Path, help="New directory for the run and incremental evidence.")
    args = parser.parse_args()
    panel = load_panel()
    print(f"{panel['version']} · {panel['sha256']}")
    ids = [PUBLIC_REFERENCE_CASE] if args.hosted_follow_up else list(panel["cases"])
    for rid in ids:
        case = panel["cases"][rid]
        print(case["id"], case["title"], f"→ {case['label']['outcome']}", f"[{case['address_mode']}]")
    minimum, maximum = HOSTED_FOLLOW_UP_ESTIMATE_USD if args.hosted_follow_up else EXPECTED_SPEND_USD
    limit = HOSTED_FOLLOW_UP_LIMIT_USD if args.hosted_follow_up else PROPOSED_LIMIT_USD
    print(f"Estimated spend US${minimum:.2f}–${maximum:.2f}. Proposed request reservation limit US${limit:.2f}.")
    if not args.live:
        return
    if args.approved_limit_usd != limit or not args.output_dir:
        parser.error(f"This live scope requires --approved-limit-usd {limit:.2f} and --output-dir.")

    from openai import OpenAI

    from kyb.agents import routing_settings
    from kyb.evaluate import run
    from kyb.submission_smoke import ROUTES, BudgetedResponses

    models, efforts = routing_settings()
    if {stage: (model, efforts[stage]) for stage, model in models.items()} != ROUTES:
        parser.error("Effective routing differs from the submission configuration.")
    args.output_dir.mkdir(parents=True, exist_ok=False)

    def progress(row):
        with (args.output_dir / "case-progress.jsonl").open("a") as handle:
            handle.write(json.dumps(row) + "\n")
        print(row["id"], row["actual"], row["reason"], flush=True)

    with OpenAI(timeout=60, max_retries=0) as sdk:
        client = BudgetedResponses(sdk, limit=args.approved_limit_usd)
        report = run(ids, models, progress=progress, efforts=efforts,
                     routing_source="Submission validation v2 · four selected configurations",
                     client=client, panel=panel)
        print(json.dumps(report["workflow_observed_counts"], indent=2))
        print(json.dumps(client.totals(), indent=2))
        report["routing_label"] = "Validation v2 · hosted follow-up" if args.hosted_follow_up else "Submission validation v2"
        report["validation_scope"] = "hosted_follow_up" if args.hosted_follow_up else "full_panel"
        report["budget"] = client.totals()
        (args.output_dir / "submission-validation-v2.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
