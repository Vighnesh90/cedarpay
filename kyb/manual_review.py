"""Manual KYB review and the preserved original training specimen."""

import re
from functools import lru_cache
from io import BytesIO

import streamlit as st
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

from kyb.agents import directory_lookup
from kyb.core import (FIELDS, compare, contains_phrase, document_header, incomplete_pagination, ingest,
                      issuer_caption, normalized, parse_source_date, plain, policy_reference_date, source_expiry)

MANUAL_REVIEW_PROFILE = {
    "account_id": "CP-KM01",
    "legal_name": "Larkspur Supply LLC",
    "country": "US",
    "entity_type": "LLC",
    "requirement": "Business registration",
    "registration_number": "CS-74142",
    "address": "12 Willow Junction, Portland, OR 97205",
    "expiry_date": "2028-12-05",
}
DOCUMENT_REGISTRATION = "CS-74142"
DIRECTORY_REGISTRATION = "CS-74124"
DIRECTORY_ADDRESS = "21 Willow Junction, Portland, OR 97205"
MATCH_STATES = {"Exact match", "Normalized match"}


@lru_cache(maxsize=1)
def certificate_bytes():
    """Render an original training record with two visibly altered glyphs."""
    output = BytesIO()
    pdf = Canvas(output, pagesize=letter, invariant=1)
    pdf.setTitle("Larkspur Supply LLC - Fictional Certificate of Registration")
    pdf.setAuthor("CedarPay training fixtures")
    ink = HexColor("#242c32")
    rule = HexColor("#8e969c")
    muted = HexColor("#525c64")

    pdf.setStrokeColor(ink)
    pdf.setLineWidth(1.2)
    pdf.rect(31, 42, 550, 708)
    pdf.setStrokeColor(rule)
    pdf.setLineWidth(.5)
    pdf.rect(37, 48, 538, 696)
    pdf.setFillColor(muted)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawCentredString(306, 718, "FICTIONAL TRAINING RECORD")

    pdf.setFillColor(ink)
    pdf.setFont("Times-Bold", 25)
    pdf.drawCentredString(306, 670, "Cedar State Business Registry")
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(306, 651, "BUSINESS SERVICES DIVISION")
    pdf.line(76, 626, 536, 626)
    pdf.setFont("Times-Bold", 30)
    pdf.drawCentredString(306, 580, "Certificate of Registration")
    pdf.setFont("Times-Italic", 15)
    pdf.drawCentredString(306, 555, "Limited Liability Company")
    pdf.setFont("Times-Roman", 14)
    pdf.drawCentredString(306, 507, "The Business Services Division records the registration of")
    pdf.setFont("Times-Bold", 29)
    pdf.drawCentredString(306, 467, MANUAL_REVIEW_PROFILE["legal_name"])

    pdf.setFillColor(HexColor("#f3f5f6"))
    pdf.rect(76, 264, 460, 148, fill=1, stroke=1)
    pdf.line(306, 264, 306, 412)
    pdf.line(76, 338, 536, 338)
    for label, value, x, y in (
        ("REGISTRATION NUMBER", DOCUMENT_REGISTRATION, 96, 385),
        ("REGISTERED LOCALITY", "Portland, Oregon", 326, 385),
        ("DATE ISSUED", "December 5, 2023", 96, 311),
        ("VALID THROUGH", "December 5, 2028", 326, 311),
    ):
        pdf.setFillColor(muted)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(x, y, label)
        pdf.setFillColor(ink)
        pdf.setFont("Times-Roman", 20)
        if label == "REGISTRATION NUMBER":
            unchanged, altered = value[:-2], value[-2:]
            pdf.drawString(x, y - 24, unchanged)
            altered_x = x + pdf.stringWidth(unchanged, "Times-Roman", 20)
            pdf.setFont("Helvetica-Bold", 17.3)
            pdf.drawString(altered_x, y - 24, altered)
        else:
            pdf.drawString(x, y - 24, value)

    pdf.setFont("Times-Roman", 13)
    pdf.drawString(76, 217, "This certificate records the entity name and registration number on file")
    pdf.drawString(76, 199, "with the Business Services Division as of the date issued.")
    pdf.line(76, 154, 244, 154)
    pdf.setFont("Helvetica", 10)
    pdf.drawString(76, 137, "Office of the Business Registrar")

    pdf.line(76, 102, 536, 102)
    pdf.setFillColor(muted)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(76, 82, "Training specimen. No legal or government authority.")
    pdf.drawRightString(536, 82, "Page 1 of 1")
    pdf.save()
    return output.getvalue()


