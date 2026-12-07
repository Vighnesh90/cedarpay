"""Route CedarMatch comparisons using grounded document evidence."""

import re
import time

from kyb.core import compare, contains_phrase, field_evidence_supported, normalized, parse_source_date

HYBRID_CONTRACT = "cedarmatch-hybrid-v1"
PASS_STATES = {"Exact match", "Normalized match"}
SEMANTIC_FIELDS = {"legal_name", "address"}
LEGAL_FORMS = {"inc": "corporation", "corp": "corporation", "ltd": "limited", "llc": "llc",
               "plc": "plc", "llp": "llp", "lp": "lp"}
UK_POSTCODE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}(?=\s|$|[^\w])", re.I)


def route_field(field, observed, submitted, excerpt, *, allow_semantic=True):
    state = compare(field, observed, submitted)
    if not excerpt or not observed or not contains_phrase(excerpt, observed):
        return "mismatch", "Missing or unverified evidence for the document value."
    if state in PASS_STATES:
        return "match", state
    if field not in SEMANTIC_FIELDS or state != "Material mismatch" or not allow_semantic:
        return "mismatch", state

    if field == "legal_name":
        left, right = (normalized(field, value).split() for value in (observed, submitted))
        forms = LEGAL_FORMS.get(left[-1]), LEGAL_FORMS.get(right[-1])
        if all(forms) and forms[0] != forms[1]:
            return "mismatch", "Explicit legal entity forms conflict."
    else:
        left, right = (normalized(field, value).split() for value in (observed, submitted))
        postal_codes = [UK_POSTCODE.findall(value) for value in (observed, submitted)]
        if all(len(codes) == 1 for codes in postal_codes):
            codes = [re.sub(r"\s+", "", values[0]).casefold() for values in postal_codes]
            if codes[0] != codes[1]:
                return "mismatch", "Explicit postal codes conflict."
        if (len(left) >= 3 and len(right) >= 3 and left[0].isdecimal() and right[0].isdecimal()
                and left[1:3] == right[1:3] and left[0] != right[0]):
            return "mismatch", "Street numbers conflict."
    return "ambiguous", "Text differs and equivalence requires semantic evidence."


def corroborated_address_match(observed, submitted):
    from kyb.cedarlocate import address_key

    observed_key = address_key(observed) if observed else None
    return bool(observed_key and submitted and observed_key == address_key(submitted))


def confirmed_address_difference(observed, submitted):
    if compare("address", observed, submitted) != "Material mismatch" or corroborated_address_match(observed, submitted):
        return False
    # Compare explicit street numbers only when both strings identify a street.
    # Unit numbers and reordered components remain eligible for semantic review.
    street_number = re.compile(r"^(\d+)\s+[^\W\d_]\w*.*?\b(?:st|ave|rd|blvd|dr|ln|way|ct|pl|ter|pkwy)\b")
    numbers = [street_number.match(normalized("address", value)) for value in (observed, submitted)]
    return bool(all(numbers) and int(numbers[0][1]) != int(numbers[1][1]))


def address_for_comparison(receipt, submitted):
    """Pick a trusted address after discovery, without adding the submitted address to search."""
    if "corroborated_addresses" in receipt:
        supported = [source["claimed_address"] for source in receipt.get("evidence", [])
                     if source["consulted"] and source["quality"] == "HIGH_QUALITY"
                     and source["support"] == "supports" and source["claimed_address"]]
        candidates = [candidate for candidate in receipt["corroborated_addresses"]
                      if any(corroborated_address_match(candidate, observed) for observed in supported)]
    else:
        candidates = [receipt["address"]]
    for candidate in candidates:
        if compare("address", candidate, submitted) in PASS_STATES or corroborated_address_match(candidate, submitted):
            return candidate
    unresolved = [candidate for candidate in candidates if not confirmed_address_difference(candidate, submitted)]
    if len(unresolved) == 1:
        return unresolved[0]
    # If all vetted locations clearly differ, any of them suffices to demonstrate the mismatch.
    return candidates[0] if candidates and not unresolved else None


