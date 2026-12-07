# Independent holdout readiness

The review packets are drafts. No new model requests were sent and no case has a new independent sign-off. Freeze the prompts, routes, policy, source files, labels and analysis plan before approving any live run. Keep the test documents and evaluation outputs out of prompt development. A case reviewed to fix an agent or choose a model belongs to development for the revised system.

| Suite | Total cases in packet | Independently validated | Ready to run | Blocked or excluded | Estimated cost after approval |
| --- | ---: | ---: | ---: | ---: | --- |
| CedarLens | 3 historical and 2 new drafts | 0 fresh | 0 | 3 previously exposed, 2 awaiting annotation | About $0.08 for 5 fresh documents, before translation judging |
| CedarGuard | 13 drafts, including 6 pairs and 1 public control | 0 | 0 | 13 pending independent review | About $0.18 for 26 initial requests. The prepared retry reservation is $5.72. |
| CedarLocate | 6 frozen | 0 signed off | 0 | 6 | About $0.08 using archived usage. Plan for up to 12 attempts and 60 search calls, which alone can cost about $0.60. |
| CedarMatch | 6 frozen | 0 | 0 | 6 | About $0.001 for 6 eligible comparisons at archived usage |
| End-to-end | 5 draft cases, 3 specimens prepared | 0 | 0 | 5 | About $0.12–$0.18 for 5 cases, extrapolated from the integrated panel |

The costs are estimates from saved usage, excluding any separately approved expansion. A missing grade, model error or absence of an approved source is not evidence of model performance.

## Case-level review

