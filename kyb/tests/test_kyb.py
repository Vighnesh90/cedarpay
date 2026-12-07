import base64
import json
import time
import unittest
from threading import Barrier
from unittest.mock import patch

import httpx
import pymupdf
from openai import OpenAI
from streamlit.testing.v1 import AppTest

from kyb.agents import (EXTRACTION_FIELDS, LOOKUP_TOOL, AddressVerification, Agent1Extraction, Classification,
                        CedarGuard, VerificationDecision, Evidence, ExtractedField, Extraction,
                        Match, Matching, SemanticMatching, StageResult, TamperingSignal, VisualTampering, document_input,
                        cedarmatch_contract, extract_document, extraction_contract, identify_document, investigate,
                        run_stage)
from kyb.core import (FIELDS, ROOT, address_lookup_eligible, apply_result, compare, decision, ingest, new_case,
                      read_json, review_case, reverse_corrections, valid_evidence)
from kyb.seed import render_pdf
from kyb.submission_validation import panel_manifest

POLICY = read_json("policies")
PROFILES = {p["account_id"]: p for p in read_json("profiles")}


def seed(rid):
    p = PROFILES[rid].copy()
    return p, ingest(p["file"], (ROOT / "data" / "documents" / p["file"]).read_bytes())


def address_stages(profile, heading="Business address statement", issuer="Cedar State Business Registry"):
    name, address = profile["legal_name"], "410 Lantern Avenue, Portland, OR 97205"
    evidence = lambda text: Evidence(page=1, snippet=text)
    values = {
        "legal_name": name,
        "registration_number": profile["registration_number"],
        "address": address,
        "expiry_date": profile["expiry_date"],
    }
    extraction = Extraction(
        language="English", translation_uncertainty=None, document_heading=heading,
        heading_evidence=evidence(heading), jurisdiction="US", fields=[
            ExtractedField(name=f, value=v, normalized=v if f == "expiry_date" else None,
                           certainty="readable" if v else "missing", evidence=evidence(v) if v else None,
                           translation=None)
            for f, v in {**values, "issuing_authority": issuer}.items()
        ],
    )
    matches = Matching(concern=None, address_interpretation=None, fields=[
        Match(name=f, state=compare(f, v, profile.get(f)), submitted=profile.get(f), observed=v,
              evidence=evidence(v), proposed=v if f == "address" else None) for f, v in values.items()
    ])
    stages = {name: StageResult(output=out) for name, out in {
        "identification": Classification(kind="address_evidence", subtype="statement",
            issuer="Cedar State Business Registry", language="English", jurisdiction="US",
            requirement="Business address", category="address", verdict="acceptable", policy_id="US-ADDR-01",
            evidence=evidence("Business address statement"), uncertainty=None),
        "cedar_guard": CedarGuard(visual_tampering=VisualTampering(
            risk_level="LOW", signals=[], rationale="No material visible signs of manipulation.")),
        "extraction": extraction,
        "validation": matches,
        "decision": VerificationDecision(disposition="verified", rationale="Required evidence matches"),
    }.items()}
    stages["decision"].tool_result = {"source": "Verification Decision Engine", "execution": "deterministic", "fraud_check": "approved"}
    return stages


def agent1_output(profile, heading="Business address statement", kind="address_evidence"):
    original = address_stages(profile, heading=heading)["extraction"].output
    return Agent1Extraction.model_validate({**original.model_dump(), "language": "en", "document_kind": kind,
        "document_heading_translation": None, "classification_evidence": [{"page": 1, "snippet": heading}],
        "classification_uncertainty": None, "fields": [
            *({**field.model_dump(), "alternatives": []} for field in original.fields),
            {"name": "issue_date", "value": None, "normalized": None, "certainty": "missing",
             "evidence": None, "translation": None, "alternatives": []},
        ]})


class SubmissionRoutingTests(unittest.TestCase):
    def test_submission_model_defaults(self):
        from kyb.agents import routing_settings

        with patch.dict("os.environ", {}, clear=True), patch("kyb.agents.load_dotenv"):
            models, efforts = routing_settings()
        self.assertEqual({stage: (models[stage], effort) for stage, effort in efforts.items()}, {
            "extraction": ("gpt-6.2-sol", "medium"),
            "cedar_guard": ("gpt-6.2-sol", "medium"),
            "address_verification": ("gpt-6-luna", "low"),
            "validation": ("gpt-6-luna", "medium"),
        })


