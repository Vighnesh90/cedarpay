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

A recorded approval can enable **simulated payments** only after the Verification Decision Engine rechecks the bound document and findings under current policy. The original decision, the recorded workflow revision and the current policy recheck appear separately. Updated details or replacement files without a matching receipt go to a reviewer. **Hosted search** contains both archived passes of the integrated public reference case and separately recorded development evidence. Resetting, navigating, changing scenarios or inspecting evidence has no inference cost.

### Live execution

Configure `OPENAI_API_KEY` with access to the configured model routes in `kyb/.env`, the repository `.env` or the server environment. Keep the key out of source control. Start the demo from the repository root.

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

The demo selector offers the frozen Spanish (CP-V202), semantic (CP-V203), public registry (CP-V204), missing-address (CP-V205), and altered registration (CP-V206) scenarios. Other cases, including expiry (CP-V207), remain available in the evaluation evidence. CP-V205 exercises genuine hosted abstention and the merchant evidence request. Choose **Public registry lookup · Columbia Sportswear** for CP-V204. **Add sample document** attaches the original [CP-V204.pdf](../data/evaluations/submission-validation-v2/documents/CP-V204.pdf), marked as a synthetic specimen without a street address. Before agent implementation uses the manual workflow. After agent implementation uses Recorded Execution for this example and presents the original hosted lookup under its evaluation-only registry rule. CedarLocate found a candidate address and the evidence gate sent the case to specialist review. The evaluation-only rule cannot authorize payments. The hosted benchmark is separate and shows both accepted evidence and ambiguity. CP-K106 exercises unsupported evidence when a matching archive is unavailable. [Validation receipts](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json) · [CedarLocate development results](CEDARLOCATE.md) · [CedarMatch holdout](CEDARMATCH_V04_HOLDOUT.md)

