"""Review the frozen v0.4 CedarMatch references and route them without inference."""

import hashlib
import json
import re
from collections import Counter
from datetime import date

from kyb.agents import Agent1Field, Extraction, SemanticInput, StageResult, validation_input
from kyb.cedarmatch import PASS_STATES, grounded_excerpt, run_hybrid
from kyb.core import ROOT, compare, ingest

BUNDLE = ROOT / "data" / "evaluations" / "cedarmatch-v04"
VERSION = "cedarpay-cedarmatch-ambiguous-v0.4.0"
HOLDOUT_SHA256 = "08252a2b327fe94560939a07042b1b08748b7705a0f3a468a721a9d786d45b26"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load_bundle(directory):
    bundle = {}
    hashes = {}
    for name in ("golden-development", "source-register", "answer-key"):
        data = (directory / f"{name}.json").read_bytes()
        bundle[name] = json.loads(data)
        hashes[name] = digest(data)
        if bundle[name]["dataset_version"] != VERSION:
            raise ValueError(f"Incompatible dataset version in {name}.")
    return bundle, hashes


def unique_records(rows, key):
    lookup = {row[key]: row for row in rows}
    if len(lookup) != len(rows):
        raise ValueError(f"Duplicate {key}.")
    return lookup


def terms(value):
    return re.findall(r"[\w]+", value.casefold())


def token_positions(text, phrase):
    target = terms(phrase)
    if not target:
        return set()
    size = len(target)
    return {position for start in range(len(text) - size + 1) if text[start:start + size] == target
            for position in range(start, start + size)}


def reference_decision(case, label, record, sources):
    """Check cited material components and derive a label before running the application."""
    item = case["reference_handoff"]
    original = record["registry_fields"][item["name"]]
    merchant = case["merchant_value"]
    if item["value"] != original:
        raise ValueError(f'{case["case_id"]} does not preserve the registry value.')
    identity_pair = None
    if corroborated := label.get("corroborating_source_id"):
        secondary = sources[corroborated]
        secondary_value = secondary["registry_fields"][item["name"]]
        identity_pair = (record["registry_fields"]["registration_number"],
                         secondary["registry_fields"]["registration_number"])
        if identity_pair[0] == identity_pair[1] or terms(secondary_value) != terms(merchant):
            raise ValueError(f'{case["case_id"]} is missing the cited separate registry record.')
    if any(pair["component"] == "registered alternate" for pair in label["components"]):
        original = record["registry_fields"]["alternate_legal_name"]
        if not token_positions(terms(item["evidence"]["snippet"]),
                               "Alternate registered legal name for the same company number " + original):
            raise ValueError("The alternate name is absent from the benchmark handoff.")
    spans = (terms(original), terms(merchant))
    covered = [set(), set()]
    aligned = []
    for pair in label["components"]:
        excerpts = pair["source_text"], pair["merchant_text"]
        meanings = pair["source_meaning"], pair["merchant_meaning"]
        if pair["component"] == "registered identity" and meanings != identity_pair:
            raise ValueError(f'{case["case_id"]} uses uncited identity numbers.')
        if not any(excerpts) or any((excerpt is None) != (meaning is None)
                                    for excerpt, meaning in zip(excerpts, meanings)):
            raise ValueError(f'{case["case_id"]} has an invalid component mapping.')
        for idx, excerpt in enumerate(excerpts):
            positions = token_positions(spans[idx], excerpt or excerpts[1 - idx])
            if bool(positions) != (excerpt is not None):
                raise ValueError(f'{case["case_id"]} has an unverified {pair["component"]} span.')
            covered[idx].update(positions)
        aligned.append(meanings[0] == meanings[1])
    outcome = "match" if aligned and all(aligned) else "mismatch"
    if outcome == "match" and any(len(indices) != len(span) for indices, span in zip(covered, spans)):
        raise ValueError(f'{case["case_id"]} leaves material text unreviewed.')
    if outcome != label["expected_outcome"] or not label["rationale"].strip():
        raise ValueError(f'{case["case_id"]} failed its independent reference check.')
    return outcome


def verify_holdout(panel, directory):
    holdout = panel["holdout"]
    frozen = (directory / holdout["frozen_file"]).read_bytes()
    if digest(frozen) != HOLDOUT_SHA256 or holdout["file_sha256"] != HOLDOUT_SHA256:
        raise ValueError("The frozen v0.3 holdout reference changed.")
    reserved = [row for row in json.loads(frozen)["cases"] if row["split"] == "holdout"]
    if len(reserved) != 6 or [row["case_id"] for row in reserved] != holdout["case_ids"]:
        raise ValueError("The six original holdout IDs must remain reserved.")
    reserved_groups = {row["source_company_group"] for row in reserved}
    if reserved_groups & {row["source_company_group"] for row in panel["cases"]}:
        raise ValueError("A development case crosses into a reserved company group.")
    return holdout


