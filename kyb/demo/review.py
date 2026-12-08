"""Policy-aware reviewer attestations, evidence capture and audit history."""

import re
from dataclasses import replace
from types import SimpleNamespace

from kyb.agents import Evidence, directory_lookup
from kyb.cedarmatch import route_field
from kyb.core import (compare, contains_phrase, document_header, field_evidence_supported, incomplete_pagination,
                      integrity_replacement_required, issuer_caption,
                      normalized, parse_source_date, policy_reference_date, record_event, review_case, source_expiry)
from kyb.demo.execution import as_mapping
from kyb.demo.state import (AFTER, BEFORE, DOCUMENT_EVIDENCE, FIELDS, POLICY, REPLACEMENT_REASONS, REVIEWER, SCENARIOS,
                            fixture_intake, now)

MATCH = {"Exact match", "Normalized match"}
CHECK_LABELS = {
    "document": "Eligibility and visual inspection",
    "fields": "Transcription and comparison",
    "translation": "Translation reviewed",
    "research": "Address evidence established",
}


def document_config(case):
    return POLICY["requirements"][case.intake.profile["requirement"]]


def match_check_identity(case):
    """Derive query fields from the original text, after the reviewer attests to them."""
    answers = case.checks.get("manual_matches", {})
    if (answers.get("address") != "Missing from document" or
            answers.get("expiry_date") != "No — document is valid." or
            any(answers.get(field) != "Matches" for field in ("legal_name", "registration_number"))):
        return {}
    doc = case.intake.document
    readings = {}
    for field in ("legal_name", "registration_number"):
        for page in range(1, doc.pages + 1):
            value = next((line.strip() for line in doc.source_text(page).splitlines()
                          if compare(field, line.strip(), case.intake.profile[field]) in MATCH), None)
            if value:
                readings[field] = value
                readings[f"{field}_page"] = page
                break
    if len(readings) != 4:
        return {}
    expiry, _ = source_expiry("\n".join(doc.source_text(page) for page in range(1, doc.pages + 1)))
    if not expiry:
        return {}
    return {**readings, "expiry_date": expiry.isoformat(), "address_absent": True}


def registry_query(case):
    fields = (match_check_identity(case) if case.workflow == BEFORE and "manual_matches" in case.checks
              else case.checks.get("fields", {}))
    inspection = case.checks.get("document", {})
    config = document_config(case)
    if (not fields.get("address_absent") or fields.get("address") or not config.get("allow_address_lookup")
            or not inspection.get("confirmed") or inspection.get("kind") not in config["types"]
            or inspection.get("issuer") not in config["issuers"] or inspection.get("jurisdiction") not in config["jurisdictions"]
            or inspection.get("visual") != "No unresolved visual concerns"):
        return None
    keys = ("legal_name", "registration_number", "expiry_date")
    if any(compare(key, fields.get(key), case.intake.profile[key]) not in MATCH for key in keys):
        return None
    document = case.intake.document
    layer = "\n".join(document.source_text(page) for page in range(1, document.pages + 1))
    expiry = parse_source_date(fields["expiry_date"])
    labeled_expiry, expiry_issue = source_expiry(layer)
    if (expiry is None or expiry < policy_reference_date(POLICY) or incomplete_pagination(layer, document.pages)
            or expiry_issue or (layer.strip() and labeled_expiry != expiry)):
        return None
    if re.search(r"^ *(?:business address|registered (?:business )?address|street address|domicilio comercial|"
                 r"domicilio social|dirección registrada)(?= *:| *$)", layer, flags=re.I | re.M):
        return None
    return {"legal_name": fields["legal_name"], "registration_number": fields["registration_number"],
            "country": POLICY["country"]}

def lookup_registry(case):
    query = registry_query(case)
    if not query:
        raise ValueError("Record the source business name and registration number and confirm the address is absent.")
    response = directory_lookup(query)
    case.registry = {"query": query, "receipt": response, "accepted": False}
    if case.workflow == BEFORE and "manual_matches" in case.checks:
        fields = match_check_identity(case)
        case.registry["identity_evidence"] = {
            "source_sha256": case.intake.source_hash,
            "pages": {field: fields[f"{field}_page"] for field in ("legal_name", "registration_number")},
        }
    record_event(case.record, REVIEWER, f"Consulted demo registry · {response['status']}")