The final hosted follow-up returned verbatim quotes and the correct candidate in **17.767 seconds**. The Verification Decision Engine still escalated. The Oregon filing used a URL variant and the company FAQ quote included surrounding words outside the registered excerpt. The source matcher left both citations inconclusive. The remaining dependency is approval-quality source binding for this case. Keep any further validation separate from the original v2 panel and preserve both observed outcomes. [Follow-up receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-hosted-followup.json) · [Source gate details](READINESS.md#approved-live-run)

Review this dedicated branch as a pull request against the submission branch. Keep the original evaluation artifacts and compare workflow fingerprints when sequencing further integration changes. For a new replay scenario, archive the validated case profile, document digest, workflow hash, timings and model and tool receipts. Recheck the recorded corpus binding when policy, profiles or fixture sources change.

### Missing street address recovery investigation

A review of the integrated and development receipts found no genuine automated approval for a real business with a missing address. The archived CP-K121 approval used the simulated business registry. CP-V205 remains the frozen negative example and the demo's current address scenario. Its genuine receipt shows an explicitly missing address, LOW visual risk, CedarLocate `NOT_FOUND`, no observed address for CedarMatch, and `more_evidence` in both the original decision and current replay. The lookup query uses the source-document identity and excludes the submitted street address. [Integrated live receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json) · [Deterministic replays](../data/evaluations/policy-v2-2/deterministic-replay.json)

| Existing case | Independently corroborated location | Research difficulty and readiness |
| --- | --- | --- |
| **CP-V204, Columbia Sportswear Company** | 14375 NW Science Park Drive, Portland, OR 97229. The Oregon Secretary of State filing connects the legal name, registry ID `6599310` and primary place of business. The SEC annual filing and investor FAQ corroborate headquarters. [Oregon filing](https://records.sos.state.or.us/ORSOSWebDrawer/Record/7808109/file/browserviewable?inline=true#page=1) · [SEC Form 10-K](https://www.sec.gov/Archives/edgar/data/1050797/000105079726000028/colm-20251231.htm) · [Investor FAQ](https://investor.columbia.com/company-information/faq) | The strongest existing end-to-end candidate uses a PDF labeled as a synthetic specimen. A basic headquarters search readily surfaced the address. The golden expected outcome is approval under the evaluation-only Oregon ID policy. Both genuine integrated runs found the corroborated address but left the supporting claims inconclusive. CedarMatch received no observed address and the decision engine routed both runs to specialist review. [Follow-up receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-hosted-followup.json) |
| **Porter Square Books, Inc.** (Porter Square Books) | Cambridge storefront at 1815 Massachusetts Avenue, Cambridge, MA 02140. The merchant site locates the branch and a city licensing agenda corroborates the address. The City of Somerville separately identifies the corporate name. [Locations](https://portersquarebooks.com/where-we-are) · [Cambridge licensing agenda](https://www.cambridgema.gov/-/media/files/licensecommission/agendas/2026/71426boardoflicensecommissionersagenda.pdf#page=4) · [Somerville vendor report](https://s3.amazonaws.com/somervillema-live/s3fs-public/open-checkbook-fy27_1.pdf#page=62) | Strongest manual research example. An exact legal-name search also surfaced the former 25 White Street address, and the business operates a separate Boston branch. The selected model's standalone receipt located the current Cambridge storefront under the branch name. The benchmark did not award discovery or evidence credit, and no end-to-end receipt binds the operating location to a qualifying registration document. [Former Cambridge address](https://www.cambridgema.gov/-/media/files/cdd/econdev/districts/porter_nmassave/porternmassaveretailmap_2023.pdf#page=2) · [Development receipt](../data/evaluations/cedarlocate-v1/final/scored.json) |
| **Omnivore Books on Food** | Storefront at 3885A Cesar Chavez Street, San Francisco, CA 94131. The merchant's hosted storefront and an independent Time Out listing agree, including the `A` suffix. [Storefront](https://omnivorebooks.myshopify.com/pages/about-us) · [Time Out listing](https://www.timeout.com/san-francisco/shopping/omnivore-books) | The address appeared in the merchant's site during a basic search. The standalone receipt found the storefront, with a country-suffix difference in the returned address. It earned neither discovery nor evidence credit. The checked sources establish the location under the trading name, and no existing receipt or supporting document establishes a qualifying registry ID for the same entity. [Development receipt](../data/evaluations/cedarlocate-v1/final/scored.json) |

A [Porter Square Books demo specimen](../data/demo-specimens/porter-square-books-missing-address.pdf) is available for a manual walkthrough. The one-page PDF uses the same synthetic document template as the validation panel. It names the real business and omits the street address. CedarPay generated its fictional issuer, specimen-only registration number `CS-75901` and example expiry. The public Cambridge storefront address is documented above and was excluded from the PDF. The demo registration number has no corresponding public registry record, so the specimen cannot establish the same registered business through the current automated source checks. This file is separate from the golden datasets and has no end-to-end execution receipt.

A deterministic check using Columbia's saved CedarLens, CedarGuard and eligibility findings confirmed that the demo's `US-KYB-2.2` policy blocks lookup on the actual Oregon ID. Both supported requirements require the Cedar demo identifier format and an allowed demo issuer with documented expiry. The other candidates' address references establish storefront locations without supplying the registration and document evidence needed to clear these gates. A fresh run could not validate a candidate against the current demo policy, so CP-V205 remains the primary missing-address scenario and no billable request was made.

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
| Manual review | Declared values and original document together, four match checks, persistent save states, policy inspection, conditional registry research and discretionary demo decisions. |
| Agent review | Stages shown above individual findings, heading and translation in the extracted fields table, narrower focus for approved cases, exception and audit review retained. |
| Presenter | Sidebar execution controls, optional in-page execution monitor, live jobs associated with individual submissions and reset deferred while work is in progress. |
| Integration | The demo presentation, session adapter and manual-demo UI changed. Agent prompts, model routes, automated policy, evaluation inputs and outputs, stored receipts and document bytes remain at the baseline. |

The presenter panel is docked to the right on desktop and stacks beneath the product at narrow widths. It leaves navigation available. Session history and in-flight monitoring require the current browser session and server process. The official live smoke test remains a presenter step.
