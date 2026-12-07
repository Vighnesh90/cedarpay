# CedarPay verification demo

Faster verification for legitimate merchants. More focused investigations for risk reviewers.

The scope is fictional US business-document verification under `US-KYB-2.3`. The policy covers business registration and business address evidence. Each case compares legal business name, registration number, business address and labeled document expiry. CedarPay is a fictional prototype. Payments are simulated. The **24–48 hour manual queue**, **one-minute target** and **few minutes** in the live merchant message are illustrative assumptions. The original illustrative 24-hour baseline is now shown as a 24–48-hour range.

## Start the demo

From the repository root on the demo branch, use Python 3.11 or later.

```sh
python -m pip install -r kyb/requirements.txt
PYTHONPATH=. python -m streamlit run kyb/demo_app.py --server.address 127.0.0.1 --server.port 8512
```

Open [the demo](http://127.0.0.1:8512) at desktop width. **Perspective**, **Workflow**, and **Scenario** stay visible when you switch between Merchant and Risk Operations. The business-details draft is shared across workflows. The selected document is scoped to the scenario and workflow. Submitted cases preserve the exact details and file bytes used for their decisions. Replacing evidence creates a new case revision and retains its predecessor's history in the session. **Reset demo** clears the current session once all jobs finish. Cases and live traces are session-local.

### Recorded execution

For the after workflow, choose **Demo Settings → Execution mode → Recorded Execution**. When the profile and document digest match, the after-workflow reads the preserved live receipt for that exact submission. The original findings and timing appear immediately. **Execution trace** shows the archive ID, report timestamp, workflow hash, observed stage durations, the parallel vision interval and request usage. Archive IDs derive from the panel, case ID and report digest.

A recorded approval can enable **simulated payments** only after the Verification Decision Engine rechecks the bound document and findings under current policy. The original decision, the recorded workflow revision and the current policy recheck appear separately. Updated details or replacement files without a matching receipt go to a reviewer. **Hosted search** contains recorded development evidence. Both Columbia Sportswear receipts are available under **Evaluation Lab → CedarLocate → Agent Details → Historical integrated benchmark**. Resetting, navigating, changing scenarios or inspecting evidence has no inference cost.

### Live execution

Configure `OPENAI_API_KEY` with access to the configured model routes in `kyb/.env`, the repository `.env` or the server environment. Keep the key out of source control. New live CedarGuard requests use GPT-6.2 Sol High; CedarLens remains Sol Medium, CedarLocate Luna Low and CedarMatch Luna Medium. Existing model/reasoning environment overrides still take precedence; remove stale CedarGuard overrides to use the configured selection. Recorded executions retain their original settings, timings and costs, including Sol Medium. No fresh recording is needed to replay those historical executions. Start the demo from the repository root.

```sh
CEDARPAY_DEMO_LIVE=1 PYTHONPATH=. python -m streamlit run kyb/demo_app.py --server.address 127.0.0.1 --server.port 8512
```

1. Open Merchant, select **After agent implementation**, then choose **Demo Settings → Execution mode → Live Execution**. Use the **Complete submission** sample or disclosure-safe evidence.
2. Click **Verify business → Continue to document → Add sample document**. Inspect the preview and click **Submit for verification**. The submission starts the paid request immediately. The existing internal US$0.65 reservation limit and configuration checks apply.
3. The merchant returns to **Home** after submitting. Confirm that **Business verification in progress** appears while the case is pending. Payments stay disabled until the decision permits them.
4. To present progress, enable **Show Demo Execution Monitor** under **Demo Settings** while **Live Execution** is selected. The checkbox starts unchecked. With it enabled, the panel opens to the right after submission and continues showing that case as you navigate. **Collapse monitor** reduces it to the **Execution monitor** button at the bottom right. Reopen it to see the same stage data, including the final decision if the run has already finished. The monitor can also be enabled and opened after submission.
5. On completion, inspect the merchant outcome, activity and payment status. Switch **Perspective** to **Risk Operations** and open **Case workbench** for the stage summary and supporting evidence. Open **Execution trace** and check **Live execution** provenance, response IDs and observed timings, API attempt count and usage, including any withheld requests. Configuration or API errors lead to an explicit unavailable or review outcome.

The server starts one background worker per explicit live submission and puts progress and results on that case’s queue. A single timed Streamlit fragment polls active queues and updates the monitor’s clock and timeline. The fragment uses the same layout slot when the monitor is open, collapsed or disabled. Stage updates leave the merchant page in place, and the final decision updates the merchant banner. The session owns state and the worker is server-local. Reset is disabled while any worker is active. Demo runs do not update evaluation records. The integrated validation recorded estimated charges of **US$0.023–0.035 per case**. Actual charges depend on usage.

During the investigation of a blank page in the missing-address flow, a browser trace of the earlier UI showed CedarLocate stage updates marking the merchant dashboard stale and forcing full reruns. Streamlit also logged a request for a fragment that a full rerun had already removed. The previous UI used separate timers for queue polling and the monitor clock. The original presenter’s browser trace was unavailable, and the mocked replay did not show a sustained blank screen. The demo now refreshes progress inside the monitor fragment and uses a full merchant refresh for the result. An SDK timeout can route the case to a specialist under the existing policy. An unexpected worker failure appears as verification unavailable.

## Recording walkthrough

1. Start with **Complete submission → Merchant → Before agent implementation**. Show zero Gross Payment Volume, select **Verify business**, review the details and add the sample. Show the Spanish document and submit it.
2. On **Home**, show the **Business verification in progress** banner and Account Activity. Under **Demo navigation** below the chart, click **Open in Risk Operations** and assign the case. Compare the three business fields and expiry with the source. Open **Document → Manual translation example** to compare the Spanish heading with its English reading. Save the comparisons and any document checks you want to demonstrate.
3. In **Decision**, select **Verified** and record it. Show the updated case history, then return to Merchant and show the verified banner, Account Activity and enabled payments. The fictional manual demonstration allows reviewer discretion with incomplete checks. After-workflow human review still requires the existing policy checks.
4. Switch to **After agent implementation**, choose Recorded execution for a repeatable version or follow the live smoke test above. Add and submit the same sample. In Risk Operations, show the stage summary first, CedarLens’s Spanish heading and translation row, CedarMatch’s methods and CedarLocate’s skipped stage.
5. Use **Missing street address**, **Reordered street address**, and **Altered Document** to show evidence requests, semantic matching and escalation through their recorded results. The altered-document replay shows the historical manual review and the current request for replacement evidence. [Altered document investigation](ALTERED_DOCUMENT_INVESTIGATION.md)

For **Missing street address** in the manual workflow, mark the address as missing on the document, search public sources in a separate browser, and record what you found in **Reviewer rationale**. If you cannot establish the address, choose **Request replacement evidence** and set **Reason for replacement** to **Business address could not be established**. If you find sufficient evidence, you can still choose **Verified**. The reason is saved with the reviewer decision and determines the description shown in the merchant's **Additional verification required** banner. The **Verify business** button reopens the verification form with the submitted details.

### Before recording

- Confirm the execution mode in Demo Settings and reset when no run is active.
- Confirm the demo window size, sample preview and conditional Research tab.
- Walk through the manual decision once and check the merchant’s green banner.
- Check recorded provenance, CedarLens citations and the separate monitor toggle. For the live version, complete the smoke test above and inspect the actual receipts.


## Design and architecture

- The merchant dashboard puts account readiness above zero-state payment data. The form puts business details first and combines preview and submission on the supporting document page. Persistent navigation and an explicit capability status reflect public payments-dashboard patterns. [Stripe Dashboard](https://support.stripe.com/topics/dashboard) · [Account setup](https://docs.stripe.com/get-started/account/set-up) · [Hosted onboarding](https://docs.stripe.com/connect/hosted-onboarding) · [Verification requirements](https://docs.stripe.com/connect/handling-api-verification)
- Risk Operations uses a sortable queue, the same submitted case and an original-document pane alongside the checklist. Desktop reviewers can keep the source in view and jump to cited pages. The named internal reviewer screenshot was unavailable. The split-pane layout follows the brief's description. CedarPay uses forest green, neutral surfaces and muted status colors with its own wordmark and training specimens. [Dashboard search](https://docs.stripe.com/dashboard/search) · [Radar reviews](https://docs.stripe.com/radar/transaction-reviews)
- The demo runs in Streamlit. `kyb/demo/state.py` keeps profile and document revisions. `execution.py` observes the existing stage runner and reads immutable smoke and benchmark receipts. `review.py` records reviewer evidence and preserves the stricter policy checks for after-workflow human verification. `merchant.py`, `workbench.py` and `evidence.py` render the shared case for the two audiences. Evaluation Lab uses its original readers with the paid tester excluded from the demo entry point.
- CedarLens and CedarGuard use rendered pages and schema-constrained Responses API outputs in parallel. Eligibility corroborates the original document locally. CedarLocate runs only on eligible missing-address cases, and returns sources for independent assessment. CedarMatch uses Python for exact or normalized matches and reserves inference for grounded ambiguity that cleared the remaining local checks. The Verification Decision Engine applies policy in Python. [Responses API](https://developers.openai.com/api/reference/responses/overview) · [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) · [Hosted web search](https://developers.openai.com/api/docs/guides/tools-web-search)

## Evidence and integration

The demo was rebased onto `ba7f79b29ddeec456da4230529c1d16b4e326fab`, the verified `codex/kyb-submission` head containing validation v2 and the hosted follow-up. Its seven-case live panel matched **6/7** expected dispositions and verified **3/4** eligible cases. It captured both planned hosted executions. The earlier smoke routed **11/11** to review and matched **4/8** scored dispositions. Both cohorts remain in Evaluation Lab. [Validation methodology and outcomes](READINESS.md) · [Evaluation Lab results](EVALUATION_RESULTS.md)

The merchant selector offers four scenarios in both Recorded Execution and Live Execution. **Complete submission** (CP-V202), **Reordered street address** (CP-V203), **Missing street address** (CP-V205), and **Altered document** (CP-V206) all use their frozen specimen bytes. The additional public-reference and expiry cases remain in the evaluation evidence. [Frozen validation receipts](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json)

Review this dedicated branch as a pull request against the submission branch. Keep the original evaluation artifacts and compare workflow fingerprints when sequencing further integration changes. For a new replay scenario, archive the validated case profile, document digest, workflow hash, timings and model and tool receipts. Recheck the recorded corpus binding when policy, profiles or fixture sources change.

### Missing street address walkthrough

**Porter Square Books, Inc.** is listed under its legal name in Somerville's vendor payments and as a Massachusetts corporation in a public court filing. The merchant's Cambridge contact page and the City of Cambridge licensing agenda confirm the current storefront at 1815 Massachusetts Avenue, Cambridge, MA 02140. The company also has a Boston storefront, and older records list the former Cambridge location. The Massachusetts corporate search endpoint returned HTTP 403 to the direct lookup, and indexed public records did not substantiate a state registration number. [Vendor payments](https://s3.amazonaws.com/somervillema-live/s3fs-public/open-checkbook-fy27_1.pdf#page=62) · [Public court filing](https://www.mediacoalition.org/mediaimages/Massachusetts%20HTM_Complaint%20for%20Declaratory%20and%20Injunctive%20Relief_07.12.10.pdf#page=11) · [Merchant address](https://portersquarebooks.com/contact-us) · [Cambridge licensing agenda](https://www.cambridgema.gov/-/media/files/licensecommission/agendas/2026/71426boardoflicensecommissionersagenda.pdf#page=4) · [State registry search](https://corp.sec.state.ma.us/corpweb/CorpSearch/CorpSearch.aspx)

The [Porter demo specimen](../data/demo-specimens/porter-square-books-missing-address.pdf) stays labeled as synthetic with no legal validity. It omits the street address and uses a fictional issuer, specimen-only registration number `CS-75901`, and example expiry. The existing approved address references do not bind that demo identifier to the public business. A genuine Massachusetts identifier would still need to satisfy the standard `CS-#####` demo format before CedarLocate can run. The preflight stopped there, without a paid attempt or a new Recorded Execution receipt.

**Juniper Tide Parcelworks LLC (CP-V205)** remains the **Missing street address** scenario. The actual CedarLens output marks the address missing. The recorded request sent the extracted company name and registration number, country, locality and region. The submitted street address was excluded. The receipt contains one completed hosted web-search call. CedarLocate returned `NOT_FOUND` and no trusted address. CedarMatch had no address value to compare, and the engine requested additional documentation. Recorded Execution reaches the same address-specific merchant banner under current policy. [Integrated live receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json) · [Historical deterministic replays](../data/evaluations/policy-v2-2/deterministic-replay.json)

### Columbia Sportswear historical benchmark

The two saved paid executions ran under the evaluation-only policy introduced to test hosted lookup with a genuine Oregon identifier. It accepts `6599310` in the synthetic registration fixture. The normal merchant rules require the demo identifier format and an eligible demo issuer. The benchmark rule made the specimen eligible for lookup. Both runs got past eligibility with LOW visual risk. The identifier exception did not classify any source or waive the citation checks.

| Source | What the archive and public page show | Evidence assessment |
| --- | --- | --- |
| Oregon Secretary of State | Both cited filing URLs were in their respective search receipts. The later filing, record `7808109`, names Columbia Sportswear Company, registry number `6599310` and the same primary business address. The earlier `5018952` citation is preserved in the original receipt, but its public endpoint was unavailable during this check. | The old quality rule covered a specific document path for `5018952`. It did not cover the `7808109` viewer URL. The current verifier recognizes the official archive endpoint and normalizes viewer and download URLs for the same filing number. A different filing still needs its own reviewed identity and address binding. |
| Columbia investor FAQ | Both receipts list the FAQ as consulted. The page identifies 14375 NW Science Park Drive, Portland, OR 97229 as headquarters. | The first run supplied a paraphrase. The follow-up returned the actual sentence, whose neutral introductory wording exceeded the short reviewed address span. The current verifier accepts that neutral label around the exact, complete reviewed address on the same vetted page. Negation, additional claims and changes to the address still fail the excerpt check. |

Both archived CedarLocate outputs used `routing=review` and passed no accepted address to CedarMatch. CedarMatch **ran locally**, matching the other fields and returning a missing address comparison. The original policy routed the case to specialist review because the lookup receipt's routing was `review`. An offline recheck of the follow-up using the preserved archive also sees one unrelated URL redacted in the stage copy but present in the top-level copy. The receipt-equality check can therefore fire first when replaying that archive. Both checks keep the archived decision in specialist review.

The revised source check accepts the follow-up's FAQ evidence offline. It leaves both original paraphrases inconclusive. This is a source-only comparison over saved outputs. Columbia's standard merchant eligibility still fails at the registry identifier, so the demo offers no Columbia submission. Both genuine historic runs and the current source comparison are available in **Evaluation Lab → CedarLocate → Agent Details → Historical integrated benchmark**. [Initial live receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json) · [Hosted follow-up](../data/evaluations/submission-validation-v2/live-2026-12-07-hosted-followup.json) · [Oregon filing](https://records.sos.state.or.us/ORSOSWebDrawer/Record/7808109/file/browserviewable?inline=true#page=1) · [Investor FAQ](https://investor.columbia.com/company-information/faq)

### Address verification decision matrix

| Finding | Verification outcome |
| --- | --- |
| Exact or semantically equivalent address match | Continue verification |
| Multiple credible sources with an acceptable matching address | Continue verification |
| Credible evidence confirms a different address and supplies no acceptable match | Request additional documentation |
| No address found | Request additional documentation |
| Only poor-quality evidence found | Request additional documentation |
| Source credibility is unclear | Human review |
| Address type or equivalence remains ambiguous | Human review |

The decision engine checks the submitted address only after discovery. CedarLocate still searches using the document identity. Candidate addresses must clear the existing retrieved-source, same-entity and citation checks. A pending specialist review remains available for source ambiguity, conflicting branch and headquarters evidence, and comparisons without a conclusive result. An acceptable match still has to clear CedarGuard, document eligibility, registration and expiry checks.

Manual reviewers select the address-related reason when requesting another document. The automated policy supplies the equivalent reason after a confirmed discrepancy or unsuccessful lookup. Either workflow displays **Additional verification required** and asks the merchant to submit a current document showing a business address that matches the address they provided. **Verify business** reopens the existing intake with their submitted details.

The [v2.3 expectation overlay](../data/golden_policy_v2_3.json) records the policy change for CP-K115, the material street-number mismatch fixture. Existing evaluation scoring, frozen answer keys and receipts remain the basis for historical results.

## Verification

```sh
PYTHONPATH=. python -m unittest discover -s kyb/tests -v
PYTHONPATH=. python -m unittest discover -s tests -v
```

The regression suite covers bound recorded results, manual approvals with incomplete checks, registry evidence, replacement revisions and mocked background execution. Use the live smoke test above for actual provider execution.

The final refinement passed **137 KYB tests** with the public-source snapshots available and **16 refund regression tests**. Chrome QA covered 1440 × 900 and 1920 × 1080, including document replacement, incomplete-check manual approval, recorded approval, the stage summary and a separate browser run with mocked background execution. No billable API calls were made during implementation or testing.

### Refinement scope

| Area | Implementation |
| --- | --- |
| Merchant | Shared Home and Payments layouts, four readiness items, explicit attachment and optional replacement, two-step flow, simple pending and approved views with activity and volume. |
| Manual review | Declared values and original document together, four match checks, persistent save states, policy inspection, conditional registry research and discretionary demo decisions. Both review workflows share Match checks, Document and Decision. Independent source transcription and translation for strict approval are available within Document. |
| Agent review | Stages shown above individual findings, heading and translation in the extracted fields table, narrower focus for approved cases, exception and audit review retained. |
| Presenter | Sidebar execution controls, optional in-page execution monitor, live jobs associated with individual submissions and reset deferred while work is in progress. |
| Integration | The demo presentation, session adapter and manual-demo UI changed. Agent prompts, model routes, automated policy, evaluation inputs and outputs, stored receipts and document bytes remain at the baseline. |

The presenter panel is docked to the right on desktop and stacks beneath the product at narrow widths. It leaves navigation available. Session history and in-flight monitoring require the current browser session and server process. The official live smoke test remains a presenter step.
