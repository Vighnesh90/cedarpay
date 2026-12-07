import json
import unittest
from types import SimpleNamespace

import httpx
from openai import OpenAI

from kyb.cedarlocate import Discovery, assess, assess_workflow, load_registry
from kyb.core import FIELDS, address_lookup_eligible, compare, ingest, normalized, read_json
from kyb.demo.execution import public_reference_run
from kyb.demo_replay import restore_stages
from kyb.evaluate import reconciliation_checks, run
from kyb.manual_review import manual_disposition
from kyb.policy_replay import replay_workflow_receipts
from kyb.submission_results import load_report
from kyb.submission_smoke import ROUTES
from kyb.submission_validation import PUBLIC_REFERENCE_CASE, load_panel, specimen_pdf


def extraction_response(specimen):
    heading = specimen["heading"]
    values = {**{field: specimen[field] for field in FIELDS}, "issuing_authority": specimen["issuer"], "issue_date": None}
    return {
        "language": specimen["language"], "translation_uncertainty": None, "document_heading": heading,
        "document_kind": "address_evidence" if specimen["language"] == "es" else "registration_certificate",
        "heading_evidence": {"page": 1, "snippet": heading},
        "jurisdiction": "US", "classification_uncertainty": None,
        "classification_evidence": [{"page": 1, "snippet": heading}],
        "document_heading_translation": "Business Address Statement" if specimen["language"] == "es" else None,
        "fields": [
            {"name": field, "value": value, "normalized": normalized(field, value) if value else None,
             "certainty": "readable" if value else "missing", "alternatives": [], "translation": None,
             "evidence": {"page": 1, "snippet": value} if value else None}
            for field, value in values.items()
        ],
    }


def guard_response(altered):
    return {"visual_tampering": {
        "risk_level": "HIGH" if altered else "LOW", "rationale": "Offline transport fixture.",
        "signals": [{"signal": "Type transition and rectangular patch", "page_number": 1,
                     "affected_field": "registration_number",
                     "supporting_evidence": "The final glyphs have different weight and background."}] if altered else [],
    }}