def semantic_input(fields):
    """Send grounded document wording and the merchant declaration only."""
    return {"ambiguous_fields": [
        {"field": row["field"], "document_value": row["observed"], "merchant_value": row["submitted"],
         "source_excerpt": row["excerpt"]}
        for row in fields if row["route"] == "ambiguous"
    ]}


def grounded_excerpt(item, doc):
    return item.evidence.snippet if item and field_evidence_supported(item, doc) else None


def match_state(row):
    if row["verdict"] == "match":
        return row["reason"] if row["route"] == "match" else "Normalized match"
    state = compare(row["field"], row["observed"], row["submitted"])
    return "Unable to verify" if state in PASS_STATES else state


def run_hybrid(context, doc, reference_date, invoke):
    """Resolve four fields locally, then issue at most one logical semantic request."""
    from kyb.agents import Agent1Field, Matching, SemanticMatching, StageResult

    started = time.perf_counter()
    rows = []
    for field in context["required_fields"]:
        items = [row for row in context["extracted"] if row["name"] == field]
        item = Agent1Field.model_validate({"alternatives": [], **items[0]}) if len(items) == 1 else None
        external = context["external_address"] if field == "address" else None
        value = external["address"] if external else item.value if item else None
        excerpt = value if external else grounded_excerpt(item, doc)
        submitted = context["submitted"].get(field)
        route, reason = route_field(field, value, submitted, excerpt)
        if external and route != "match":
            if corroborated_address_match(value, submitted):
                route, reason = "match", "Normalized match"
            elif confirmed_address_difference(value, submitted):
                route, reason = "mismatch", "Street numbers conflict."
        if field == "expiry_date" and route == "match" and parse_source_date(value) < reference_date:
            route, reason = "mismatch", "Document is expired."
        rows.append({"field": field, "observed": value, "submitted": submitted, "excerpt": excerpt,
                     "evidence": item.evidence if item and excerpt and not external else None,
                     "route": route, "verdict": route, "reason": reason})

    payload = semantic_input(rows)
    ambiguous = {row["field"] for row in payload["ambiguous_fields"]}
    result = StageResult(estimated_cost=0.0)
    if ambiguous and not any(row["route"] == "mismatch" for row in rows):
        result = invoke(payload)
        judgments = result.output.fields if isinstance(result.output, SemanticMatching) else []
        valid = len(judgments) == len(ambiguous) and {decision.field for decision in judgments} == ambiguous
        if not valid and result.output is not None:
            result.error = "The semantic response did not cover each requested field exactly once."
            result.evaluation_outcome = "invalid_response"
            result.evaluation_recovered = False
        decisions = {decision.field: decision for decision in judgments} if valid else {}
        for row in rows:
            if row["route"] == "ambiguous":
                decision = decisions.get(row["field"])
                if decision is None:
                    row.update(verdict="mismatch", reason="No usable semantic decision was returned.")
                else:
                    row.update(verdict=decision.outcome.lower(), reason=decision.explanation.strip(),
                               failure_reason=decision.failure_reason)
    else:
        for row in rows:
            if row["route"] == "ambiguous":
                row.update(verdict="mismatch", reason="A required deterministic check failed.")

    result.output = Matching(fields=[
        {"name": row["field"], "observed": row["observed"], "submitted": row["submitted"],
         "state": match_state(row),
         "evidence": row["evidence"], "proposed": row["observed"] if (
             row["field"] == "address" and row["evidence"] and row["reason"] == "Normalized match") else None}
        for row in rows
    ], concern=None, address_interpretation=None)
    result.tool_result = {
        "contract": HYBRID_CONTRACT,
        "outcome": "match" if all(row["verdict"] == "match" for row in rows) else "mismatch",
        "fields": [{key: row[key] for key in ("field", "route", "verdict", "reason", "failure_reason") if key in row}
                   for row in rows],
    }
    result.latency_ms = round((time.perf_counter() - started) * 1000)
    return result