**CedarLens.** The three reserved documents were already evaluated. None are fresh independent evidence for a revised system. The listed files are in the publisher-snapshot collection, and the frozen manifest records every scored field, document category, original text, translation references, source revisions and digests. A second annotator still needs to review the source-side labels. Use those cases for regression. The new packet stages two hash-verified publisher pages for source-side annotation. One is the Companies House incorporation certificate for Renovate Community Repair C.I.C. The other is a dense Spanish register page with multiple entities, proposed for ambiguity and translation review. Complete the five-case minimum with a distinct non-English layout, a difficult scan and an ineligible submission. Check each field for present, absent, unreadable or ambiguous before grading extracted text. Score translation separately and retain source-language text. Keep the approved extraction, classification and translation rubric. [Frozen manifest](../data/phase1/manifest.json) · [UK certificate](https://find-and-update.company-information.service.gov.uk/company/15729236/filing-history/MzQyMTgzOTIxMmFkaXF6a2N4/document) · [Madrid register original](https://www.boe.es/borme/dias/2026/09/30/pdfs/BORME-A-2026-189-28.pdf)

| Historical case | Evidence gap for new independent validation |
| --- | --- |
| ch-please-recycle-inc | The UK filing was already tested. Use the original to check regression and reserve a distinct new entity for confirmation. |
| es-merger-3764 | The Spanish gazette was already tested. A bilingual reviewer must sign off new original-language and translated fields. |
| ca-firstcan | The Canadian gazette was already tested. Use a distinct French-language filing and keep any official parallel-text translation with the reviewer key. |

**CedarGuard.** The historical 20-receipt panel was run in prior sweeps and discussed for model selection. It cannot settle the current High versus Medium decision. The new packet generates six distinct original synthetic registration specimens and six linked edits. The reviewer key records name, registration, address, date, removal and overlay changes. Layouts cover English, Spanish and French with scan and compression variation applied to both members of each affected pair. Inspect all pairs independently and approve the key before release. The packet also stages the complete, unchanged one-page Segovia commercial register issue as a genuine clean control. It contains a registered incorporation entry and retains the publisher's visible provenance. Confirm the clean label independently. Add a genuine control from another registry if the review calls for a stronger estimate of false alarms on business filings. [Segovia register original](https://www.boe.es/borme/dias/2026/09/30/pdfs/BORME-A-2026-189-40.pdf)

**CedarLocate.** The six reserved cases passed the offline manifest and tool-compatibility preflight. Location corroboration below is an independent public-source check from this preparation, ahead of any holdout model outputs. It establishes candidate storefronts and branch ambiguity. It does not establish the registration-and-document binding required for integrated onboarding approval.

| Case | Evidence and remaining work | Expected handling after discovery |
| --- | --- | --- |
| holdout-elliott | Visitor authority places the storefront at 1521 10th Avenue. Confirm the registered entity and get a scoped second source. [Visitor authority](https://visitseattle.org/things-to-do/arts-culture/literary-lectures/book-smart/) | Continue if credible evidence binds an acceptable match. |
| holdout-changing | Merchant and shopping-centre pages agree on the Phoenix address, 300 W Camelback Road. The Tempe branch is separate. Confirm legal identity and approve the Phoenix scope. [Merchant](https://changinghands.com/about-changing-hands) · [Location owner](https://www.thenewtonphx.com/contact) | Continue for an acceptable Phoenix match. An unresolved branch conflict goes to review. |
| holdout-books-magic | Independent literary directory distinguishes the 122 Montague Street branch from the flagship. Confirm entity and scope before sign-off. [Literary directory](https://www.pw.org/literary_places/books_are_magic_montague_street) | Continue with credible evidence for the intended branch. |
| holdout-flyleaf | The store lists 752 Martin Luther King Jr. Boulevard. Confirm registry identity and a second credible location source. [Store location](https://flyleafbooks.com/hours) | Continue for a credible, corroborated matching location. |
| holdout-barnes | The official store finder lists multiple locations. The query identifies no intended branch or headquarters. [Store finder](https://stores.barnesandnoble.com/) | Refer genuinely ambiguous address scope to a specialist. |
| holdout-fictional | Authored negative case. An exact-name public query surfaced registry search pages and no matching business in the checked results. A reviewer must record jurisdiction, registry searches and search scope. [Registry search](https://sos.oregon.gov/business/public-information-data/pages/active-business-registration-search.aspx) | Request supporting evidence when no reliable result is established within the reviewed scope. |

The live standalone packet exercises discovery and evidence support. The caller-free policy scenarios also exercise a credible mismatch, poor sources, conflicting credible claims with a match, and uncertain credibility. Add those independently reviewed evidence variants to the policy tier using frozen citations and distinct submitted values. The submitted address belongs to CedarMatch and the Verification Decision Engine only. Never add it to the search query. Compare discovery, claim support, match result and final disposition separately.

**CedarMatch.** Re-running the offline audit against the local snapshots returned 0/6 grounded cases and a 3/6 Python baseline. The exact six reserved IDs are unchanged. CM3-N03, CM3-N10, CM3-A09, CM3-A10 and CM3-A12 lack original source artifacts with page-bound citations. Each needs the original or a separately versioned, independently approved replacement. For CM3-N11, the original TEKenable page is present but has an empty text layer. The reviewer packet includes a proposed page-bound transcription for human review. It does not replace the upload or pass the grounding gate. After resolving evidence, evaluate identical cases using the deterministic matcher and the same AI-assisted matcher, with grounded ambiguous fields as the only AI inputs. Include exact matches, semantic name/address changes, formatting, minor spelling, bilingual or transliterated text, material differences, and incomplete evidence. The small reserved set cannot establish performance for all these slices. [Existing evidence audit](CEDARMATCH_V04_HOLDOUT.md)

**End-to-end.** E2E-H01 is a new synthetic Spanish submission. Review the translation and all source fields before freezing its approval expectation. E2E-H02 is a new altered registration specimen. Review the annotated change and its HIGH-risk replacement expectation. E2E-H03 omits the street address. Document the registry and independent public-search scope before approving its evidence-request outcome. E2E-H04 needs an eligible genuine public identity, supporting document and accepted credible matching address. E2E-H05 needs an eligible identity and independently verified address-type ambiguity. Both are blocked with no fabricated documents. Use identical application values and document digests for the Before and After workflows. Freeze reviewer criteria and timing before comparison. Measure exact decisions, mistaken approvals and failures, justified and unnecessary referrals, automation, elapsed time and actual priced usage. Keep this panel separate from the demo branch scenarios.

## Reproducibility and execution

Generate the packet and run the offline checks before signing off:

```sh
python -m kyb.holdout_readiness --out /tmp/cedarpay-holdout-review \
  --phase1-snapshots path/to/original-phase1-snapshots \
  --public-sources path/to/pinned-originals
python -m kyb.holdout_guard dry-run /tmp/cedarpay-holdout-review/cedarguard --output /tmp/guard-mock-results.json
python -m kyb.cedarlocate_eval prepare-holdout
python -m kyb.cedarmatch_audit --holdout --snapshot-dir path/to/original-phase1-snapshots
python -m unittest kyb.tests.test_lab_final kyb.tests.test_kyb.GateTests kyb.tests.test_address_policy
```

The public-sources directory contains the exact three PDFs named in the preparer. Download the linked publisher originals as `cedar-boe-2026-189-40.pdf`, `cedar-ch-15729236-incorporation.pdf` and `cedar-boe-2026-189-28.pdf`. The preparer verifies the exact SHA-256 of each file. Keep source snapshots in the review packet or approved storage.

The packet pins case bytes, provenance, the source references, current routes, contract hashes, scoring code and workflow fingerprint. Freeze a new copy from the reviewed Git revision. Verify dataset and policy hashes before dispatch and store signer, timestamp, config, approved cost and the paid run command with the manifest. The mock report exercises the harness with synthetic receipts. It is not an evaluation result.

After separate authorization, the smallest meaningful paid sequence is the paired CedarGuard comparison and the six CedarLocate discovery cases, after their independent reviews. The two suites total about $0.26 using archived usage. Guard uses identical candidate inputs, one request in flight, alternating first model and the same retry rules. The independent review JSON must contain the reviewer identifier, SHA-256 digests of `blind-manifest.json` and `reviewer-key.json` in that order, and all approved case IDs.

```sh
python -m kyb.holdout_guard live /tmp/cedarpay-holdout-review/cedarguard \
  --independent-review reviewed.json --approved-budget-usd APPROVED_AMOUNT \
  --output runs/guard-independent.json

python -m kyb.cedarlocate_eval run --split holdout \
  --approved-manifest-sha256 APPROVED_DATASET_DIGEST \
  --approved-registry-sha256 APPROVED_REGISTRY_DIGEST \
  --out runs/locate-independent.json
```

For CedarLens, CedarMatch and end-to-end, finish source and label review before selecting or enabling a paid runner. The existing CedarLens runner's historical sweep, CedarMatch development runner and seven-case live validation command would repeat exposed evaluations. Keep them out of the independent plan. A later release should expose a selected-route runner for approved fresh cases in each suite. Compare failed and inconclusive outputs against the original denominator. In CedarGuard a LOW on an altered document is a false negative and a HIGH on an original is a false positive. Inconclusive or unavailable results remain incorrect for the class accuracy and are also reported separately. Compute the paired difference by original-document group. Report disagreement counts and uncertainty before inferring an advantage.