class ValidationPreflight(unittest.TestCase):
    def test_panel_runs_real_policy_and_routes_over_offline_transport(self):
        panel = load_panel()
        models = {stage: model for stage, (model, _) in ROUTES.items()}
        efforts = {stage: effort for stage, (_, effort) in ROUTES.items()}
        requests = []
        progressed = []

        def handle(http_request):
            request = json.loads(http_request.content)
            case = panel["cases"][list(panel["cases"])[len(progressed)]]
            profile = case["profile"]
            schema = request["text"]["format"]["name"]
            route = {"Agent1Extraction": "extraction", "cedar_guard": "cedar_guard",
                     "SemanticMatching": "validation", "cedar_locate": "address_verification"}[schema]
            self.assertEqual((request["model"], request["reasoning"]["effort"]), ROUTES[route])
            requests.append((case["id"], route))
            output = []
            if schema == "Agent1Extraction":
                payload = extraction_response(case["specimen"])
            elif schema == "cedar_guard":
                payload = guard_response(case["specimen"]["altered_registration"])
            elif schema == "SemanticMatching":
                field, = json.loads(request["input"][0]["content"][0]["text"])["ambiguous_fields"]
                self.assertEqual(field["field"], "address")
                self.assertEqual(field["document_value"], "410 Lantern Avenue, Portland, OR 97205")
                self.assertEqual(field["merchant_value"], "Lantern Avenue 410, Portland, OR 97205")
                payload = {"fields": [{"field": "address", "outcome": "Match", "failure_reason": None,
                                       "explanation": "The street number is reordered. All components are unchanged."}]}
            else:
                self.assertEqual(request["tools"][0]["type"], "web_search")
                self.assertNotIn(profile["address"], request["input"])
                self.assertEqual(json.loads(request["input"])["registration_number"], profile["registration_number"])
                found = case["id"] == PUBLIC_REFERENCE_CASE
                self.assertIn("short, verbatim quote", request["instructions"])
                url = "https://records.sos.state.or.us/ORSOSWebDrawer/Record/5018952/File/document#page=1"
                address = "14375 NW Science Park Drive, Portland, OR 97229, USA" if found else None
                sources = [{"url": url, "address": address, "evidence": "14375 NW SCIENCE PARK DR PORTLAND OR 97229 USA"}
                           ] if found else []
                payload = {"merchant_name": profile["legal_name"], "status": "FOUND" if found else "NOT_FOUND",
                           "physical_address": address, "sources": sources, "explanation": "Mocked search response."}
                output.append({"type": "web_search_call", "id": "ws_test", "status": "completed",
                               "action": {"type": "search", "query": profile["legal_name"],
                                          "sources": [{"type": "url", "url": url}] if found else []}})
            output.append({"type": "message", "id": "msg_test", "status": "completed", "role": "assistant",
                           "content": [{"type": "output_text", "text": json.dumps(payload), "annotations": []}]})
            return httpx.Response(200, json={
                "id": "resp_test", "object": "response", "status": "completed", "created_at": 1,
                "model": request["model"], "output": output,
                "usage": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
                          "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
            })

        with OpenAI(api_key="offline-fixture", max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            report = run(list(panel["cases"]), models, progress=progressed.append, efforts=efforts, client=client, panel=panel)
        self.assertEqual(len(requests), 17)
        self.assertEqual(report["workflow_observed_counts"], {
            "Exact disposition": (7, 7), "Eligible approval rate": (4, 4), "Automation coverage": (6, 7),
            "Manual-review rate": (0, 7), "False approvals": (0, 3), "False rejections": (0, 4),
        })
        for case_id, row in zip(panel["cases"], report["rows"]):
            self.assertEqual(row["expected"]["outcome"], row["actual"], (case_id, row["reason"]))
            self.assertEqual({key: [7, 7] for key in report["metrics"] if key.startswith("Route ·")},
                             {key: value for key, value in report["metrics"].items() if key.startswith("Route ·")})
        self.assertEqual(report["metrics"]["Extraction · supported heading translation"], [1, 1])
        semantic = next(row for row in report["rows"] if row["id"] == "CP-V203")
        self.assertEqual(semantic["checks"]["Validation · field agreement"], [4, 4])
        hosted = next(row for row in report["rows"] if row["id"] == PUBLIC_REFERENCE_CASE)
        self.assertEqual(hosted["address"]["routing"], "match")
        self.assertTrue(hosted["address"]["discovery"]["physical_address"].endswith(", USA"))
        self.assertEqual(hosted["address"]["address"], "14375 NW Science Park Drive, Portland, OR 97229")
        self.assertTrue(hosted["route_invocations"]["hosted_search"])
        self.assertEqual(report["dataset"]["sha256"], panel["sha256"])
        altered = next(row for row in report["rows"] if row["id"] == "CP-V206")
        self.assertEqual(set(altered["stages"]), {"extraction", "cedar_guard", "decision"})

    def test_all_bound_receipts_replay_under_the_new_policy(self):
        archived = load_report("submission-validation-v2/live-2026-12-07-initial.json")
        self.assertEqual(load_panel(historical=True)["sha256"], archived["dataset"]["sha256"])
        self.assertNotEqual(load_panel()["sha256"], archived["dataset"]["sha256"])
        rows = replay_workflow_receipts()
        self.assertEqual(len(rows), 19)
        changed = [row for row in rows if row["historical_decision"] != row["current_decision"]]
        self.assertCountEqual([row["case"] for row in changed], ["CP-K103", "CP-K104", "CP-K126", "CP-K129", "CP-V206"])
        self.assertTrue(all(row["visual_risk"] == "HIGH" and row["current_decision"] == "resubmit" for row in changed))
        self.assertEqual({row["case"]: row["current_expected"] for row in changed},
                         {"CP-K103": "verified", "CP-K104": "review", "CP-K126": "resubmit",
                          "CP-K129": "review", "CP-V206": "resubmit"})

    def test_new_registry_binding_preserves_the_review_of_the_live_paraphrases(self):
        report = load_report("submission-validation-v2/live-2026-12-07-initial.json")
        row = next(item for item in report["rows"] if item["id"] == PUBLIC_REFERENCE_CASE)
        receipt = row["address"]
        output = Discovery.model_validate(receipt["discovery"])
        action, evidence = assess(output, receipt, receipt["retrieved_urls"], load_registry())
        self.assertEqual(row["actual"], "review")
        self.assertEqual(action, "review")
        self.assertTrue(all(item["support"] == "inconclusive" for item in evidence))

    def test_columbia_followup_citations_are_reassessed_without_changing_the_archive(self):
        run = public_reference_run(followup=True)
        receipt = run["stages"]["address_verification"]["tool_result"]
        discovery = Discovery.model_validate(receipt["discovery"])
        route, evidence, candidates = assess_workflow(discovery, receipt, receipt["retrieved_urls"], load_registry())
        self.assertEqual(route, "match")
        self.assertEqual(candidates, ["14375 NW Science Park Dr, Portland, OR 97229"])
        self.assertEqual([(row["quality"], row["support"]) for row in evidence],
                         [("HIGH_QUALITY", "inconclusive"), ("HIGH_QUALITY", "supports")])
        self.assertEqual(run["actual"], "review")
        self.assertEqual(receipt["routing"], "review")

        fixture = load_panel()["cases"][PUBLIC_REFERENCE_CASE]
        profile = fixture["profile"]
        doc = ingest(profile["file"], fixture["source"])
        stages = restore_stages(run["stages"])
        evidence_inputs = [stages[name].output for name in ("extraction", "identification", "cedar_guard")]
        self.assertTrue(address_lookup_eligible(fixture["policy"], profile, doc, *evidence_inputs))
        self.assertFalse(address_lookup_eligible(read_json("policies"), profile, doc, *evidence_inputs))

    def test_semantic_gold_does_not_depend_on_comparator(self):
        observed, submitted = "410 Lantern Avenue, Portland, OR 97205", "Lantern Avenue 410, Portland, OR 97205"
        state = compare("address", observed, submitted)
        self.assertEqual(state, "Material mismatch")
        fields = [("address", submitted, observed, state)]
        result = {"address": [SimpleNamespace(observed=observed, submitted=submitted, state="Normalized match")]}
        for gold, expected in (("agree", [1, 1]), ("disagree", [0, 1]), ("abstain", [0, 1])):
            metrics = {}
            reconciliation_checks(metrics, result, fields, {"address": gold})
            self.assertEqual(metrics["Validation · field agreement"], expected)
        result["address"][0].observed = "Different unsupported value"
        metrics = {}
        reconciliation_checks(metrics, result, fields, {"address": "agree"})
        self.assertEqual(metrics["Validation · field agreement"], [0, 1])

    def test_frozen_specimens_reproduce_and_manual_review_preserves_safety(self):
        panel = load_panel()
        policy = read_json("policies")
        self.assertNotEqual(policy["requirements"]["Business registration"]["identifier_patterns"],
                            panel["cases"][PUBLIC_REFERENCE_CASE]["policy"]["requirements"]["Business registration"]
                            ["identifier_patterns"])
        for case in panel["cases"].values():
            self.assertEqual(specimen_pdf(case), case["source"])
            source = case["specimen"]
            document = ingest(case["profile"]["file"], case["source"])
            self.assertEqual(document.pages, 1)
            self.assertIn(source["issuer"], document.source_text(1))
            self.assertIn("Estados Unidos (US)" if source["language"] == "es" else "United States (US)",
                          document.source_text(1))
            inputs = {"heading": source["heading"], "heading_page": 1, "issuer": source["issuer"],
                      "language": "Other language" if source["language"] == "es" else "English", "translation": "",
                      "values": {field: source[field] or "" for field in FIELDS}, "pages": dict.fromkeys(FIELDS, 1),
                      "visual": "Suspicious changes" if source["altered_registration"] else "No suspicious changes",
                      "visual_evidence": "Page 1, inspected registration area.",
                      "match_notes": "Source and application contain matching address components."}
            disposition, reason = manual_disposition(case["profile"], document, case["policy"], inputs)
            expected = {"CP-V201": "human_verified", "CP-V203": "human_verified", "CP-V207": "resubmit"}
            self.assertEqual(disposition, expected.get(case["id"], "review"), reason)
            if source["language"] == "es":
                inputs["translation"] = "Business address statement, issued in the United States and valid through 31 December 2029."
                self.assertEqual(manual_disposition(case["profile"], document, case["policy"], inputs)[0], "human_verified")