def supported_registry(case):
    if not case.registry or case.registry["query"] != registry_query(case):
        return None
    receipt = case.registry["receipt"]
    if (receipt.get("status") == "found" and receipt.get("trusted") is True
            and compare("address", receipt.get("address"), case.intake.profile.get("address")) in MATCH):
        return receipt
    return None


def confirmed_field(case, field):
    values = case.checks.get("fields", {})
    if field == "address" and values.get("address_absent"):
        registry = supported_registry(case)
        return registry["address"] if registry and case.registry["accepted"] else ""
    return values.get(field, "")


def needs_translation(case):
    language = case.checks.get("document", {}).get("language")
    scenario = SCENARIOS[case.scenario_id]
    return (language in {"Spanish", "Other"} or
            (scenario.language != "English" and case.intake.source_hash == fixture_intake(case.scenario_id).source_hash))


def review_progress(case):
    document = case.checks.get("document", {})
    fields = case.checks.get("fields", {})
    return {
        "document": bool(document.get("confirmed")),
        "fields": bool(fields) and all(confirmed_field(case, field) for field in FIELDS),
        "translation": bool(case.checks.get("translation")) if needs_translation(case) else None,
        "research": bool(supported_registry(case) and case.registry["accepted"]) if fields.get("address_absent") else None,
    }


def approval_issues(case):
    """Require an independent human review on the current submission before enabling payments."""
    if integrity_replacement_required(case.record):
        return ["Collect replacement evidence before approving this submission."]
    profile, document = case.intake.profile, case.intake.document
    config = document_config(case)
    inspection = case.checks.get("document", {})
    issues = []
    if profile["country"] != POLICY["country"]:
        return ["The case falls outside the US verification policy."]
    if not inspection.get("confirmed"):
        issues.append("Record document eligibility and inspect all pages.")
    if inspection.get("kind") not in config["types"] or inspection.get("issuer") not in config["issuers"]:
        issues.append("Confirm an eligible document type and issuing authority.")
    if inspection.get("jurisdiction") not in config["jurisdictions"]:
        issues.append("Confirm the issuing jurisdiction.")
    if inspection.get("visual") != "No unresolved visual concerns":
        issues.append("Resolve visual or readability concerns.")
    if inspection.get("language") not in {"English", "Spanish", "Other"}:
        issues.append("Identify the source language.")
    if needs_translation(case):
        translation = case.checks.get("translation", {})
        page = translation.get("page")
        if not all(translation.get(key) for key in ("original", "english", "reviewed_by")) or page not in range(1, document.pages + 1):
            issues.append("Record the reviewed English translation and its source page.")
        elif (source := document.source_text(page)) and not contains_phrase(source, translation["original"]):
            issues.append("The original-language passage was not found on the cited page.")

    layer = "\n".join(document.source_text(page) for page in range(1, document.pages + 1))
    if incomplete_pagination(layer, document.pages):
        issues.append("The source indicates an incomplete upload.")
    if not layer.strip() and not inspection.get("resolution"):
        issues.append("Cite how the document and required fields were read from the image.")
    if layer.strip():
        headings = POLICY["document_headings"]
        recognized = {headings[line] for line in document_header(document.source_text(1)) if line in headings}
        if recognized and recognized != {inspection.get("kind")}:
            issues.append("The printed document type disagrees with the review.")
        if inspection.get("issuer") and not any(
            compare("issuing_authority", issuer_caption(line), inspection["issuer"]) in MATCH
            for line in document_header(document.source_text(1))
        ):
            issues.append("The recorded issuing authority is absent from the source header.")

    registration = confirmed_field(case, "registration_number")
    pattern = config.get("identifier_patterns", {}).get("registration_number")
    if registration and pattern:
        if not re.fullmatch(pattern, registration, re.I):
            issues.append("The registration number does not follow the policy format.")
        candidates = {normalized("registration_number", value) for value in re.findall(pattern, layer, re.I)}
        if candidates and candidates != {normalized("registration_number", registration)}:
            issues.append("Resolve conflicting printed registration numbers.")

    expiry = parse_source_date(confirmed_field(case, "expiry_date"))
    labeled_expiry, expiry_issue = source_expiry(layer)
    if expiry_issue or (layer.strip() and (labeled_expiry is None or expiry != labeled_expiry)):
        issues.append("Confirm the labeled expiry date using the original document.")
    if expiry and expiry < policy_reference_date(POLICY):
        issues.append("The source document has expired.")

    fields = case.checks.get("fields", {})
    for field, label in FIELDS.items():
        observed = confirmed_field(case, field)
        if not observed:
            issues.append(f"Record source evidence for {label.lower()}.")
            continue
        status = compare(field, observed, profile[field])
        # Identifier and expiry mismatches always block verification. A qualified
        # reviewer can explain semantic equivalence for the name or street address.
        if status not in MATCH and not (
            field in {"legal_name", "address"} and fields.get(f"{field}_equivalence")
            and route_field(field, observed, profile[field], observed)[0] == "ambiguous"
        ):
            issues.append(f"Resolve the difference in {label.lower()}.")
        if not layer.strip() or field == "address" and fields.get("address_absent"):
            continue
        page = fields.get(f"{field}_page", 1)
        if page not in range(1, document.pages + 1):
            issues.append(f"Choose a valid source page for {label.lower()}.")
            continue
        # The reviewer must read the entire field. A substring match to a merchant
        # declaration is insufficient for a text-backed record.
        ref = Evidence(page=page, snippet=observed)
        item = SimpleNamespace(name=field, value=observed, certainty="readable", evidence=ref)
        if page not in document.selected:
            # Human review can cover pages that were omitted from model input.
            review_document = replace(document, selected=(page,))
        else:
            review_document = document
        if not field_evidence_supported(item, review_document):
            issues.append(f"The selected page does not support the recorded {label.lower()}.")
    automated = case.run or {}
    stages = as_mapping(automated.get("stages"))
    guard_output = as_mapping(as_mapping(stages.get("cedar_guard")).get("output"))
    guard = as_mapping(guard_output.get("visual_tampering"))
    eligibility = as_mapping(as_mapping(stages.get("identification")).get("output")).get("verdict")
    # A reviewer may resolve a signal through independent evidence. Record how.
    if (guard.get("risk_level") in {"HIGH", "UNABLE_TO_ASSESS"}
            or eligibility in {"uncertain", "unacceptable"}) and not inspection.get("resolution"):
        issues.append("Explain how independent evidence resolved the automated exception.")
    return issues