class GateTests(unittest.TestCase):
    def test_allowed_correction_and_audit_overturn(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        outcome, reason = decision(POLICY, profile, doc, stages, {"status": "confirmed"})
        self.assertEqual(outcome, "verified")
        case = new_case(profile, doc)
        apply_result(case, {"outcome": outcome, "reason": reason, "stages": stages}, POLICY, audit_demo=True)
        self.assertEqual(case["profile"]["address"], "410 Lantern Avenue, Portland, OR 97205")
        self.assertEqual(case["audit"], "Selected for audit")
        self.assertEqual(case["corrections"][0]["old"], profile["address"])
        review_case(case, "review", "Escalated for independent audit.")
        self.assertEqual(case["profile"]["address"], profile["address"])
        self.assertTrue(case["corrections"][0]["reversed"])
        self.assertEqual(case["audit"], "Audit completed")
        self.assertEqual(case["outcome"], "review")

    def test_document_address_needs_no_lookup_and_mismatch_blocks(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "verified")
        stages["address_verification"] = StageResult()
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "review")
        stages.pop("address_verification")
        different = {**profile, "address": profile["address"].replace("410", "411")}
        self.assertEqual(decision(POLICY, different, doc, stages, {})[0], "review")
        stages["extraction"].output.fields[0].evidence.snippet = "A fabricated name"
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "review")
        stages["identification"].output = None
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "error")

    def test_missing_address_lookup_must_bind_same_registered_business_and_onboarding_address(self):
        profile, printed = seed("CP-K102")
        profile["registration_number"] = "CS-74102"
        profile["locality"], profile["region"] = "Portland", "OR"
        data = render_pdf("Business address statement", "Cedar State Business Registry",
                          [("LEGAL NAME", profile["legal_name"]), ("REGISTRATION NUMBER", "CS-74102"),
                           ("EXPIRY DATE", profile["expiry_date"])], [], 1)
        doc = ingest("unaddressed.pdf", data)
        stages = address_stages(profile)
        extraction = stages["extraction"].output
        missing_address = next(field for field in extraction.fields if field.name == "address")
        missing_address.value, missing_address.certainty, missing_address.evidence = None, "missing", None
        next(field for field in stages["validation"].output.fields if field.name == "address").evidence = None
        inputs = (extraction, stages["identification"].output, stages["cedar_guard"].output)
        self.assertTrue(address_lookup_eligible(POLICY, profile, doc, *inputs))
        self.assertFalse(address_lookup_eligible(POLICY, profile, printed, *inputs))
        assessment = stages["cedar_guard"].output.visual_tampering
        assessment.risk_level = "UNABLE_TO_ASSESS"
        self.assertFalse(address_lookup_eligible(POLICY, profile, doc, *inputs))
        assessment.risk_level = "LOW"
        observed = "410 Lantern Avenue, Portland, OR 97205"
        lookup = AddressVerification(status="found", address=observed, rationale="Matched a registry entry")
        stages["address_verification"] = StageResult(output=lookup)
        receipt = {"source": "Simulated business registry", "status": "found", "trusted": True,
                   "legal_name": profile["legal_name"], "registration_number": "CS-74102",
                   "country": "US", "address": observed, "locality": "Portland", "region": "OR"}
        stages["address_verification"].tool_result = receipt
        self.assertEqual(decision(POLICY, profile, doc, stages, receipt)[0], "verified")
        address_match = next(field for field in stages["validation"].output.fields if field.name == "address")
        address_match.state = "Normalized match"
        self.assertEqual(decision(POLICY, profile, doc, stages, receipt)[0], "verified")
        for change in ({"trusted": False}, {"legal_name": "Another merchant"},
                       {"registration_number": "CS-99999"}, {"country": "CA"},
                       {"locality": "Salem"}, {"address": "999 Sample Road"}, {"source": None}):
            with self.subTest(change=change):
                wrong = {**receipt, **change}
                stages["address_verification"].tool_result = wrong
                self.assertEqual(decision(POLICY, profile, doc, stages, wrong)[0], "review")
        changed_onboarding = {**profile, "address": "100 Example Avenue"}
        stages["address_verification"].tool_result = receipt
        self.assertEqual(decision(POLICY, changed_onboarding, doc, stages, receipt)[0], "review")
        lookup.status, lookup.address = "not_found", None
        no_result = {"source": "Simulated business registry", "status": "not_found", "trusted": False}
        stages["address_verification"].tool_result = no_result
        self.assertEqual(decision(POLICY, profile, doc, stages, no_result)[0], "more_evidence")
        failed = {**no_result, "source": "CedarLocate web search", "routing": "fail"}
        stages["address_verification"].tool_result = failed
        self.assertEqual(decision(POLICY, profile, doc, stages, failed)[0], "more_evidence")
        uncertain = {**failed, "routing": "review", "status": "unavailable"}
        lookup.status = "unavailable"
        stages["address_verification"].tool_result = uncertain
        self.assertEqual(decision(POLICY, profile, doc, stages, uncertain)[0], "review")

    def test_decision_engine_uses_visual_evidence_without_an_ai_recommendation(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        stages.pop("decision")
        guard = stages["cedar_guard"]
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "verified")
        guard.output = CedarGuard(visual_tampering=VisualTampering(
            risk_level="HIGH", rationale="The registration digits show a pasted image patch.", signals=[
                TamperingSignal(signal="Overlay", page_number=1, affected_field="registration_number",
                                supporting_evidence="Rectangular edge beneath altered characters.")]))
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "resubmit")
        self.assertEqual(decision(POLICY, profile, doc, {"cedar_guard": guard}, {})[0], "resubmit")
        self.assertEqual(decision(POLICY, {**profile, "country": "CA"}, doc, stages, {})[0], "resubmit")
        guard.output.visual_tampering.signals[0].page_number = 2
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "review")
        guard.output = CedarGuard(visual_tampering=VisualTampering(
            risk_level="UNABLE_TO_ASSESS", signals=[], rationale="The relevant evidence is obscured."))
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "review")
        guard.output = None
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "review")

    def test_duplicate_registration_candidates_block_even_when_models_miss_conflict(self):
        profile, doc = seed("CP-K104")
        stages = address_stages(profile, heading="Registration certificate")
        stages["identification"] = identify_document(POLICY, profile, doc, stages["extraction"].output)
        outcome, reason = decision(POLICY, profile, doc, stages, {})
        self.assertEqual(outcome, "review")
        self.assertIn("conflicting registration number", reason)

    def test_document_eligibility_uses_the_sourced_issuer_and_heading(self):
        profile, good = seed("CP-K101")
        title = "Registration certificate"
        local_policy = lambda doc, extraction: identify_document(POLICY, profile, doc, extraction)
        extracted = address_stages(profile, heading=title)["extraction"].output
        extracted.document_kind = "other"
        valid = local_policy(good, extracted)
        self.assertEqual((valid.output.kind, valid.output.verdict), ("registration_certificate", "acceptable"))
        self.assertEqual(valid.tool_result["execution"], "deterministic")
        self.assertEqual(valid.exchanges, [])
        self.assertEqual(valid.estimated_cost, 0.0)

        heading = "Board meeting minutes"
        minutes = ingest("minutes.pdf", render_pdf(heading, "", [("LEGAL NAME", profile["legal_name"])], [], 1))
        extracted_minutes = address_stages(profile, heading=heading, issuer="")["extraction"].output
        self.assertEqual(local_policy(minutes, extracted_minutes).output.verdict, "unacceptable")

        for issuer, expected in (("Cloudline Corporate Filing Service", "unacceptable"), ("", "uncertain")):
            with self.subTest(issuer=issuer):
                # A source mention of the allowed registry in the document body cannot act as issuer.
                source = render_pdf(title, issuer, [("LEGAL NAME", profile["legal_name"])],
                                    ["Cedar State Business Registry"], 1)
                doc = ingest("issuer.pdf", source)
                actual = address_stages(profile, heading=title, issuer=issuer)["extraction"].output
                self.assertEqual(local_policy(doc, actual).output.verdict, expected)
                self.assertEqual(local_policy(doc, extracted).output.verdict, "uncertain")

    def test_agent1_classification_is_primary_even_for_an_unfamiliar_heading(self):
        profile, _ = seed("CP-K112")
        profile["requirement"] = "Business registration"
        heading = "Administrative record 116"
        issuer = "Cedar State Business Registry"
        reason = "This document attests the legal registration of the business."
        doc = ingest("record.pdf", render_pdf(heading, issuer, [("LEGAL NAME", profile["legal_name"])], [reason], 1))
        extraction = agent1_output(profile, heading, "registration_certificate")
        extraction.classification_evidence = [Evidence(page=1, snippet=reason)]
        eligible = identify_document(POLICY, profile, doc, extraction)
        self.assertEqual((eligible.output.kind, eligible.output.verdict), ("registration_certificate", "acceptable"))
        self.assertEqual(eligible.exchanges, [])
        invoice = extraction.model_copy(update={"document_kind": "invoice"})
        self.assertEqual(identify_document(POLICY, profile, doc, invoice).output.verdict, "unacceptable")
        foreign = extraction.model_copy(update={"jurisdiction": "ES"})
        self.assertEqual(identify_document(POLICY, profile, doc, foreign).output.verdict, "unacceptable")
        unsupported = extraction.model_copy(update={"classification_evidence": [Evidence(page=1, snippet="Invented excerpt")]})
        self.assertEqual(identify_document(POLICY, profile, doc, unsupported).output.verdict, "uncertain")

    def test_source_pagination_blocks_missing_pages_despite_a_low_risk_assessment(self):
        profile, doc = seed("CP-K109")
        stages = address_stages(profile)
        self.assertEqual(stages["cedar_guard"].output.visual_tampering.risk_level, "LOW")
        outcome, reason = decision(POLICY, profile, doc, stages, {})
        self.assertEqual(outcome, "resubmit")
        self.assertIn("source pagination", reason)

    def test_partial_source_value_and_disagreeing_reconciliation_are_never_approved(self):
        profile, doc = seed("CP-K102")
        profile["legal_name"] = "Northstar Goods"
        stages = address_stages(profile)
        result = decision(POLICY, profile, doc, stages, {"status": "confirmed"})
        self.assertEqual(result[0], "review")
        self.assertIn("complete legal name", result[1])

        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        stages["validation"].output.fields[0].observed = "Another business LLC"
        result = decision(POLICY, profile, doc, stages, {"status": "confirmed"})
        self.assertEqual(result[0], "review")
        self.assertIn("check disagree", result[1])

    def test_expiry_uses_source_date_instead_of_model_normalization(self):
        profile, doc = seed("CP-K111")
        stages = address_stages(profile)
        expiry = ExtractedField(name="expiry_date", value="2025-11-30", normalized="2027-11-30",
                                certainty="readable", evidence=Evidence(page=1, snippet="2025-11-30"),
                                translation=None)
        extraction = stages["extraction"].output
        extraction.fields = [field for field in extraction.fields if field.name != "expiry_date"] + [expiry]
        self.assertNotEqual(decision(POLICY, profile, doc, stages, {"status": "confirmed"})[0], "verified")

    def test_expired_document_cannot_pass_when_model_omits_expiry(self):
        profile, doc = seed("CP-K111")
        stages = address_stages(profile)
        extraction = stages["extraction"].output
        extraction.fields = [field for field in extraction.fields if field.name != "expiry_date"]
        outcome, reason = decision(POLICY, profile, doc, stages, {})
        self.assertEqual(outcome, "resubmit")
        self.assertIn("has expired", reason)

    def test_conflicting_or_unsupported_labeled_expiry_dates_require_review(self):
        profile, _ = seed("CP-K102")
        stages = address_stages(profile)
        values = [("LEGAL NAME", profile["legal_name"]), ("BUSINESS ADDRESS", "410 Lantern Avenue, Portland, OR 97205")]
        for notes in (["Expires: 12/02/28"], ["Expires: 2025-01-01", "Valid until 2028-01-01"]):
            with self.subTest(notes=notes):
                pdf = render_pdf("Business address statement", "Cedar State Business Registry", values, notes, 1)
                self.assertEqual(decision(POLICY, profile, ingest("record.pdf", pdf), stages, {})[0], "review")

    def test_expiry_must_match_both_the_document_and_onboarding(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        different = {**profile, "expiry_date": "2029-05-05"}
        self.assertEqual(decision(POLICY, different, doc, stages, {})[0], "review")
        expiry = next(field for field in stages["extraction"].output.fields if field.name == "expiry_date")
        expiry.value = expiry.normalized = "2029-05-05"
        self.assertEqual(decision(POLICY, profile, doc, stages, {})[0], "review")

    def test_audit_reversal_preserves_a_later_record_edit(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        outcome, reason = decision(POLICY, profile, doc, stages, {"status": "confirmed"})
        case = new_case(profile, doc)
        apply_result(case, {"outcome": outcome, "reason": reason, "stages": stages}, POLICY)
        later_address = "100 Main Street"
        case["profile"]["address"] = later_address
        reverse_corrections(case)
        self.assertEqual(case["profile"]["address"], later_address)
        self.assertFalse(case["corrections"][0]["reversed"])

    def test_multiple_pages_partial_coverage_and_bad_upload(self):
        profile, long_doc = seed("CP-K116")
        self.assertEqual(long_doc.pages, 28)
        self.assertLess(len(long_doc.selected), long_doc.pages)
        self.assertIn(26, long_doc.selected)
        outcome, reason = decision(POLICY, profile, long_doc, address_stages(profile), {})
        self.assertEqual(outcome, "review")
        self.assertIn("Only selected pages", reason)
        self.assertFalse(valid_evidence(Evidence(page=27, snippet="Source"), long_doc, True))
        _, photo = seed("CP-K108")
        self.assertFalse(valid_evidence(Evidence(page=1, snippet="Registration certificate"), photo, True))
        with self.assertRaises(ValueError):
            ingest("bad.pdf", b"%PDF-1.6\ncorrupted")
        for rid in PROFILES:
            _, doc = seed(rid)
            self.assertGreater(len(doc.preview(1)), 100)


class ResponsesContract(unittest.TestCase):
    def test_document_agents_overlap_and_decision_runs_without_an_api_call(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        calls = []
        models = {"extraction": "gpt-5.4", "cedar_guard": "gpt-6-luna", "validation": "gpt-5.4-mini"}
        efforts = {"extraction": "medium", "cedar_guard": "high", "validation": "low"}
        agents_ready = Barrier(2, timeout=5)
        progress = []

        def mock_stage(name, client, model, context, *args, **kwargs):
            calls.append(name)
            self.assertEqual((model, kwargs["effort"]), (models[name], efforts[name]))
            self.assertNotIn("golden", json.dumps(context))
            if name in {"extraction", "cedar_guard"}:
                agents_ready.wait()
                time.sleep(0.012)
            if name == "cedar_guard":
                self.assertEqual(context, {})
            if name == "extraction":
                self.assertNotIn("submitted", context)
                self.assertEqual(set(context["field_names"]), set(EXTRACTION_FIELDS))
            return stages[name]

        with patch("kyb.agents.run_stage", side_effect=mock_stage):
            result = investigate(doc, profile, POLICY, models=models, client=object(), efforts=efforts,
                                 progress=progress.append)
        self.assertCountEqual(calls[:2], ["extraction", "cedar_guard"])
        self.assertEqual(calls[2:], [])
        self.assertEqual(result["stages"]["validation"].tool_result["outcome"], "match")
        self.assertEqual(progress, ["extraction", "cedar_guard", "identification", "validation", "decision"])
        self.assertGreater(result["parallel_execution"]["overlap_ms"], 0)
        self.assertEqual(result["stages"]["identification"].exchanges, [])
        self.assertEqual(result["stages"]["identification"].tool_result["verdict"], "acceptable")
        self.assertEqual(result["stages"]["decision"].exchanges, [])
        self.assertEqual(result["stages"]["decision"].tool_result["fraud_check"], "approved")
        self.assertEqual(result["outcome"], "verified")

    def test_grounded_semantic_address_can_reach_the_decision_engine(self):
        profile, doc = seed("CP-K102")
        stages = address_stages(profile)
        profile["address"] = "Lantern Avenue 410, Portland, OR 97205"
        payloads = []

        def stage_runner(name, client, model, context, *args, **kwargs):
            if name == "validation":
                payloads.append(context)
                return StageResult(output=SemanticMatching(fields=[{"field": "address", "outcome": "Match",
                    "explanation": "The same street number and street appear in a different order.", "failure_reason": None}]))
            return stages[name]

        result = investigate(doc, profile, POLICY, client=object(), stage_runner=stage_runner)
        self.assertEqual(result["outcome"], "verified")
        self.assertEqual(payloads, [{"ambiguous_fields": [{
            "field": "address", "document_value": "410 Lantern Avenue, Portland, OR 97205",
            "merchant_value": profile["address"], "source_excerpt": "410 Lantern Avenue, Portland, OR 97205",
        }]}])

    def test_hosted_lookup_evidence_controls_hybrid_and_final_decision(self):
        profile, doc = seed("CP-K121")
        stages = address_stages(profile, issuer="Harbor Municipal Utilities")
        extraction = stages["extraction"].output
        extraction.fields = [
            ExtractedField(name="address", value=None, normalized=None, certainty="missing",
                           evidence=None, translation=None) if field.name == "address" else field
            for field in extraction.fields
        ]
        url = "https://registry.example/grove"
        address = profile["address"]
        reference = {"legal_name": profile["legal_name"], "registration_number": profile["registration_number"],
                     "country": profile["country"], "url": url, "address": address, "excerpt": address}
        requests = []

        def handle(req):
            request = json.loads(req.content)
            requests.append(request)
            self.assertEqual(request["tools"][0]["type"], "web_search")
            self.assertNotIn(address, request["input"])
            self.assertEqual(json.loads(request["input"])["registration_number"], profile["registration_number"])
            discovery = {"merchant_name": profile["legal_name"], "status": "FOUND", "physical_address": address,
                         "sources": [{"url": url, "address": address, "evidence": address}], "explanation": "Found."}
            return httpx.Response(200, json={
                "id": "resp_test", "object": "response", "status": "completed", "created_at": 1,
                "model": "gpt-6-luna", "output": [
                    {"type": "web_search_call", "id": "ws_test", "status": "completed",
                     "action": {"type": "search", "query": "Grove Bicycle LLC", "sources": [{"type": "url", "url": url}]}},
                    {"type": "message", "id": "msg_test", "status": "completed", "role": "assistant",
                     "content": [{"type": "output_text", "text": json.dumps(discovery), "annotations": []}]},
                ],
                "usage": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
                          "input_tokens_details": {"cached_tokens": 0},
                          "output_tokens_details": {"reasoning_tokens": 0}},
            })

        def stage_runner(name, client, model, context, *args, **kwargs):
            if name in {"extraction", "cedar_guard"}:
                return stages[name]
            self.assertEqual(name, "address_verification")
            return run_stage(name, client, model, context, *args, **kwargs)

        for verified, outcome in ((True, "verified"), (False, "review")):
            registry = {"rules": [{"domain": "registry.example", "quality": "HIGH_QUALITY"}],
                        "verified_locations": [reference] if verified else []}
            with (patch("kyb.cedarlocate.load_registry", return_value=registry),
                  OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client):
                result = investigate(doc, profile, POLICY, client=client, stage_runner=stage_runner)
            self.assertEqual(result["outcome"], outcome)
            self.assertEqual(result["stages"]["validation"].tool_result["address_discovery"],
                             "match" if verified else "review")
            self.assertEqual(result["stages"]["decision"].exchanges, [])
        self.assertEqual(len(requests), 2)

    def test_guard_high_or_failure_stops_downstream_automation(self):
        profile, doc = seed("CP-K102")
        extracted = address_stages(profile)["extraction"]
        finding = TamperingSignal(signal="Overlay", page_number=1, affected_field="registration_number",
                                  supporting_evidence="A patch boundary crosses the printed value.")
        high = CedarGuard(visual_tampering=VisualTampering(risk_level="HIGH", signals=[finding],
                                                            rationale="A visible patch affects a key identifier."))
        scenarios = ((high, "resubmit", "replacement_required"), (None, "review", "human_review"))
        for guard, outcome, fraud_check in scenarios:
            with self.subTest(outcome=outcome):
                invoked = []

                def stage_runner(stage, *_args, **_kwargs):
                    invoked.append(stage)
                    return extracted if stage == "extraction" else StageResult(output=guard)

                result = investigate(doc, profile, POLICY, client=object(), stage_runner=stage_runner)
                self.assertCountEqual(invoked, ["extraction", "cedar_guard"])
                self.assertEqual(result["outcome"], outcome)
                self.assertEqual("identification" in result["stages"], guard is None)
                self.assertEqual(result["stages"]["decision"].tool_result["fraud_check"], fraud_check)
                self.assertEqual(result["stages"]["decision"].exchanges, [])

    def test_extraction_sends_rendered_pages_and_records_no_image_bytes(self):
        profile, doc = seed("CP-K102")
        expected = agent1_output(profile)
        bodies = []

        def handle(req):
            body = json.loads(req.content)
            bodies.append(body)
            content = body["input"][0]["content"]
            self.assertEqual(set(json.loads(content[0]["text"])),
                             {"field_names", "total_pages", "original_pages_in_attachment_order"})
            self.assertEqual(body["text"]["format"], extraction_contract("gpt-5.4-mini", "low")["request"]["text"]["format"])
            images = [part for part in content if part["type"] == "input_image"]
            self.assertEqual(len(images), doc.pages)
            prefix, data = images[0]["image_url"].split(",", 1)
            self.assertTrue(prefix.startswith("data:image/"))
            self.assertFalse(base64.b64decode(data).startswith(b"%PDF"))
            self.assertFalse(any(part["type"] == "input_file" for part in content))
            return httpx.Response(200, json={
                "id": "resp_image", "object": "response", "status": "completed", "created_at": 1,
                "model": "gpt-5.4-mini", "output": [{
                    "type": "message", "id": "msg_image", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": expected.model_dump_json(), "annotations": []}],
                }],
            })

        with OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            result = run_stage("extraction", client, "gpt-5.4-mini",
                               {"submitted": profile, "expected": "Never forward labels", "controlled_test_fixture": True},
                               document=doc, effort="low")
            evaluated = extract_document(doc, client, "gpt-5.4-mini", effort="low")
        self.assertEqual(result.output, expected)
        self.assertEqual(evaluated.output, expected)
        self.assertEqual(bodies[0], bodies[1])
        self.assertNotIn("known evaluation specimen", bodies[0]["instructions"])
        self.assertNotIn("data:image/", json.dumps(result.exchanges))
        self.assertEqual([part["source_page"] for part in result.exchanges[0]["request"]["input"]
                          if part.get("type") == "input_image"], list(doc.selected))

    def test_agent1_retries_only_token_cap_once_and_rejects_partial_or_malformed_json(self):
        profile, doc = seed("CP-K102")
        valid = agent1_output(profile).model_dump_json()
        coerced = json.loads(valid)
        coerced["heading_evidence"]["page"] = "1"
        scenarios = (
            ([("incomplete", "max_output_tokens", "{"), ("completed", None, valid)], True),
            ([("incomplete", "max_output_tokens", "{"), ("incomplete", "max_output_tokens", "{")], False),
            ([("incomplete", "content_filter", "{")], False),
            ([("completed", None, "{")], False),
            ([("completed", None, json.dumps(coerced))], False),
        )
        for replies, completed in scenarios:
            with self.subTest(replies=[reply[:2] for reply in replies]):
                caps = []

                def handle(req):
                    status, reason, content = replies[len(caps)]
                    caps.append(json.loads(req.content)["max_output_tokens"])
                    return httpx.Response(200, headers={"x-request-id": f"req_{len(caps)}"}, json={
                        "id": f"resp_{len(caps)}", "object": "response", "status": status, "created_at": 1,
                        "model": "gpt-6-luna", "incomplete_details": {"reason": reason} if reason else None,
                        "output": [{"type": "message", "id": "msg", "role": "assistant", "status": status,
                                    "content": [{"type": "output_text", "text": content, "annotations": []}]}],
                        "usage": {"input_tokens": 200, "input_tokens_details": {"cached_tokens": 100},
                                  "output_tokens": 50, "output_tokens_details": {"reasoning_tokens": 10},
                                  "total_tokens": 250},
                    })

                with OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
                    result = extract_document(doc, client, "gpt-6-luna", "low",
                                              max_output_tokens=6_000, retry_max_output_tokens=12_000)
                self.assertEqual(caps, [6_000, 12_000][:len(replies)])
                self.assertEqual(result.output is not None, completed)
                self.assertAlmostEqual(result.estimated_cost, len(replies) * .000036)
                self.assertTrue(all(call["response"]["request_id"] for call in result.exchanges))
                self.assertEqual(sum(call["response"]["tokens"]["reasoning"] for call in result.exchanges),
                                 10 * len(replies))
                if len(replies) == 2:
                    self.assertEqual(result.exchanges[-1]["retry_reason"], "max_output_tokens")

    def test_agent1_image_renders_visible_pdf_annotations(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=200, height=100)
            page.insert_text((25, 35), "Example text")
            patch = page.add_rect_annot(pymupdf.Rect(20, 20, 90, 40))
            patch.set_colors(fill=(0, 0, 0), stroke=(0, 0, 0))
            patch.update()
            doc = ingest("annotated.pdf", pdf.tobytes())
        inputs, _ = document_input(doc)
        raster = pymupdf.Pixmap(base64.b64decode(inputs[1]["image_url"].split(",", 1)[1]))
        self.assertLess(max(raster.pixel(120, 75)), 12)

    def test_tool_roundtrip_uses_only_authorized_address_and_preserves_raw_output(self):
        calls, provider_calls = [], []
        query = {"legal_name": "Test fixture", "country": "US", "registration_number": "CS-00000"}

        def handle(req):
            body = json.loads(req.content)
            calls.append(body)
            self.assertEqual(req.url.path, "/v1/responses")
            self.assertFalse(body["store"])
            self.assertEqual(body["reasoning"], {"effort": "low"})
            self.assertNotIn("golden", json.dumps(body))
            if len(calls) == 1:
                self.assertEqual(body["tools"], [LOOKUP_TOOL])
                output = [{"type": "function_call", "id": "fc_test", "name": LOOKUP_TOOL["name"],
                           "call_id": "call_test", "arguments": "{}", "status": "completed"}]
            else:
                self.assertEqual(body["input"][-1]["type"], "function_call_output")
                self.assertEqual(body["tool_choice"], "none")
                visible = json.loads(body["input"][-1]["output"])
                self.assertEqual(visible, {"source": "Business directory", "status": "found", "address": "Sample Street"})
                content = {"status": "found", "address": "Sample Street", "rationale": "Receipt matches"}
                output = [{"type": "message", "id": "msg_test", "role": "assistant", "status": "completed",
                           "content": [{"type": "output_text", "text": json.dumps(content), "annotations": []}]}]
            return httpx.Response(200, json={"id": "resp_test", "object": "response", "status": "completed",
                    "created_at": 1, "model": "gpt-5.4-mini", "output": output,
                    "usage": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
                              "input_tokens_details": {"cached_tokens": 0},
                              "output_tokens_details": {"reasoning_tokens": 0}}})

        def provider(value):
            provider_calls.append(value)
            return {"source": "Test fixture", "status": "found", "address": "Sample Street"}

        with OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            result = run_stage("address_verification", client, "gpt-5.4-mini", {"lookup": query},
                               authorized_address=query, provider=provider, effort="low")
        self.assertIsNone(result.error)
        self.assertEqual(result.output.address, "Sample Street")
        self.assertEqual(result.tool_result["source"], "Test fixture")
        self.assertEqual(provider_calls, [query])
        self.assertEqual(len(result.exchanges), 2)
        self.assertGreater(result.estimated_cost, 0)

    def test_nonvisual_agents_record_usage_for_malformed_structured_output(self):
        query = {"legal_name": "Example Business", "country": "US", "registration_number": "CS-00000"}
        for stage, receipt_count in (("validation", 1), ("address_verification", 2)):
            with self.subTest(stage=stage):
                requests = []

                def handle(req):
                    requests.append(json.loads(req.content))
                    if stage == "address_verification" and len(requests) == 1:
                        output = [{"type": "function_call", "id": "fc_test", "name": LOOKUP_TOOL["name"],
                                   "call_id": "call_test", "arguments": "{}", "status": "completed"}]
                    else:
                        output = [{"type": "message", "id": "msg", "role": "assistant", "status": "completed",
                                   "content": [{"type": "output_text", "text": "{", "annotations": []}]}]
                    return httpx.Response(200, headers={"x-request-id": f"req_{len(requests)}"}, json={
                        "id": f"resp_{len(requests)}", "object": "response", "status": "completed",
                        "created_at": 1, "model": "gpt-5.4-mini", "output": output,
                        "usage": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
                                  "input_tokens_details": {"cached_tokens": 10},
                                  "output_tokens_details": {"reasoning_tokens": 3}},
                    })

                def provider(_query):
                    return {"status": "not_found"}

                with OpenAI(api_key="fixture", http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
                    context = {"ambiguous_fields": [{"field": "address", "document_value": "12 Willow Street",
                                                     "merchant_value": "Willow Street 12",
                                                     "source_excerpt": "12 Willow Street"}]} if stage == "validation" else {}
                    result = run_stage(stage, client, "gpt-5.4-mini", context, effort="low", provider=provider,
                                       authorized_address=query if stage == "address_verification" else None)
                self.assertEqual(len(requests), receipt_count)
                self.assertIsNone(result.output)
                self.assertIsNotNone(result.error)
                self.assertGreater(result.estimated_cost, 0)
                self.assertEqual(len(result.exchanges), receipt_count)
                for index, exchange in enumerate(result.exchanges, start=1):
                    self.assertEqual(exchange["response"]["request_id"], f"req_{index}")
                    self.assertEqual(exchange["response"]["tokens"], {"input": 100, "output": 10,
                                                                       "cached": 10, "reasoning": 3})


class StreamlitFlow(unittest.TestCase):
    @staticmethod
    def click(app, label):
        return next(button for button in app.button if button.label == label).click().run()

    def test_baseline_live_approval_and_review_navigation(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=10).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Accept payments")
        self.assertIn("Legal business name", [caption.value for caption in app.caption])
        self.assertIn("Document expiry date", [caption.value for caption in app.caption])
        self.assertIn("Check a matching document", app.selectbox(key="demo-scenario").options)
        self.assertIn("Verify your business", [heading.value for heading in app.subheader])
        completed = [item.proto.body for item in app.get("html") if "cedar-completed" in item.proto.body]
        self.assertTrue(any("Business details" in item for item in completed))
        self.click(app, "Review & activate")
        self.assertIn("Review and activate", [heading.value for heading in app.subheader])
        self.click(app, "Verify business")
        self.assertIn("Verify your business", [heading.value for heading in app.subheader])
        app.radio(key="workflow").set_value("Before AI").run()
        uploader, = app.get("file_uploader")
        self.assertTrue(uploader.proto.id.endswith("upload-CP-V201-Before AI"))
        self.assertEqual(list(uploader.proto.type), [".pdf", ".png", ".jpg", ".jpeg"])
        self.assertTrue(next(button for button in app.button if button.label == "Submit uploaded document").disabled)
        app.button(key="sample-CP-V201-Before AI").click().run()
        self.assertTrue(any("Risk Operations will review" in message.value for message in app.info))
        self.assertFalse(app.metric)
        self.click(app, "Go to home")
        self.assertEqual(app.title[0].value, "Home")
        self.assertTrue(any("Payments are disabled until" in message.value for message in app.warning))
        metrics = {metric.label: metric.value for metric in app.metric}
        self.assertEqual(metrics, {"Gross volume": "US$0.00", "Transactions": "0",
                                   "Refunds": "0", "Payments": "Disabled"})
        self.assertEqual([tab.label for tab in app.tabs], ["Transactions", "Account activity"])
        app.selectbox(key="cedar-activity-period").set_value("Last 30 days").run()
        self.assertTrue(app.dataframe[0].value.empty)
        self.click(app, "Return to verification")
        self.assertIn("Review and activate", [heading.value for heading in app.subheader])
        profile = panel_manifest()["cases"][0]["profile"]
        result = {"stages": address_stages(profile), "outcome": "verified", "reason": "Test policy pass",
                  "latency_ms": 500, "estimated_cost": None}
        app.radio(key="workflow").set_value("After AI").run()
        app.radio(key="investigation-CP-V201").set_value("Live AI").run()
        with patch("kyb.agents.investigate", return_value=result):
            app.button(key="same-CP-V201-After AI").click().run()
        self.assertEqual([message.value for message in app.success], ["Your business is verified."])
        before = app.session_state["cases"][("CP-V201", "Before AI")]
        after = app.session_state["cases"][("CP-V201", "After AI")]
        self.assertEqual(before["document"].data, after["document"].data)
        self.assertEqual(before["submitted_profile"], after["submitted_profile"])
        self.assertIn("Review and activate", [heading.value for heading in app.subheader])
        self.assertNotIn("Submit another document", [button.label for button in app.button])
        self.click(app, "Verify business")
        self.assertIn("Verify your business", [heading.value for heading in app.subheader])
        self.assertNotIn("Submit included sample", [button.label for button in app.button])
        self.click(app, "View verification status")
        self.assertIn("Review and activate", [heading.value for heading in app.subheader])
        self.click(app, "Go to home")
        self.assertEqual(app.title[0].value, "Home")
        self.assertFalse(any("Payments are disabled until" in message.value for message in app.warning))
        self.assertIn("Enabled", next(metric.value for metric in app.metric if metric.label == "Payments"))
        for view in ("Risk Operations", "Evaluation lab", "Business impact"):
            app.radio(key="workspace").set_value(view).run()
            self.assertFalse(app.exception)
            self.assertNotIn("Inspect field or finding", [item.label for item in app.selectbox])

    def test_manual_review_requires_source_evidence_before_activation(self):
        app = AppTest.from_file(str(ROOT / "app.py")).run()
        app.radio(key="workflow").set_value("Before AI").run()
        app.button(key="sample-CP-V201-Before AI").click().run()
        self.click(app, "View in Risk Operations")
        self.click(app, "Record reviewer disposition")
        case = app.session_state["cases"][("CP-V201", "Before AI")]
        self.assertEqual(case["outcome"], "review")
        self.click(app, "Continue review")
        specimen = panel_manifest()["cases"][0]["specimen"]
        key = "manual-CP-V201-CP-V201.pdf"
        for field in FIELDS:
            app.text_input(key=f"{key}-{field}").set_value(specimen[field])
        app.text_input(key=f"{key}-heading").set_value(specimen["heading"])
        app.text_input(key=f"{key}-issuer").set_value(specimen["issuer"])
        app.selectbox(key=f"{key}-language").set_value("English")
        app.selectbox(key=f"{key}-visual").set_value("No suspicious changes")
        app.text_input(key=f"{key}-visual-source").set_value("Page 1. Uniform field typography and placement.")
        self.click(app, "Record reviewer disposition")
        self.assertFalse(app.exception)
        self.assertEqual(case["outcome"], "human_verified")
        app.radio(key="workspace").set_value("Merchant onboarding").run()
        self.click(app, "Go to home")
        self.assertIn("Enabled", next(metric.value for metric in app.metric if metric.label == "Payments"))

    def test_genuine_replay_is_read_only_and_keeps_payments_disabled(self):
        app = AppTest.from_file(str(ROOT / "app.py")).run()
        app.radio(key="workflow").set_value("After AI").run()
        app.selectbox(key="demo-scenario").set_value("Recorded smoke · Northstar Goods").run()
        with patch("kyb.agents.investigate", side_effect=AssertionError("Replay must not use live inference")):
            app.button(key="sample-CP-K102-After AI").click().run()
        self.assertFalse(app.exception)
        case = app.session_state["cases"][("CP-K102", "After AI")]
        self.assertTrue(case["replay"])
        self.assertEqual(case["outcome"], "review")
        for _ in range(6):
            self.click(app, "Show next recorded finding")
        self.assertTrue(any("Historical decision" in message.value for message in app.info))
        self.click(app, "View in Risk Operations")
        self.assertFalse(any("Record reviewer disposition" == button.label for button in app.button))
        app.radio(key="workspace").set_value("Merchant onboarding").run()
        self.click(app, "Go to home")
        self.assertEqual(next(metric.value for metric in app.metric if metric.label == "Payments"), "Disabled")

    def test_merchant_can_edit_only_the_four_submitted_fields(self):
        app = AppTest.from_file(str(ROOT / "app.py")).run()
        app.radio(key="workflow").set_value("After AI").run()
        inputs = {entry.label: entry for entry in app.text_input}
        self.assertEqual(set(inputs), {"Legal business name", "Registration number",
                                       "Registered business address", "Document expiry date"})
        inputs["Document expiry date"].set_value("not a date")
        self.click(app, "Save business details")
        self.assertTrue(app.error)
        next(entry for entry in app.text_input if entry.label == "Document expiry date").set_value("2029-12-05")
        self.click(app, "Save business details")
        self.assertFalse(app.error)
        result = {"stages": {}, "outcome": "review", "reason": "Fixture mismatch", "latency_ms": 0,
                  "estimated_cost": None}
        app.radio(key="investigation-CP-V201").set_value("Live AI").run()
        with patch("kyb.agents.investigate", return_value=result) as investigate_mock:
            app.button(key="sample-CP-V201-After AI").click().run()
        self.assertEqual(investigate_mock.call_args.args[1]["expiry_date"], "2029-12-05")

    def test_eval_lab_previews_actual_specimens_and_preserves_local_eligibility(self):
        app = AppTest.from_file(str(ROOT / "app.py")).run()
        app.radio(key="workspace").set_value("Evaluation lab").run()
        self.assertEqual([tab.label for tab in app.tabs], ["Results", "Sample documents", "Run a test"])
        cards = list(app.tabs[0].children.values())
        names = ["CedarLens — Document understanding", "CedarGuard — Visual tampering detection",
                 "CedarMatch — Merchant information validation", "CedarLocate — Independent address verification",
                 "Verification Decision Engine", "End-to-End Evaluation"]
        self.assertEqual(len(cards), len(names))
        for name, card in zip(names, cards):
            self.assertTrue(card.label.startswith(f"**{name}"), card.label)
            self.assertFalse(card.proto.expanded)
        for card in cards[:2]:
            ranking = next(table.value for table in card.dataframe if "Overall score" in table.value)
            self.assertEqual(len(ranking), 16)
            astra = ranking[ranking["Model"] == "gpt-6.2-astra"]
            self.assertEqual(set(astra["Reasoning effort"]), {"low", "medium", "high", "xhigh", "max"})
        lens, guard, match, locate, decision_card, workflow = cards
        lens_measurements = next(table.value for table in lens.dataframe if "Cost basis" in table.value
                                 and "Estimated API cost per document (US$)" in table.value)
        lens_max = lens_measurements[(lens_measurements["Model"] == "gpt-6.2-astra")
                                     & (lens_measurements["Reasoning effort"] == "max")].iloc[0]
        self.assertGreater(lens_max["Service failures"], 0)
        guard_measurements = next(table.value for table in guard.dataframe if "Manipulations missed (LOW)" in table.value)
        self.assertEqual(guard_measurements.iloc[0]["Manipulations detected"], "30/50 (60%)")
        self.assertEqual(guard_measurements.iloc[0]["Unmanipulated receipts cleared"], "37/50 (74%)")
        self.assertEqual(guard_measurements.iloc[0]["Inconclusive or unavailable"], "0/100")
        self.assertTrue(any("5/10 (50%)" in table.value.to_string() for table in guard.table))
        expected_sections = [
            "Scoring Methodology and Rationale", "Underlying Measurements", "Dataset, Holdout and Limitations",
            "Agent Details", "Request and Response Traces",
        ]
        for card, score, route in zip(cards[:4], ("85.56", "65.21", "97.22", "78.00"),
                                     ("GPT-6.2 Sol (Medium)", "GPT-6.2 Sol (Medium)",
                                      "GPT-6 Luna (Medium)", "GPT-6 Luna (Low)")):
            self.assertIn(f"**{score} / 100** selected score · {route}", card.label)
            ranking = next(table.value for table in card.dataframe if "Overall score" in table.value)
            self.assertEqual(sum(ranking["Model"].str.endswith(" · Selected")), 1)
            self.assertEqual([box.label for box in card.children.values() if box.type == "expander"][:5],
                             expected_sections)
        measurements = next(table.value for table in locate.dataframe if "Address discovery" in table.value)
        match_ranking = next(table.value for table in match.dataframe if "Overall score" in table.value)
        self.assertEqual(len(match_ranking), 11)
        self.assertEqual(len(measurements), 16)
        self.assertEqual(measurements.iloc[0]["Address discovery"], "16/20 (80%)")
        self.assertEqual(measurements.iloc[0]["High-quality evidence"], "13/20 (65%)")
        self.assertTrue(any("118/597" in item.value and "4/237" in item.value for item in locate.markdown))
        self.assertTrue(any("6/7 final outcomes" in item.value and "4/7 automated" in item.value
                            for item in workflow.markdown))
        self.assertTrue(any("no complete live end-to-end evaluation" in item.value for item in workflow.markdown))
        previous = next(box for box in workflow.children.values() if box.type == "expander"
                        and box.label == "Previous workflow evaluations")
        self.assertFalse(previous.proto.expanded)
        self.assertFalse(any("Columbia Sportswear address lookup" in item.value for item in previous.markdown))
        self.assertTrue(any("20/20 deterministic decision checks passed" in item.value for item in decision_card.markdown))
        self.assertTrue(any("8/19 recorded executions" in item.value for item in decision_card.markdown))
        self.assertTrue(any("61.1%" in item.value and "100.0%" in item.value for item in match.markdown))
        guard_removal = next(box for box in guard.children.values() if box.type == "expander" and box.label == "Additional Experiments")
        self.assertEqual(len(guard_removal.dataframe[0].value), 16)
        traces = next(child for child in cards[2].children.values()
                      if child.type == "expander" and child.label == "Request and Response Traces")
        contract = cedarmatch_contract()
        self.assertIn(contract["system_prompt"], [entry.value for entry in traces.code])
        self.assertTrue(any(contract["prompt_version"] in item.value for item in traces.caption))
        self.assertEqual([json.loads(entry.value) for entry in traces.json],
                         [contract["input_structure"], contract["output_schema"]])
        comparison_sections = [box.label for box in app.expander]
        self.assertNotIn("Full prompts and response schemas", comparison_sections)
        self.assertNotIn("Full API request, prompt and response schema", comparison_sections)
        self.assertNotIn("Model stage to vary", [widget.label for widget in app.selectbox])
        specimen = app.selectbox(key="sample-document")
        self.assertEqual(len(specimen.options), len(PROFILES) + 7)
        specimen.set_value("CP-K129").run()
        self.assertFalse(app.exception)
        self.assertIn("Issuing authority obscured in image", [heading.value for heading in app.subheader])
        app.selectbox(key="evaluation-test-setup").set_value("Custom model comparison").run()
        self.assertFalse(app.exception)
        stages = next(widget.options for widget in app.selectbox if widget.label == "Model stage to vary")
        self.assertNotIn("Document eligibility", stages)


if __name__ == "__main__":
    unittest.main()
