"""Exercise unseen public-source grounding with an offline evidence transport."""

import unittest
from unittest.mock import Mock, patch

from kyb.cedarlocate import Discovery, Source, assess_workflow
from kyb.locate_public_evidence import decode_page, fetch_public_page


QUERY = {"legal_name": "Cairn Alder Books LLC", "country": "US", "registration_number": "RA-48316"}
MATCH = "12 West Maple Street, Salem, OR 97301"
OTHER = "25 East Grove Road, Salem, OR 97303"
REGISTRY = "https://registry.example.gov/entities/RA-48316"
OFFICIAL = "https://cairnalder.example/contact"


def page(url, text):
    return decode_page(url, "text/html", f"<main>{text}</main>".encode())


class PublicEvidenceTests(unittest.TestCase):
    def assess(self, fixtures, *sources, status="FOUND"):
        discovery = Discovery(merchant_name=QUERY["legal_name"], physical_address=MATCH if status == "FOUND" else None,
                              sources=list(sources), status=status, explanation="Offline test.")
        lookup = Mock(side_effect=fixtures.get)
        result = assess_workflow(discovery, QUERY, list(fixtures), {"rules": []}, fetch=lookup)
        return result, lookup

    def test_new_registry_record_and_official_company_page(self):
        filing = page(REGISTRY, f'{QUERY["legal_name"]} Registration No. RA-48316 '
                                'Registered office: 12 W. Maple St, Salem OR 97301. '
                                f'<a href="{OFFICIAL}">Official website</a>')
        website = page(OFFICIAL, f'{QUERY["legal_name"]} Headquarters is located at {MATCH}.')
        registry_claim = Source(url=REGISTRY + "?utm_campaign=lookup#record", address=MATCH,
                                evidence="Registered office at 12 West Maple Street, Salem, OR 97301")
        company_claim = Source(url=OFFICIAL + "/", address=MATCH, evidence=MATCH)
        (route, reviews, candidates), lookup = self.assess({REGISTRY: filing, OFFICIAL: website}, registry_claim, company_claim)
        self.assertEqual((route, candidates), ("match", [MATCH]))
        self.assertEqual([row["quality"] for row in reviews], ["HIGH_QUALITY", "HIGH_QUALITY"])
        self.assertEqual([row["support"] for row in reviews], ["supports", "supports"])
        self.assertTrue(all(row["verified_excerpt"] and row["content_sha256"] for row in reviews))
        self.assertEqual(lookup.call_count, 2)

    def test_credible_source_without_identity_and_matching_address_stays_in_review(self):
        claim = Source(url=REGISTRY, address=MATCH, evidence=MATCH)
        for body in (
            f'{QUERY["legal_name"]} Registration No. RA-99111 Registered Office: {MATCH}.',
            f'{QUERY["legal_name"]} Registration No. RA-48316 Registered Office: {OTHER}.',
            f'{QUERY["legal_name"]} Registration No. RA-48316 Former registered office: {MATCH}.',
            f'{QUERY["legal_name"]} Registration No. RA-48316 Headquarters: <script>{MATCH}</script>',
            f'{QUERY["legal_name"]} Registration No. RA-48316 Registered office: {MATCH} Suite 5',
            f'{QUERY["legal_name"]} Registration No. RA-48316<br> Other Co. Entity No. 233 Registered Office: {MATCH}.',
        ):
            with self.subTest(body=body):
                (action, rows, _), _ = self.assess({REGISTRY: page(REGISTRY, body)}, claim)
                self.assertEqual(action, "review")
                self.assertEqual((rows[0]["quality"], rows[0]["support"]), ("HIGH_QUALITY", "inconclusive"))

    def test_unknown_company_site_and_non_equivalent_queries_do_not_get_fetched(self):
        (action, _, _), fetch = self.assess(
            {OFFICIAL: page(OFFICIAL, f'{QUERY["legal_name"]} Headquarters: {MATCH}'),
             REGISTRY + "?record=another": None},
            Source(url=OFFICIAL, address=MATCH, evidence=MATCH),
            Source(url=REGISTRY + "?record=claimed", address=MATCH, evidence=MATCH))
        self.assertEqual(action, "review")
        fetch.assert_not_called()

    def test_registry_conflict_keeps_both_grounded_candidates(self):
        alternate = "https://filings.example.gov/entity/48316"
        fixtures = {
            REGISTRY: page(REGISTRY, f'{QUERY["legal_name"]} Company number: RA-48316 Registered office: {MATCH}.'),
            alternate: page(alternate, f'{QUERY["legal_name"]} Entity number: RA-48316 Headquarters: {OTHER}.'),
        }
        (action, _, candidates), _ = self.assess(fixtures,
                                                Source(url=REGISTRY, address=MATCH, evidence=MATCH),
                                                Source(url=alternate, address=OTHER, evidence=OTHER))
        self.assertEqual(action, "match")
        self.assertEqual(candidates, [MATCH, OTHER])

    def test_registry_form_can_label_the_value_below_its_address(self):
        from kyb.locate_public_evidence import PublicPage

        filing = PublicPage((f"RA-48316\nREGISTRY NUMBER\n01/02/2020\nREGISTRATION DATE\n"
                             f"BUSINESS NAME\n{QUERY['legal_name']}\n{MATCH}\nPRIMARY PLACE OF BUSINESS\n"
                             "OREGON\nJURISDICTION",))
        (action, rows, _), _ = self.assess({REGISTRY: filing}, Source(url=REGISTRY, address=MATCH, evidence=MATCH))
        self.assertEqual(action, "match")
        self.assertEqual(rows[0]["address_role"], "primary")

    def test_issuer_navigation_alias_needs_both_matching_accession_and_cover_evidence(self):
        path = "0000000001-26-000001/cairn-20251231.htm"
        original = f"https://cairnalder.example/sec-filings/all-sec-filings/content/{path}"
        alternate = f"https://cairnalder.example/sec-filings/annual-reports/content/{path}"
        registry = {"rules": [], "verified_locations": [{**QUERY, "url": original, "address": MATCH, "excerpt": MATCH}]}
        filing = page(alternate, f"<section>{QUERY['legal_name']}</section><section>Exact name of registrant</section>"
                                 f"<section>{MATCH}</section><section>Address of principal executive offices</section>")
        discovery = Discovery(merchant_name=QUERY["legal_name"], physical_address=MATCH, status="FOUND",
                              explanation="Filed address.", sources=[Source(url=alternate, address=MATCH, evidence=MATCH)])
        self.assertEqual(assess_workflow(discovery, QUERY, [alternate], registry, fetch=Mock(return_value=filing))[0], "match")
        other = alternate.replace("-000001/", "-000002/")
        discovery.sources[0].url = other
        fetch = Mock(return_value=filing)
        self.assertEqual(assess_workflow(discovery, QUERY, [other], registry, fetch=fetch)[0], "review")
        fetch.assert_not_called()

    @patch("kyb.locate_public_evidence.socket.create_connection")
    @patch("kyb.locate_public_evidence.socket.getaddrinfo")
    def test_nonpublic_addresses_are_never_contacted(self, resolve, connect):
        for ip in ("127.0.0.1", "169.254.169.254", "10.0.0.1", "::1", "ff02::1"):
            with self.subTest(ip=ip):
                resolve.return_value = [(None, None, None, None, (ip, 443))]
                self.assertIsNone(fetch_public_page(REGISTRY))
        connect.assert_not_called()