def save_review(case, outcome, rationale, *, manual_demo=False, replacement_reason=DOCUMENT_EVIDENCE):
    if case.job:
        raise ValueError("Wait for the current execution to finish.")
    if outcome == "resubmit" and replacement_reason not in REPLACEMENT_REASONS:
        raise ValueError("Select a reason for requesting replacement evidence.")
    relaxed = manual_demo and case.workflow == BEFORE
    if not rationale.strip() and not relaxed:
        raise ValueError("Record a rationale for the reviewer decision.")
    automated = as_mapping(case.run)
    original = as_mapping(automated.get("replay_policy")).get("outcome") or automated.get("actual")
    override = outcome == "human_verified" and case.workflow == AFTER and bool(automated)
    if override and original != "verified" and (len(rationale.strip()) < 20 or len(rationale.split()) < 4):
        raise ValueError("Explain the evidence and reasoning for this override (at least 20 characters and four words).")
    if outcome == "human_verified" and not relaxed and not override and approval_issues(case):
        raise ValueError("Complete the verification checks before verifying this business.")
    case.assign()
    if override:
        # Explicit authority in the demo only; preserve the automated decision and findings.
        case.record["outcome"] = "human_verified"
        if case.record["audit"] == "Selected for audit":
            case.record["audit"] = "Audit completed"
        record_event(case.record, REVIEWER, f"Human override of {original} · {rationale.strip()}")
    else:
        review_case(case.record, outcome, rationale.strip() or "Reviewer recorded a decision without a note.")
    case.reviewer_decided = now()
    case.resolved = case.reviewer_decided
    case.reviews.append({
        "decided": case.reviewer_decided.isoformat(), "reviewer": case.assignee,
        "outcome": outcome, "rationale": rationale.strip(), "manual_demo": relaxed,
        "human_override": override, "original_automated_outcome": original if override else None,
        "replacement_reason": replacement_reason if outcome == "resubmit" else None,
        "checks": {key: value.copy() if isinstance(value, dict) else value for key, value in case.checks.items()},
        "registry": case.registry.copy() if case.registry else None,
        "source_sha256": case.intake.source_hash,
    })
    label = "Verified by Risk Operations" if outcome == "human_verified" else outcome.replace("_", " ")
    record_event(case.record, REVIEWER, f"Recorded decision · {label}")
