import json
import os
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kyb.agents import routing_settings, run_stage
from kyb.cedarlocate import SEARCH_CALLS, Discovery, Source, assess, assess_workflow, load_registry, quality_for, run_lookup
from kyb.cedarlocate_eval import CANDIDATES, DEFAULT_DATASET, execute, grade, load_dataset, score_report


QUERY = {"legal_name": "Test Shop LLC", "country": "US", "registration_number": "123"}
ADDRESS = "25 Main Street, Salem, OR 97301"
HIGH = "https://testshop.example/contact"
LOW = "https://social.example/testshop"
UNKNOWN = "https://location.example/testshop"
REGISTRY = {
    "rules": [{"domain": "social.example", "quality": "LOW_QUALITY"}],
    "official_sites": [{**QUERY, "domain": "testshop.example", "path_pattern": "/contact"}],
    "verified_locations": [{**QUERY, "url": url, "address": ADDRESS, "excerpt": ADDRESS} for url in (HIGH, LOW)],
    "judgments": [],
}


def answer(*sources, address=ADDRESS, status="FOUND"):
    return Discovery(merchant_name=QUERY["legal_name"], status=status, physical_address=address,
                     sources=[Source(url=url, address=address, evidence=ADDRESS) for url in sources], explanation="Test.")


class CedarLocateTests(unittest.TestCase):
    def test_exact_hosts_and_paths(self):
        self.assertEqual(quality_for(HIGH, QUERY, REGISTRY), "HIGH_QUALITY")
        for url in ("https://testshop.example.evil.invalid/contact",
                    "https://testshop.example/contact-us", "https://testshop.example@evil.invalid/contact",
                    "https://unknown.example/?page=testshop.example/contact"):
            with self.subTest(url=url):
                self.assertEqual(quality_for(url, QUERY, REGISTRY), "UNKNOWN")
        self.assertEqual(quality_for(HIGH, QUERY, REGISTRY, retrieved=False), "LOW_QUALITY")

    def test_reviewed_evidence_routing(self):
        self.assertEqual(assess(answer(HIGH), QUERY, [HIGH], REGISTRY)[0], "match")
        self.assertEqual(assess(answer(LOW), QUERY, [LOW], REGISTRY)[0], "fail")
        self.assertEqual(assess(answer(UNKNOWN), QUERY, [UNKNOWN], REGISTRY)[0], "review")
        self.assertEqual(assess(answer(HIGH), QUERY, [], REGISTRY)[0], "review")
        self.assertEqual(assess(answer(HIGH), {**QUERY, "registration_number": "456"}, [HIGH], REGISTRY)[0],
                         "review")
        self.assertEqual(assess(answer(LOW, HIGH), QUERY, [LOW, HIGH], REGISTRY)[0], "match")
        conflict = answer(HIGH, UNKNOWN)
        conflict.sources[1].address = "25 Other Street, Salem, OR 97301"
        self.assertEqual(assess(conflict, QUERY, [HIGH, UNKNOWN], REGISTRY)[0], "review")
        self.assertEqual(assess(answer(address=None, status="AMBIGUOUS"), QUERY, [], REGISTRY)[0], "review")
        self.assertEqual(assess(answer(address=None, status="NOT_FOUND"), QUERY, [], REGISTRY)[0], "fail")

    def test_workflow_accepts_a_neutral_label_around_the_exact_reviewed_address(self):
        response = answer(HIGH)
        for wording, expected in (
            (f"The company's headquarters are located at {ADDRESS}", "match"),
            (f"Business address: {ADDRESS}.", "match"),
            (f"The company's headquarters are not located at {ADDRESS}", "review"),
            (f"Our former headquarters are located at {ADDRESS}", "review"),
            (f"Business address: {ADDRESS}, formerly used", "review"),
        ):
            with self.subTest(wording=wording):
                response.sources[0].evidence = wording
                action, rows, _ = assess_workflow(response, QUERY, [HIGH], REGISTRY)
                self.assertEqual(action, expected)
                self.assertIn("support_reason", rows[0])
                self.assertEqual(assess(response, QUERY, [HIGH], REGISTRY)[0], "review")

    def test_oregon_viewer_alias_keeps_the_government_filing_identity_scope(self):
        root = "https://records.sos.state.or.us/ORSOSWebDrawer/Record"
        reviewed = f"{root}/101/File/document"
        registry = {"rules": [], "verified_locations": [
            {**QUERY, "url": reviewed, "address": ADDRESS, "excerpt": ADDRESS},
        ]}
        for url, number, expected in (
            (f"{root}/101/file/browserviewable?inline=true#page=1", QUERY["registration_number"], "match"),
            (f"{root}/102/file/browserviewable?inline=true", QUERY["registration_number"], "review"),
            (f"{root}/101/file/browserviewable?inline=true", "456", "review"),
        ):
            with self.subTest(url=url, number=number):
                outcome, rows, _ = assess_workflow(answer(url), {**QUERY, "registration_number": number}, [url], registry)
                self.assertEqual(outcome, expected)
                self.assertEqual(rows[0]["quality"], "HIGH_QUALITY")
                self.assertEqual(rows[0]["identity_bound"], expected == "match")

    def test_two_equal_accuracy_components(self):
        case = {"merchant": QUERY, "expected_status": "FOUND", "reference_address": ADDRESS}
        self.assertEqual(grade(case, answer(HIGH, address=ADDRESS.replace("Street", "St.")), [HIGH], REGISTRY)[:2],
                         (1, 1))
        self.assertEqual(grade(case, answer(LOW), [LOW], REGISTRY)[:2], (1, 0))
        self.assertEqual(grade(case, answer(HIGH, address=ADDRESS.replace("25", "29")), [HIGH], REGISTRY)[:2],
                         (0, 0))
        case["expected_status"] = "NOT_FOUND"
        self.assertEqual(grade(case, answer(address=None, status="NOT_FOUND"), [], REGISTRY)[:2], (1, 1))

    def test_web_search_request_excludes_gold_and_keeps_tool_price(self):
        client = Mock()
        response = Mock()
        response.status = "completed"
        search = Mock(type="web_search_call")
        search.action = SimpleNamespace(sources=[SimpleNamespace(url=HIGH)], url=None)
        message = Mock(type="message", status="completed")
        message.content = [SimpleNamespace(type="output_text", text=answer(HIGH).model_dump_json(), annotations=[])]
        response.output = [search, message]

        def exchange(client, request, view, result):
            self.assertEqual(json.loads(request["input"]), QUERY)
            self.assertEqual(request["tools"][0]["type"], "web_search")
            self.assertTrue(request["text"]["format"]["strict"])
            self.assertEqual(request["include"], ["web_search_call.action.sources"])
            result.exchanges.append({"response": {"model": "gpt-6-luna", "tokens": {"input": 1000, "cached": 0,
                                                                                  "output": 100},
                                                  "output": [{"type": "web_search_call"}]}})
            return response

        result = run_lookup(client, "gpt-6-luna", {**QUERY, "reference_address": ADDRESS}, effort="low", cap=500,
                            registry=REGISTRY, exchange_runner=exchange)
        self.assertEqual(result.tool_result["routing"], "match")
        self.assertAlmostEqual(result.estimated_cost, .01015)

    def test_integrated_address_stage_uses_approved_hosted_search_and_runtime_registry(self):
        stage = "address_verification"
        with patch.dict(os.environ, {}, clear=True), patch("kyb.agents.load_dotenv"):
            models, efforts = routing_settings()
        self.assertEqual((models[stage], efforts[stage]), ("gpt-6-luna", "low"))

        registry = load_registry()
        self.assertEqual(registry["judgments"], [])
        alternate = next(record for record in registry["verified_locations"]
                         if record["url"] == "https://ssir.org/newsstand")
        query = {"legal_name": alternate["legal_name"], "country": alternate["country"]}
        for url, expected in ((alternate["url"], "match"), (UNKNOWN, "review")):
            with self.subTest(url=url):
                address = alternate["address"]
                output = Discovery(merchant_name=query["legal_name"], status="FOUND", physical_address=address,
                                   sources=[Source(url=url, address=address, evidence=alternate["excerpt"])],
                                   explanation="Test.")
                search = SimpleNamespace(type="web_search_call",
                                         action=SimpleNamespace(sources=[SimpleNamespace(url=url)], url=None))
                message = SimpleNamespace(type="message", status="completed", content=[
                    SimpleNamespace(type="output_text", text=output.model_dump_json(), annotations=[]),
                ])
                response = SimpleNamespace(status="completed", output=[search, message])
                send = Mock(return_value=response)
                result = run_stage(stage, Mock(), models[stage], {}, authorized_address=query, effort=efforts[stage],
                                   exchange_runner=send)
                request = send.call_args.args[1]
                self.assertEqual(request["model"], "gpt-6-luna")
                self.assertEqual(request["reasoning"], {"effort": "low"})
                self.assertEqual(request["tools"][0]["type"], "web_search")
                self.assertEqual(request["max_tool_calls"], SEARCH_CALLS)
                self.assertEqual(json.loads(request["input"]), query)
                self.assertEqual(result.tool_result["routing"], expected)
                self.assertEqual(result.tool_result["trusted"], expected == "match")
                self.assertEqual(result.output.address, address if expected == "match" else None)

    def test_blind_review_deduplicates_and_regrades_without_calls(self):
        case = {"id": "case", "split": "development", "merchant": QUERY, "expected_status": "FOUND", "reference_address": ADDRESS, "sources": []}
        row = {"case_id": "case", "discovery": answer(UNKNOWN).model_dump(), "retrieved_urls": [UNKNOWN],
               "estimated_cost_usd": .01, "latency_ms": 100, "tokens": {}}
        raw = {"split": "development", "manifest_sha256": "frozen", "case_definitions": [case],
               "configurations": [{"model": name, "reasoning": "low", "rows": [row]} for name in ("one", "two")]}
        dataset = {"cases": [case]}
        report = score_report(raw, dataset, "frozen", REGISTRY)
        self.assertEqual(report["ranking_status"], "review_required")
        self.assertEqual(len(report["review"]), 1)
        self.assertNotIn("model", report["review"][0])
        registry = deepcopy(REGISTRY)
        registry["judgments"] = [{"key": report["review"][0]["key"], "quality": "HIGH_QUALITY", "support": "supports"}]
        approved = score_report(raw, dataset, "frozen", registry)
        self.assertEqual(approved["ranking_status"], "ranked")
        self.assertEqual(approved["configurations"][0]["scores"]["overall"], 100)

    def test_dataset_split_and_candidate_count(self):
        dataset, _ = load_dataset(DEFAULT_DATASET)
        self.assertEqual(len(dataset["cases"]), 26)
        self.assertEqual(len(CANDIDATES), 16)

    def test_compatibility_is_reusable_and_expenditure_does_not_stop_case_rounds(self):
        dataset = {"cases": [{"id": "a", "split": "development", "merchant": QUERY},
                             {"id": "b", "split": "development", "merchant": QUERY}]}
        stage = SimpleNamespace(output=object(), exchanges=[{"response": {
            "estimated_cost_usd": 12.0, "tokens": {"input": 10, "output": 20, "cached": 0}
        }}], estimated_cost=12.0, evaluation_outcome="gradable", evaluation_attempts=1,
            latency_ms=3, error=None, tool_result={})
        client = Mock()
        with patch("kyb.cedarlocate_eval.CANDIDATES", [("gpt-6-luna", "none")]), \
                patch("kyb.cedarlocate_eval.run_once", return_value=stage) as run:
            preflight = execute(client, dataset, "manifest", REGISTRY, "development", lambda _: None, preflight=True)
            self.assertEqual(run.call_args.args[3]["legal_name"], "CedarLocate capability probe")
            self.assertEqual(preflight["known_expenditure_usd"], 12.0)
            result = execute(client, dataset, "manifest", REGISTRY, "development", lambda _: None, compatibility=preflight)
        self.assertEqual(run.call_count, 3)
        self.assertEqual(result["known_expenditure_usd"], 24.0)
        self.assertEqual(result["reused_preflight_known_expenditure_usd"], 12.0)
        self.assertEqual(result["unpriced_attempts"], 0)
        self.assertEqual(len(result["configurations"][0]["rows"]), 2)

    def test_development_registry_covers_verified_locations_without_holdout(self):
        dataset, digest = load_dataset(DEFAULT_DATASET)
        self.assertEqual(digest, "0b5f9ecc646a7fcf59811b221832cac36c42d3f201fdfd312fddd4d219089dba")
        registry = load_registry()
        for case in dataset["cases"]:
            if case["split"] == "holdout":
                self.assertFalse(any(row["legal_name"] == case["merchant"]["legal_name"]
                                     for row in registry["verified_locations"]))
            elif case["expected_status"] == "FOUND":
                [source] = [ref for ref in case["sources"] if ref["category"] != "registry_identity"]
                query = case["merchant"]
                self.assertEqual(quality_for(source["url"], query, registry), "HIGH_QUALITY")
                output = Discovery(merchant_name=query["legal_name"], status="FOUND",
                                   physical_address=case["reference_address"], explanation="Test.",
                                   sources=[Source(url=source["url"], address=case["reference_address"],
                                                   evidence=source["evidence"])])
                self.assertEqual(grade(case, output, [source["url"]], registry)[:2], (1, 1))
                output.sources[0].evidence = "Invented address evidence."
                self.assertEqual(grade(case, output, [source["url"]], registry)[:2], (1, 0))

    def test_gold_source_label_cannot_promote_an_unvetted_website(self):
        case = {"id": "case", "split": "development", "merchant": QUERY, "expected_status": "FOUND",
                "reference_address": ADDRESS, "sources": [{"category": "merchant", "url": UNKNOWN, "evidence": ADDRESS}]}
        row = {"case_id": "case", "discovery": answer(UNKNOWN).model_dump(), "retrieved_urls": [UNKNOWN],
               "estimated_cost_usd": .01, "latency_ms": 100, "tokens": {}}
        raw = {"split": "development", "manifest_sha256": "frozen", "case_definitions": [case],
               "configurations": [{"model": "test", "reasoning": "low", "rows": [row]}]}
        report = score_report(raw, {"cases": [case]}, "frozen", REGISTRY)
        self.assertEqual(report["ranking_status"], "review_required")
        self.assertEqual(report["configurations"][0]["accuracy"]["high_quality_evidence"]["correct"], 0)
        self.assertEqual(report["review"][0]["quality"], "UNKNOWN")