def manual_demo_document():
    """Return the original evidence used for the manual submission."""
    return ingest("CP-KM01.pdf", certificate_bytes())


FIELD_LABELS = {
    "legal_name": "Legal business name",
    "registration_number": "Registration number",
    "address": "Registered business address",
    "expiry_date": "Document expiry date",
}


def _reordered_address(observed, submitted):
    first = re.fullmatch(r"(\d+) ([^,]+),(.+)", observed)
    last = re.fullmatch(r"([^,]+) (\d+),(.+)", submitted)
    if not first or not last:
        return False
    first_number, first_street, first_area = first.groups()
    last_street, last_number, last_area = last.groups()
    return (first_number == last_number and plain(first_street) == plain(last_street)
            and plain(first_area) == plain(last_area))


def manual_disposition(profile, document, policy, review):
    """Check the reviewer's cited values and confirmations without AI or golden labels."""
    rule = policy["requirements"].get(profile["requirement"])
    if not rule or profile["country"] != policy["country"]:
        return "review", "This application is outside the configured US policy."
    if review["visual"] != "No suspicious changes" or not review["visual_evidence"]:
        return "review", "Manual visual inspection is incomplete, inconclusive or found a possible alteration."
    layer = "\n".join(document.source_text(page) for page in range(1, document.pages + 1))
    if incomplete_pagination(layer, document.pages):
        return "resubmit", "The document indicates that additional pages are missing."
    header = document_header(document.source_text(review["heading_page"]))
    captions = {tuple(plain(issuer_caption(line))) for line in header}
    allowed = {tuple(plain(issuer)) for issuer in rule["issuers"]}
    known = {tuple(plain(issuer)) for requirement in policy["requirements"].values() for issuer in requirement["issuers"]}
    issuer = tuple(plain(review["issuer"]))
    heading = review["heading"]
    kind = next((kind for title, kind in policy["document_headings"].items() if plain(title) == plain(heading)), None)
    if not kind or not any(plain(line) == plain(heading) for line in header):
        return "review", "The document type needs a recognizable heading on the cited page."
    if kind not in rule["types"]:
        return "resubmit", "The document type is excluded by the selected policy."
    if not issuer or issuer not in captions or (captions & known) - {issuer}:
        return "review", "The issuing authority is unconfirmed or conflicts with another source caption."
    if issuer not in allowed:
        return "resubmit", "The issuing authority is excluded by the selected policy."
    if not any(re.match(r"(?:issuing jurisdiction|jurisdicci.n emisora) *:", line, re.I)
               and (contains_phrase(line, "United States") or contains_phrase(line, "Estados Unidos"))
               for line in header):
        return "review", "The issuing jurisdiction needs independent confirmation."
    foreign_heading = plain(heading) in (plain("Certificado de registro"), plain("Constancia de domicilio comercial"))
    if review["language"] == "Unclear" or ((review["language"] == "Other language" or foreign_heading)
                                           and not review["translation"]):
        return "review", "Record the source language and translate the material evidence before approving."

    values, pages = review["values"], review["pages"]
    expires, issue = source_expiry(layer)
    expiry_value = values["expiry_date"]
    if issue or expires is None or parse_source_date(expiry_value) != expires:
        return "review", "A labeled expiry date must be corroborated."
    if expires < policy_reference_date(policy):
        return "resubmit", "The submitted document has expired."

    pattern = rule["identifier_patterns"]["registration_number"]
    numbers = {normalized("registration_number", value) for value in re.findall(pattern, layer, re.I)}
    if len(numbers) > 1:
        return "review", "The source contains conflicting registration numbers."
    evidence = {}
    for field in FIELDS:
        value = values[field]
        if field == "address" and not value:
            registered = review.get("research", {})
            no_printed_address = not re.search(r"^(?:business address|registered address|address|domicilio comercial)\s*(?::|$)",
                                               layer, re.I | re.M)
            if no_printed_address and registered.get("trusted") is True:
                value = registered.get("address")
            if not value:
                return "review", "The source address is missing. A corroborated same-business address needs review."
        else:
            page = document.source_text(pages[field])
            if not value or not any(plain(line) == plain(value) for line in page.splitlines()):
                return "review", f"Record the complete {FIELD_LABELS[field].lower()} and cite its source page."
        evidence[field] = value
    if not re.fullmatch(pattern, evidence["registration_number"], re.I):
        return "resubmit", "The identifier does not match the allowed registry format."
    for field, value in evidence.items():
        submitted = profile.get(field) or ""
        if compare(field, value, submitted) in MATCH_STATES:
            continue
        if field == "address" and review["match_notes"] and _reordered_address(value, submitted):
            continue
        return "review", f"The corroborated {FIELD_LABELS[field].lower()} differs from the application."
    return "human_verified", "The reviewer corroborated eligibility, jurisdiction, visual integrity and the four submitted fields."


