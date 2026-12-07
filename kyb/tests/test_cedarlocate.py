import json
import os
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kyb.agents import routing_settings, run_stage
from kyb.cedarlocate import SEARCH_CALLS, AddressDiscovery, CandidateSource, Discovery, Source, assess, assess_addresses, load_registry, quality_for, run_lookup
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

    def test_long_quote_requires_independent_grounding(self):
        registry = deepcopy(REGISTRY)
        registry["verified_locations"][0]["source_passage"] = f"Our operating address is {ADDRESS}. Visits by appointment."
        for quote, expected in (
            (f"Our operating address is {ADDRESS}.", "match"),
            ("Our OPERATING address is:\n25 Main Street — Salem OR 97301!", "match"),
            (f"Our former address is {ADDRESS}.", "review"),
            (f"Our operating address is {ADDRESS}. Open every Sunday.", "review"),
            (f"Our operating address is {ADDRESS.replace('25', '26')}.", "review"),
            ("...", "review"),
        ):
            with self.subTest(quote=quote):
                discovery = answer(HIGH)
                discovery.sources[0].evidence = quote
                self.assertEqual(assess(discovery, QUERY, [HIGH], registry)[0], expected)

        discovery = answer(HIGH)
        discovery.sources[0].evidence = f"Our operating address is {ADDRESS}."
        self.assertEqual(assess(discovery, QUERY, [HIGH], REGISTRY)[0], "review")
        self.assertEqual(assess(discovery, QUERY, [], registry)[0], "review")
        self.assertEqual(assess(discovery, {**QUERY, "registration_number": "456"}, [HIGH], registry)[0], "review")
        discovery.merchant_name = "Another Shop LLC"
        self.assertEqual(assess(discovery, QUERY, [HIGH], registry)[0], "review")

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
        authority = "https://records.sos.state.or.us/ORSOSWebDrawer/Record/123/File/document"
        query, address = QUERY, ADDRESS
        for url, expected in ((authority, "match"), (UNKNOWN, "review")):
            with self.subTest(url=url):
                output = AddressDiscovery(merchant_name=query["legal_name"], status="FOUND",
                                          registration_number=query["registration_number"],
                                          sources=[CandidateSource(url=url, address=address, evidence=address,
                                                                   source_type="government_registry", address_type="registered_office")],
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

    def test_saved_hosted_receipt_accepts_an_unseen_authority_url(self):
        from kyb.submission_results import load_report

        saved = load_report("submission-validation-v2/live-2026-12-07-hosted-followup.json")["rows"][0]["address"]
        raw = saved["discovery"]
        source = CandidateSource(**raw["sources"][0], source_type="government_registry", address_type="business_location")
        # The archived response predates the source-type and registration-number fields.
        output = AddressDiscovery(merchant_name=raw["merchant_name"], registration_number=None, status=raw["status"],
                                  sources=[source], explanation=raw["explanation"])
        registry = {**load_registry(), "verified_locations": []}
        action, addresses, _ = assess_addresses(output, saved, saved["retrieved_urls"], registry)
        self.assertEqual((action, addresses), ("match", ["14375 NW Science Park Dr, Portland, OR 97229"]))
        wrong = output.model_copy(update={"registration_number": "999"})
        self.assertEqual(assess_addresses(wrong, saved, saved["retrieved_urls"], registry)[0], "review")
        spoof = source.model_copy(update={"url": "https://records.sos.state.or.us.example/filing"})
        self.assertEqual(assess_addresses(output.model_copy(update={"sources": [spoof]}), saved, [spoof.url], registry)[0],
                         "review")
        self.assertEqual(assess_addresses(output, saved, [], registry)[0], "fail")

    def test_multiple_applicable_and_ambiguous_addresses(self):
        second = "29 Queen Street, Salem, OR 97301"
        first = CandidateSource(url=HIGH, address=ADDRESS, evidence=ADDRESS,
                                source_type="company_website", address_type="headquarters")
        other = first.model_copy(update={"address": second, "evidence": ""})
        discovery = AddressDiscovery(merchant_name=QUERY["legal_name"], registration_number="123", status="FOUND",
                                     sources=[first, other], explanation="")
        self.assertEqual(assess_addresses(discovery, QUERY, [HIGH], REGISTRY)[:2], ("match", [ADDRESS, second]))
        branch = discovery.model_copy(update={"sources": [first.model_copy(update={"address_type": "branch"})]})
        self.assertEqual(assess_addresses(branch, QUERY, [HIGH], REGISTRY)[0], "review")
        self.assertEqual(assess_addresses(branch, {**QUERY, "locality": "Salem", "region": "OR"}, [HIGH], REGISTRY)[0],
                         "match")
        self.assertEqual(assess_addresses(discovery.model_copy(update={"status": "AMBIGUOUS"}), QUERY, [HIGH], REGISTRY)[0],
                         "review")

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
