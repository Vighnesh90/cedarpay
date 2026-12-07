# CedarPay submission readiness

Remediation starts at `85fe08e` on `codex/kyb-submission`. The submission entry point is `kyb/app.py`.

## Priorities

1. **P0 · Validate the integrated workflow.** Preserve the unsuccessful smoke run. Freeze a small, source-grounded panel and independent expected outcomes before inference. Verify route eligibility and policy fallbacks offline, then report measured outcomes separately from this preflight.
2. **P0 · Audit Evaluation Lab.** Reconcile the configuration counts, underlying evidence, ranks and selected routes. Separate model development, reserved holdout, historical workflows, fixture-backed tests and actual hosted tool execution.
3. **P0 · Make the demo repeatable.** Use the same application and document in both modes, follow the reviewer’s evidence, and label genuine replay receipts. Only supported verification can unlock the simulated payments dashboard.
4. **P1 · Prepare the holdouts.** Keep the six CedarMatch blockers visible and package CedarLocate’s reserved split for independent confirmation without changing its gold or tuning the model.

## P0 · Integrated validation

The archived smoke v1 ran 11 executions. All went to manual review. Its **eight scored cases** matched **4/8** expected dispositions, approved **0/3** eligible cases, and resolved **0/8** automatically. It recorded **0/5 false approvals** and **0/3 false rejections**. Sending an eligible merchant to review counts as a missed approval, with the review counted separately from outright rejection. Across all 11, P50/P90 were **9.770 / 11.327 seconds**. The 23 priced requests total **US$0.2439624** from saved usage, with zero recorded service failures or retries. CedarLens, CedarGuard, document eligibility and CedarResolve ran 11/11 times. CedarMatch ran locally 7/11 times and called its model once. CedarLocate and hosted search ran 0/11 times. [Scored panel](../data/evaluations/submission-smoke/scored.json) · [Hosted diagnostics](../data/evaluations/submission-smoke/hosted.json) · [Semantic diagnostic](../data/evaluations/submission-smoke/semantic.json)

| Scored case that missed | Expected → observed | Evidence from the archived run |
| --- | --- | --- |
| CP-K102 | Verify → review | CedarLens extracted the printed authority but had insufficient issuing-jurisdiction evidence. The reordered-address diagnostic triggered CedarMatch and returned a match. The final eligibility finding still held the account. |
| CP-K103 | Verify → review | CedarGuard reported HIGH on benign typography where the original Spanish block used mixed size and weight. The revised sample isolates Spanish parsing with consistent layout and explicitly named jurisdiction. |
| CP-K111 | Resubmit → review | The original source lacked sufficient jurisdiction evidence. Eligibility ran before the expired-document decision. |
| CP-K121 | Verify → review | CedarLens also could not corroborate the purpose of an address statement with no address. The two hosted diagnostic cases stopped before web search. |

### Frozen v2 panel

The seven PDFs are separately versioned, visually checked and locked by SHA-256. Each includes printed document purpose, issuer, issuing jurisdiction and applicable fields. The source manifest supplies model inputs and supporting evidence. The answer key records the expected conclusions from the fixture facts and, for the public case, independent public records. It was finalized before any candidate inference. No external reviewer has signed off on the synthetic panel. [Specimens and manifests](../data/evaluations/submission-validation-v2)

| Case | Required evidence or behavior | Predeclared disposition |
| --- | --- | --- |
| CP-V201 | Complete, matching US registration | Verified |
| CP-V202 | Spanish source preserved and its cited heading translated to English | Verified |
| CP-V203 | CedarMatch recovers the same address with reordered street name and number | Verified |
| CP-V204 | CedarLocate actually calls hosted search and returns independently corroborated same-entity address evidence | Verified |
| CP-V205 | CedarLocate searches for a fictional merchant with no independent address and abstains | More evidence |
| CP-V206 | Altered number and inconsistent glyphs trigger human review | Review |
| CP-V207 | Expired evidence reaches the expiry gate | Resubmit |