def verify_sources(directory, sources):
    documents = {}
    for source_id, record in sources.items():
        snapshot = directory / record["snapshot"]
        raw = snapshot.read_bytes()
        if digest(raw) != record["snapshot_sha256"]:
            raise ValueError(f"Source snapshot failed its digest check: {source_id}.")
        doc = ingest(snapshot.name, raw)
        source_lines = doc.source_text(record["snapshot_page"]).splitlines()
        fields = record["registry_fields"]
        if any(value not in source_lines for value in fields.values()):
            raise ValueError(f"Reference facts are missing from the complete source lines: {source_id}.")
        if record["source_type"] == "controlled_fictional_document":
            if "FICTIONAL TEST DOCUMENT" not in source_lines or record["source_url"]:
                raise ValueError(f"Fictional source is missing a visible label: {source_id}.")
        elif record["source_type"] == "official_public_record":
            captured = record["captured_fields"]
            official_host = ("https://find-and-update.company-information.service.gov.uk/company/"
                             if source_id.startswith("ch-") else "https://data.oregon.gov/resource/")
            if not record["source_url"].startswith(official_host) or not re.fullmatch(
                    r"[0-9a-f]{64}", record["raw_response_sha256"]):
                raise ValueError(f"Source provenance is incomplete: {source_id}.")
            if source_id.startswith("ch-"):
                authoritative = (captured["h1"], captured["company-number"].split()[-1], captured["roa-address"])
            else:
                authoritative = (captured["business_name"], captured["registry_number"],
                                 " ".join(captured[name] for name in ("address", "address_continued", "city", "state", "zip")
                                          if captured.get(name)))
            if authoritative != (fields["legal_name"], fields["registration_number"], fields["address"]):
                raise ValueError(f"The rendition changed an official field: {source_id}.")
        else:
            raise ValueError(f"Unknown source type: {source_id}.")
        documents[source_id] = doc
    return documents


def audit_case(case, expected, record, doc, *, invoke=None):
    """Pass a reference extraction through the same CedarMatch entry point as the application."""
    item = Agent1Field.model_validate(case["reference_handoff"], strict=True)
    if item.evidence.page != record["snapshot_page"] or not grounded_excerpt(item, doc):
        raise ValueError(f'Application evidence gate rejected {case["case_id"]}.')
    field = item.name
    policy = {"requirements": {"benchmark": {"fields": [field]}}}
    profile = {"requirement": "benchmark", field: case["merchant_value"]}
    extraction = Extraction(language="en", fields=[item], translation_uncertainty=None)
    context = validation_input(policy, profile, extraction, doc, None)
    requests = []

    def capture(payload):
        SemanticInput.model_validate(payload, strict=True)
        if payload != {"ambiguous_fields": [{"field": field, "merchant_value": case["merchant_value"],
                                            "document_value": item.value, "source_excerpt": item.evidence.snippet}]}:
            raise ValueError("The candidate payload differs from the approved evidence-only contract.")
        requests.append(payload)
        return invoke(payload) if invoke else StageResult(error="Offline routing probe. No inference requested.")

    result = run_hybrid(context, doc, date.fromisoformat("2026-12-07"), capture)
    route = result.tool_result["fields"][0]["route"]
    if len(requests) != int(route == "ambiguous"):
        raise ValueError(f'Runtime and routing disagree for {case["case_id"]}.')
    python = "match" if compare(field, item.value, case["merchant_value"]) in PASS_STATES else "mismatch"
    row = {
        "case_id": case["case_id"], "field": field, "expected": expected, "python": python,
        "source_id": case["source_id"], "source_type": record["source_type"], "route": route,
        "semantic_payload_sha256": digest(json.dumps(requests[0], sort_keys=True, ensure_ascii=False).encode())
        if requests else None,
        "local_check_correct": route == expected if not requests else None,
    }

    return (row, result) if invoke else row


def accuracy(rows):
    total = len(rows)
    correct = sum(row["python"] == row["expected"] for row in rows)
    return {
        "correct": correct, "total": total, "accuracy": correct / total if total else None,
        "false_accepts": sum(row["python"] == "match" and row["expected"] == "mismatch" for row in rows),
        "false_rejects": sum(row["python"] == "mismatch" and row["expected"] == "match" for row in rows),
    }


def audit(directory=BUNDLE):
    bundle, hashes = load_bundle(directory)
    panel, key = bundle["golden-development"], bundle["answer-key"]
    holdout = verify_holdout(panel, directory)
    sources = unique_records(bundle["source-register"]["records"], "source_id")
    cases = unique_records(panel["cases"], "case_id")
    labels = unique_records(key["cases"], "case_id")
    if len(cases) != 18 or cases.keys() != labels.keys():
        raise ValueError("Every development case requires one separate answer.")
    documents = verify_sources(directory, sources)
    rows = []
    for case_id, case in cases.items():
        if case["split"] != "model_comparison" or "expected_outcome" in case:
            raise ValueError("Development inputs must stay separate from holdout and labels.")
        source_id = case["source_id"]
        label = reference_decision(case, labels[case_id], sources[source_id], sources)
        rows.append(audit_case(case, label, sources[source_id], documents[source_id]))
    matrix = [
        {"field": field, "expected": label, "total": len(subset),
         "python_correct": sum(row["python"] == label for row in subset),
         "ai_eligible": sum(row["route"] == "ambiguous" for row in subset),
         "local_match": sum(row["route"] == "match" for row in subset),
         "local_mismatch": sum(row["route"] == "mismatch" for row in subset)}
        for field in ("legal_name", "address") for label in ("match", "mismatch")
        if (subset := [row for row in rows if row["field"] == field and row["expected"] == label])
    ]
    if len(matrix) != 4 or any(not row["ai_eligible"] for row in matrix):
        raise ValueError("All four field and expected-label groups must have AI-eligible cases.")
    if sum(row["expected"] == "match" for row in rows) != 9:
        raise ValueError("The revised development panel must be class balanced.")
    return {
        "dataset_version": VERSION, "bundle_sha256": hashes,
        "status": "offline_validated_awaiting_review", "holdout": holdout,
        "python_baseline": accuracy(rows),
        "python_baseline_for_ai_eligible_cases": accuracy([row for row in rows if row["route"] == "ambiguous"]),
        "source_mix": dict(Counter(row["source_type"] for row in rows)),
        "routes": dict(Counter(row["route"] for row in rows)),
        "matrix": matrix, "cases": rows,
        "evidence_gate_failures": 0, "api_requests": 0, "api_cost_usd": 0.0,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