def manual_review(case, policy, preview, finish, *, show_source=True, key_prefix="manual"):
    """Collect independently transcribed, page-bound findings from the reviewer."""
    profile, document = case["profile"], case["document"]
    ready = case.get("manual_review")
    key = f"{key_prefix}-{profile['account_id']}-{document.name}"
    st.subheader("Manual verification")
    if show_source:
        fields_column, source_column = st.columns([1.05, 1], gap="large")
        with source_column:
            st.markdown("**Submitted document**")
            preview(document, key)
    else:
        fields_column = st.container()
    with fields_column:
        if ready:
            st.info(ready["reason"])
            st.caption(f"{ready['heading']} · {ready['issuer']} · Visual finding: {ready['visual']}")
            if ready["translation"]:
                st.write(ready["translation"])
            st.dataframe([{"Field": FIELD_LABELS[field], "Reviewed source value": value, "Page": ready["pages"][field]}
                          for field, value in ready["values"].items()], hide_index=True)
            if case["outcome"] == "review" and st.button("Continue review", key=f"{key}-continue"):
                case.pop("manual_review")
                st.rerun()
            return
        st.caption("Inspect the source page, then record the evidence used in your decision.")
        if st.button("Search independent registry fixture", key=f"{key}-search",
                     help="Offline demo source. Use when the document gives no business address."):
            case["manual_research"] = directory_lookup({
                name: profile.get(name) for name in ("legal_name", "country", "registration_number", "region", "locality")
            })
        research = case.get("manual_research", {})
        if research:
            st.caption(f"{research['source']} · {research['status'].replace('_', ' ')}")
            if research.get("trusted"):
                st.text(research["address"])
            else:
                st.write("Use independent public evidence or request a replacement. The submitted address is insufficient.")
        with st.form(f"{key}-findings"):
            st.markdown("**Document type and eligibility**")
            heading = st.text_input("Original document heading", key=f"{key}-heading").strip()
            issuer = st.text_input("Printed issuing authority", key=f"{key}-issuer").strip()
            heading_page = (st.number_input("Heading and issuer page", min_value=1, max_value=document.pages, value=1)
                            if document.pages > 1 else 1)
            language = st.selectbox("Document language", ["Unclear", "English", "Other language"], key=f"{key}-language")
            translation = st.text_area("English translation of material evidence, if applicable", key=f"{key}-translation").strip()
            st.markdown("**Extract and compare the four business details**")
            values, pages = {}, {}
            for field, label in FIELD_LABELS.items():
                st.caption(f"Application · {profile.get(field) or 'Missing'}")
                values[field] = st.text_input(label + " on document", key=f"{key}-{field}").strip()
                pages[field] = (st.number_input(f"{label} source page", min_value=1, max_value=document.pages, value=1)
                                if document.pages > 1 else 1)
            match_notes = st.text_input("Match or discrepancy notes", key=f"{key}-match").strip()
            st.markdown("**Visual inspection**")
            visual = st.selectbox("Visual finding", ["Unclear", "No suspicious changes", "Suspicious changes"],
                                  key=f"{key}-visual")
            visual_evidence = st.text_input("Visual evidence and page", key=f"{key}-visual-source").strip()
            if st.form_submit_button("Record reviewer disposition", type="primary"):
                review = {"heading": heading, "heading_page": heading_page, "issuer": issuer, "language": language,
                          "translation": translation, "values": values, "pages": pages, "match_notes": match_notes,
                          "visual": visual, "visual_evidence": visual_evidence, "research": research}
                outcome, reason = manual_disposition(profile, document, policy, review)
                finish({**review, "reason": reason}, outcome)
                st.rerun()