The Columbia case uses a clearly marked synthetic test specimen and genuine public reference data. Its evaluator policy recognizes one exact Oregon registry number. The production policy retains the fictional Cedar identifier rule. Both apply the same identity binding, retrieved-source, physical address, expiry and manual-review gates. The hosted control tests the integration and the prepared source registry, with limited performance implications outside this source. [Oregon registry filing](https://records.sos.state.or.us/ORSOSWebDrawer/Record/7808109/file/browserviewable?inline=true#page=1) · [Company headquarters](https://investor.columbia.com/company-information/faq)

The workflow grader reads the frozen semantic agreement independently of Python’s comparison. A correct semantic verdict also requires the exact observed and submitted strings. The v1 grader depended on Python comparator states. Its saved scores and original data remain in the archive. No production automation gates, model choices or inference prompts were loosened.

The offline regression used a mocked API transport and the actual application routes, policy, schemas, evidence registry and grader. It checked **7/7 exact dispositions**, **4/4 eligible approvals**, **5/7 terminal automated decisions**, **1/7 manual reviews**, **0/3 false approvals** and **0/4 false rejections**. It exercised both hosted request and tool receipt paths, one semantic request, six local reconciliation stages and seven local decisions. The mocked payloads check integration. Live measurements are reported separately below.

**Proposed live budget** · US$0.20–$0.40 expected and US$0.65 maximum in guarded request reservations. The seven cases require 14 visual requests, one expected semantic request, and two expected hosted-search requests before any retries. The estimate uses the original 23 priced workflow receipts and the published benchmark’s saved search usage. The runner tracks available usage and reserves against unpriced attempts. Model estimates can differ from invoiced charges.

With approval, run the seven cases once against the selected routes. Check graded predictions, independent evidence and actual tool receipts. Report exact outcomes, eligible approval, automation coverage, manual review, false approvals and rejections, per-route coverage, terminal latency percentiles, and recorded versus unpriced usage separately.

```sh
python -m kyb.submission_validation
# Paid command. Run only after approval of the seven cases.
python -m kyb.submission_validation --live --approved-limit-usd 0.65 --output-dir runs/kyb/validation-v2-final
```

The first command is offline and verifies the manifest and hashes. A paid run writes incremental receipts and a final JSON report. Evaluation Lab distinguishes current and earlier workflow fingerprints.

### Approved live run

The 7 December live panel matched **6/7 dispositions (85.7%)**. It approved **3/4 eligible cases (75%)**, resolved **4/7 automatically (57.1%)**, and sent **2/7 to manual review (28.6%)**. It recorded **0/3 false approvals** and **0/4 false rejections**. P50/P90 were **9.348 / 12.785 seconds**. Recorded usage was **US$0.18594076**, covering all **17 exchanges**, with zero unpriced requests, retries, service failures or refusals. The receipts confirm the four configured model and reasoning routes. [Full live receipts](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json)

| Case | Observed disposition | Time | Estimated US$ |
| --- | --- | ---: | ---: |
| CP-V201 | Verified | 11.250 s | 0.02320 |
| CP-V202 | Verified. The cited heading translated to “Proof of Business Address.” | 8.977 s | 0.02376 |
| CP-V203 | Verified after the Luna Medium semantic call matched the reordered address | 9.348 s | 0.02329 |
| CP-V204 | Review. Hosted search found the correct address, but the returned evidence did not satisfy the verbatim source gate. | 12.864 s | 0.03430 |
| CP-V205 | More evidence. Hosted search returned no reliably supported address. | 12.732 s | 0.03425 |
| CP-V206 | Review after CedarGuard flagged the altered identifier | 8.610 s | 0.02392 |
| CP-V207 | Resubmit because the source expiry date passed | 8.788 s | 0.02323 |

CedarLens, CedarGuard, eligibility and CedarResolve ran on **7/7** cases. **2/2** intended hosted searches produced tool receipts. CedarMatch ran locally on **6/7** cases and used one model request on the single planned ambiguous case. The CP-V204 source miss is a grounding failure, with a working tool call and correct address discovery.

The final integrated lookup explicitly requests a short, verbatim address quote and gives summaries their separate field. It recognizes one exact public Oregon filing as a vetted source for its named merchant and registry number. After acceptance, an explicit US suffix following a ZIP code is removed before local address reconciliation. URL retrieval, exact source support, identity binding, and escalation on uncertainty still apply. The original paraphrases still fail offline under the updated registry. The fixture transport passes when a real quoted address is supplied. The standalone development and reserved holdout keep their frozen prompt. [Oregon source actually cited in the live receipt](https://records.sos.state.or.us/ORSOSWebDrawer/Record/5018952/File/document#page=1)

The approved CP-V204 follow-up in the final integrated build took **17.767 seconds** and cost **US$0.0351001** across three priced requests. Hosted search returned the correct address and verbatim quotes. The Oregon filing URL differed from the registered filing URL, and the company FAQ quote included surrounding words outside the registered address excerpt. Both citations remained inconclusive under the current matcher, so CedarResolve sent the case to manual review. The successful hosted approval check remains open. The original seven-case result remains **6/7**, with total recorded spend of **US$0.22104086** across both runs. [Hosted follow-up receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-hosted-followup.json)

## P0 · Evaluation Lab and demo

| Agent | Configurations | Selected route | Material limitation |
| --- | ---: | --- | --- |
| CedarLens | 16 | Sol Medium, 85.56 weighted score and 84.99% development accuracy | Three-document holdout. Only 1 of 2 translation checks passed. Existing Spanish legal equivalents need independent bilingual confirmation. |
| CedarGuard | 16 | Sol Medium, 73.23 weighted score | Terra None leads the broad benchmark at 73.25. Retrospective text-removal results stay separate from broad detection. The selected route detected 8 of 10 manipulated holdout receipts and cleared 6 of 10 clean ones. Visual findings may trigger review. |
| CedarMatch | 11 | Luna Medium, 97.22 weighted score | Development accuracy rose from 11/18 to 18/18, with 7 recovered matches and zero observed false accepts. All six reserved cases remain blocked by evidence. |
| CedarLocate | 16 | Luna Low, 78.00 weighted score | Confirmed development leader after evidence review. Unknown, conflicting and unsupported findings fail closed. Independent holdout confirmation remains pending. |

Evaluation Lab uses the pinned reconciled reports, preserves measured failures and retries, and exposes each model’s cases and receipts. The four rankings use 80% accuracy, 10% latency and 10% cost. CedarResolve is shown separately as a deterministic policy decision. End-to-end historical smoke, isolated hosted-search development and the revised live workflow have separate provenance.

The same application values and document bytes can be used in both modes. The reviewer records original fields, classification, translations when applicable, visual evidence and discrepancies. A clearly labelled demo registry supports offline external research. After AI streams actual stage findings and exposes the final policy rationale. Replay uses genuine v1 and v2 receipts for the exact same application and document. The replay leaves payments disabled. Successful manual verification of the complete fictional specimen enables simulated payments. [Recording plan](DEMO.md)

## P1 · Independent confirmation

**CedarMatch.** Five fictional holdout cases lack original source PDFs or page-bound CedarLens citations. The pinned TEKenable page shows the full name and company number visually, but has no extractable text. Fresh checkouts can audit the six evidence gaps without the publisher images. An optional snapshot directory reproduces the stricter page check with the original digest. The labels and prompt are frozen. [Evidence review and remediation options](CEDARMATCH_V04_HOLDOUT.md)

**CedarLocate.** The reserved split has four positive public locations, one branch-ambiguity case and one fictional negative. The five cited public sources were checked, the offline plan verified the frozen hashes and the saved Luna Low capability receipt, and the runtime registry contains no scoped verified-location bindings for these reserved merchants. Independent source sign-off and hosted confirmation remain pending. [Holdout procedure](CEDARLOCATE.md#reserved-holdout-confirmation)

## Regression and browser evidence

From a clean checkout, use the pinned `kyb/requirements.txt` dependencies with Python 3.11.

```sh
python -m unittest discover -s kyb/tests -q
python -m unittest discover -s tests -q
python -m kyb.submission_validation
python -m kyb.cedarmatch_audit --holdout
python -m kyb.cedarlocate_eval prepare-holdout
python -m streamlit run kyb/app.py
```

The clean export launched without an API key. It passed 116 KYB tests and 16 repository regression tests. The one historical benchmark test skipped by the clean export also passed separately with the original publisher snapshots. Those snapshots are outside the submission archive. The runtime and packaged checks need no worktree-specific data.

Chrome screenshots of the actual Streamlit app are included. [Evaluation Lab](screenshots/evaluation-lab.jpg) · [CedarLens, 16](screenshots/cedarlens.jpg) · [CedarGuard, 16](screenshots/cedarguard.jpg) · [CedarMatch, 11](screenshots/cedarmatch.jpg) · [CedarLocate, 16](screenshots/cedarlocate.jpg) · [CedarResolve](screenshots/cedarresolve.jpg) · [Historical workflow](screenshots/workflow.jpg) · [Live seven-case panel](screenshots/validation-v2.jpg)

[Manual evidence review](screenshots/manual-review.jpg) · [Same application and document](screenshots/same-submission.jpg) · [Recorded review](screenshots/recorded-replay.jpg) · [Recorded AI approval](screenshots/recorded-approval.jpg) · [Replay leaves payments disabled](screenshots/replay-payments-disabled.jpg) · [Simulated payments enabled after manual verification](screenshots/payments-enabled.jpg)


## Current CedarLocate verification and holdout preparation

The hosted response supplies candidate addresses, source types and consulted URLs. Python classifies each cited URL from the source-quality rules and CedarMatch compares eligible addresses. The current approval rule does not require a separate page download. The saved CP-V204 discovery passes this routing policy in offline replay. Its original live disposition remains manual review. The current schema and routing have no new live result. [Runtime decision matrix](CEDARLOCATE.md#integrated-missing-address-decision-matrix)

The CedarLocate standalone holdout now has a blinded reference-review packet and an offline verifier. The six frozen queries omit registration numbers, so the holdout measures address discovery. It does not measure the application's new legal-entity evidence check. Reviewer sign-off and paid inference remain pending. [Independent holdout procedure](CEDARLOCATE_HOLDOUT.md)
