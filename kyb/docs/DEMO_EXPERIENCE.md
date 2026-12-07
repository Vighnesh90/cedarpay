# CedarPay verification demo

Faster verification for legitimate merchants. More focused investigations for risk reviewers.

The scope is fictional US business-document verification under `US-KYB-2.1`. The policy covers business registration and business address evidence. Each case compares legal business name, registration number, business address and labeled document expiry. Simulated payments become available only after a policy-backed verification or a completed human review. The **24-hour baseline** and **one-minute target** are illustrative.

## Start the demo

From the repository root on the demo branch, use Python 3.11 or later.

```sh
python -m pip install -r kyb/requirements.txt
PYTHONPATH=. python -m streamlit run kyb/demo_app.py --server.address 127.0.0.1 --server.port 8512
```

Open [the demo](http://127.0.0.1:8512) at desktop width. **Perspective**, **Workflow**, and **Scenario** stay visible when you switch between Merchant and Risk Operations. Each scenario shares a draft across workflows. Submitted cases preserve the exact details and file bytes used for their decisions. Replacing evidence creates a new case revision and retains its predecessor's history in the session. **Reset demo** clears the current session. Cases and live traces are session-local.

### Recorded execution

Keep **Execution → Recorded execution** selected. When the profile and document digest match, the after-workflow reads the preserved live receipt for that exact submission. The original findings and timing appear immediately. **Execution trace** shows the archive ID, report timestamp, workflow hash, observed stage durations, the parallel vision interval and request usage. Archive IDs derive from the panel, case ID and report digest.

A recorded approval can enable **simulated payments** only after the current CedarResolve rules recheck the bound document and findings locally. The original decision, the recorded workflow revision and the current policy recheck appear separately. Updated details or replacement files without a matching receipt go to a reviewer. **Hosted search** includes the read-only public reference case from integrated validation and separately recorded development evidence. Resetting, navigating, changing scenarios or inspecting evidence has no inference cost.

### Live execution

After the case and spend have been authorized, supply a local `OPENAI_API_KEY` with access to the configured routes. Keep the credential in a local environment file or your process environment. Start the same app with `CEDARPAY_DEMO_LIVE=1`. Choose **After agent implementation → Live execution**, finish intake and authorize the paid submission on the review screen. Submit only disclosure-safe demonstration data.

The integrated validation recorded estimated charges of **US$0.023–0.035 per case**, including two hosted searches. Charges vary with tool and token usage. The app uses the existing **US$0.65** request-reservation limit per live submission. The limit tracks local estimates and reservations. A bill may differ. The server starts a single job per explicit submission and the UI receives genuine stages as they return. **Execution trace** shows the available model and tool receipts. New paid validation requires budget authorization.

## Five-minute recording

Keep the window around 1920 × 1080. The full sequence works in Recorded execution. To stay near five minutes, queue the three additional after-workflow scenarios beforehand. Reset first. In **Merchant → After agent implementation**, select each of **Missing street address**, **Reordered street address**, and **Altered registration** and click **Verify business → Continue to document → Review submission → Submit for verification**. Then select **Spanish address evidence** and **Before agent implementation**.

| Time | Clicks | Show and say |
| --- | --- | --- |
| 0:00–0:35 | **Home → Verify business → Continue to document → Review submission → Submit for verification** | Start at Mar Azul Stationery with zero volume. Show the business fields and evidence shared by both workflows. Point to **Business verification pending**, the illustrative 24-hour queue estimate and disabled payments. |
| 0:35–1:15 | **Open in Risk Operations → Review queue → Open case → Assign to me → Document**. Set **Document type → Address Evidence**, **Issuing authority → Harbor Municipal Utilities**, **Issuing jurisdiction → US**, and **Source language → Spanish**. Click **Business fields → Translation handoff**. | Read the printed issuer and heading. Show where the reviewer records the transcription and English rendering. The original PDF stays alongside the reviewer controls. |
| 1:15–2:20 | Set **Perspective → Merchant** and **Workflow → After agent implementation**. Keep **Spanish address evidence** and click **Verify business → Continue to document → Review submission → Submit for verification → Open in Risk Operations**. In **Agent findings → CedarLens**, open **Original excerpts and field translations**. | CedarLens returned the Spanish heading, rendered it as “Proof of Business Address,” and cited the original. This recorded run produced a policy-backed approval. Switch to **Execution trace** briefly to show the observed timing and current policy recheck. |
| 2:20–2:45 | Set **Perspective → Merchant**, then click **Return to dashboard**. | See the verified banner and enabled simulated payments. The saved workflow took 8.98 seconds. This is a case result. The one-minute decision target remains illustrative. |
| 2:45–3:25 | Set **Perspective → Risk Operations**, then **Scenario → Missing street address → Case workbench → Verification stage → CedarLocate**. Open **Hosted search activity**. Select **Open recorded hosted-search example** for the public control, then **Back to case → Scenario → Reordered street address → Verification stage → CedarMatch**. | Juniper Tide reached hosted search and CedarLocate abstained because it could not support an address. The public control shows actual source citations and a candidate that failed the source gate in both archived passes. CedarMatch recovered an eligible reorder that Python marked as a mismatch. |
| 3:25–4:15 | Choose **Scenario → Altered registration → Verification stage → CedarGuard**. Click **View source page 1** and compare it with **Declared details**. Choose **CedarResolve**. Optionally open **Review checks → Decision → Keep in review** and record the reason. | Read the conflicting registration numbers. CedarGuard returned a visual finding. Reconciliation was gated on this run. CedarResolve sent the case to a person using local rules. |
| 4:15–5:00 | Open **Execution trace** to show overlap, actual model routes and API attempts. Open **Evaluation Lab → Results → CedarMatch**, then choose **Scenario → Spanish address evidence → Compare workflows**. | Show deterministic-versus-hybrid development results and holdout status. Close with the paired merchant outcome, recorded coverage and the illustrative 24-hour and one-minute figures. |

Under **Hosted search → Development benchmark**, choose BookPeople for supported evidence or Third Place Books for branch ambiguity. To walk through manual external research, use the before-workflow **Missing address · simulated registry** case. Save the document inspection and transcribe the legal name, registration and labeled expiry. Confirm that the street address is absent. In **Research**, select **Search simulated registry**, inspect the candidate and click **Use registry address as evidence**. That case’s older integrated receipt shows the eligibility gate preventing hosted execution.

## Design and architecture

- The merchant dashboard puts account readiness above zero-state payment data. The form uses business details, supporting evidence and review in that order. Persistent navigation and an explicit capability status reflect public payments-dashboard patterns. [Stripe Dashboard](https://support.stripe.com/topics/dashboard) · [Account setup](https://docs.stripe.com/get-started/account/set-up) · [Hosted onboarding](https://docs.stripe.com/connect/hosted-onboarding) · [Verification requirements](https://docs.stripe.com/connect/handling-api-verification)
- Risk Operations uses a sortable queue, the same submitted case and an original-document pane alongside the checklist. Desktop reviewers can keep the source in view and jump to cited pages. The named internal reviewer screenshot was unavailable. The split-pane layout follows the brief's description. CedarPay uses forest green, neutral surfaces and muted status colors with its own wordmark and training specimens. [Dashboard search](https://docs.stripe.com/dashboard/search) · [Radar reviews](https://docs.stripe.com/radar/transaction-reviews)
- The demo runs in Streamlit. `kyb/demo/state.py` keeps profile and document revisions. `execution.py` observes the existing stage runner and reads immutable smoke and benchmark receipts. `review.py` records reviewer evidence and checks registration, issuer, expiry, translation and supported matches before human verification. `merchant.py`, `workbench.py` and `evidence.py` render the shared case for the two audiences. Evaluation Lab uses its original readers with the paid tester excluded from the demo entry point.
- CedarLens and CedarGuard use rendered pages and schema-constrained Responses API outputs in parallel. Eligibility corroborates the original document locally. CedarLocate runs only on eligible missing-address cases, and returns sources for independent assessment. CedarMatch uses Python for exact or normalized matches and reserves inference for grounded ambiguity that cleared the remaining local checks. CedarResolve applies policy in Python. [Responses API](https://developers.openai.com/api/reference/responses/overview) · [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) · [Hosted web search](https://developers.openai.com/api/docs/guides/tools-web-search)

## Evidence and integration

The demo was rebased onto `ba7f79b29ddeec456da4230529c1d16b4e326fab`, the verified `codex/kyb-submission` head containing validation v2 and the hosted follow-up. Its seven-case live panel matched **6/7** expected dispositions and verified **3/4** eligible cases. It captured both planned hosted executions. The earlier smoke routed **11/11** to review and matched **4/8** scored dispositions. Both cohorts remain in Evaluation Lab. [Validation methodology and outcomes](READINESS.md) · [Evaluation Lab results](EVALUATION_RESULTS.md)

The demo uses the revised, frozen Spanish (CP-V202), semantic (CP-V203), altered registration (CP-V206) and expiry (CP-V207) scenarios. CP-V205 exercises genuine hosted abstention and the merchant evidence request. CP-V204 is a read-only public benchmark control from the same integrated panel. Its test policy admits a single public registry ID for the named case. It discovered the expected candidate address and escalated because the returned evidence failed the source gate. The hosted benchmark is separate and shows both accepted evidence and ambiguity. CP-K106 exercises unsupported evidence when a matching archive is unavailable. [Validation receipts](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json) · [CedarLocate development results](CEDARLOCATE.md) · [CedarMatch holdout](CEDARMATCH_V04_HOLDOUT.md)

The final hosted follow-up returned verbatim quotes and the correct candidate in **17.767 seconds**. CedarResolve still escalated. The Oregon filing used a URL variant and the company FAQ quote included surrounding words outside the registered excerpt. The source matcher left both citations inconclusive. The remaining dependency is approval-quality source binding for this case. Keep any further validation separate from the original v2 panel and preserve both observed outcomes. [Follow-up receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-hosted-followup.json) · [Source gate details](READINESS.md#approved-live-run)

Review this dedicated branch as a pull request against the submission branch. Keep the original evaluation artifacts and compare workflow fingerprints when sequencing further integration changes. For a new replay scenario, archive the validated case profile, document digest, workflow hash, timings and model and tool receipts. Recheck the recorded corpus binding when policy, profiles or fixture sources change.

## Verification

```sh
PYTHONPATH=. python -m unittest discover -s kyb/tests -v
PYTHONPATH=. python -m unittest discover -s tests -v
```

Browser captures cover the merchant dashboard and verification states, manual queue and case checklist, the four agent evidence views, CedarResolve, hosted-search abstention, technical trace, Evaluation Lab and workflow comparison. The desktop review uses 1440 × 900 and 1920 × 1080. A 430-pixel mobile viewport checks navigation and the merchant dashboard. Offline verification exercises receipt binding, completed manual review, case revisions, source-supported registry evidence, execution failure and policy protections. This branch adds no paid validation results.
