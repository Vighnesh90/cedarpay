# Reconciled evaluations and Astra extension

This is the historical evaluation and extension record. Current CedarGuard selection is GPT-6.2 Sol High under the [90/5/5 business-risk regrade](CEDARGUARD_BUSINESS_RISK_REGRADING.md); the earlier rankings and recommendations below are preserved.

## Reconciled rankings

| Agent | Best recorded setup | Accuracy | Latency, P50 / P90 | Model cost per case | Overall |
| --- | --- | ---: | ---: | ---: | ---: |
| CedarLens | GPT-6.2 Sol medium | 84.99% | 9.112 / 10.694 s | $0.01608 (receipt-backed) | 75.88 |
| CedarGuard | GPT-6.1 Terra none | 67.00% | 1.873 / 3.002 s | $0.00240 (includes one estimate) | 70.26 |
| CedarMatch | Evidence approval pending | Python baseline 50% | — | — | — |
| CedarLocate | GPT-6 Luna low, approved | 72.50% | 5.43 / 6.81 s | $0.01348 | 78.00 |

CedarLens uses the completed 23-case serial comparison. The four connection failures from its older comparison now have estimates in a separate historical artifact. They were never retried within that original run. They do not change the serial recommendation. [Serial ranking](../data/evaluations/cedarlens-cost-reconciled-v1.json) · [Historical cost reconciliation](../data/evaluations/cedarlens-original-cost-reconciled-v1.json)

CedarGuard uses the single 100-case comparison with three documents scheduled at a time. Four missing initial receipts were attributable to three connection errors and one timeout, and all four request retries recovered. The historical client limits were 90 seconds for CedarLens and 75 seconds for CedarGuard, with SDK retries disabled for both. The configured project key can access the Astra catalog record and received HTTP 403 for organization usage and costs. Failed attempts had no response or request IDs to reconcile. Receipt-backed costs use measured tokens and published rates. They are separate from invoice totals.

Each missing charge uses the median of successful attempts from the same model and reasoning effort with the same output cap and image dimensions or page count. The recovered attempt is charged from its existing receipt once. The four estimates were varied independently over their observed reference ranges in 16 scenarios. GPT-6.1 Terra none led in all 16. It detected 22/50 manipulations and correctly classified 45/50 unmanipulated cases. The previously completed holdout measured GPT-6 Luna none, so the Terra lead is a development result and warrants review before routing. [CedarGuard ranking and missing-attempt ledger](../data/evaluations/cedarguard-cost-reconciled-v1.json)

## Astra extension

OpenAI lists `gpt-6.2-astra` with image input, structured outputs, and five reasoning levels, `low`, `medium`, `high`, `xhigh` and `max`. Project catalog retrieval returned HTTP 200. A paid image and schema preflight still needs to run after spending approval. Standard short-context rates are US$8 per million input tokens, US$0.40 per million cached input tokens, and US$40 per million output tokens. [OpenAI Astra model](https://developers.openai.com/api/docs/models/gpt-6.2-astra) · [Supported reasoning levels](https://developers.openai.com/api/docs/models)

| Extension | New development calls | Vision smoke | Indicative development plus smoke spend |
| --- | ---: | ---: | ---: |
| CedarLens | 115 | 5 | $7.38–$9.02 |
| CedarGuard | 500 | 5 | $10.85–$15.40 |

The estimates reprice recorded Sol token use without cache discounts. Extra-high and max output usage may exceed the historical range. Add up to 39 CedarLens translation-judge calls before retries. Reserve costs for the eligible per-request retry and use one worker per configuration, rotating candidate order between case rounds. Holdout runs only if an Astra configuration leads the combined development comparison, with one worker and three CedarLens or 20 CedarGuard holdout cases. Only one paid extension can run in the worktree at a time. The approved no-cap mode retains per-request token limits and the shared retry policy. Reports preserve existing results and mark the combined ranking provisional because prior and new latency were collected under different worker counts.

Plan commands require no inference:

```sh
python -m kyb.astra_extension lens /path/to/2026-12-06-cedarlens-controlled-serial-v1.json
python -m kyb.astra_extension guard /path/to/cedarguard-33-workers-20261206T123258Z.json
```

Pass an approved `--budget-usd` or explicit `--no-spend-cap`, plus a new `--out` path under `runs/kyb-astra/` to run one extension. CedarMatch awaits evidence and baseline approval. CedarLocate has a finalized development ranking. Independent holdout validation is pending. [CedarLocate evaluation](CEDARLOCATE.md) [CedarMatch evidence review](CEDARMATCH_EVIDENCE_REVIEW.md)

### Live Astra results

**CedarLens completed.** Across the 16 configurations, GPT-6.2 Sol medium remained first at **85.56/100** after renormalization. The best Astra configuration was low reasoning at **71.32/100**, ranked eighth overall. It extracted 107/111 fields versus 106/111 for Sol medium. It classified 80/92 attributes versus 81/92 and passed 2/7 translations versus 5/7. P50/P90 were 9.18/11.63 seconds for Astra low and 9.11/10.69 seconds for Sol medium. Model cost per case was $0.06069 versus $0.01608. Astra max had two unresolved service failures, and six timeout attempts across its development cases lacked usage. The estimates for those attempts do not change the leader. Receipt-backed spend for the extension, preflight and translation judge was **$9.99**, with **$0.78** estimated for missing attempts. The existing Sol holdout remains the confirmation result. The live Astra cohort used five workers and the prior cohort used one, which limits cross-cohort latency comparisons. [CedarLens Astra leaderboard and reconciliation](../data/evaluations/cedarlens-astra-extension-v1.json)

**CedarGuard completed.** GPT-6.1 Terra with no reasoning led at **73.25/100**. GPT-6.2 Sol medium was within **0.03 points**, and the lead changed across the 64 missing-cost scenarios. Terra detected 22/50 manipulations with 5 false flags on 50 unmanipulated receipts. Astra low, the best Astra setting at **62.29/100** and eighth overall, detected 26/50 manipulations with 18 false flags. Its four net additional detections came with thirteen additional false flags. An exploratory paired check on this benchmark gave an exact two-sided McNemar p-value of 0.289 for the detection change and 0.0002 for the false flag change. Astra low had a 5.84-second P50 and 8.51-second P90 and cost $0.02169 per case, versus 1.87/3.00 seconds and $0.00240 for Terra. Astra max had 18 unresolved service failures. The previous Luna holdout remains the only CedarGuard holdout result. Defer a routing recommendation. [CedarGuard Astra leaderboard and reconciliation](../data/evaluations/cedarguard-astra-extension-v1.json)

The Astra-only runs totalled **$26.75 in receipt-backed costs**, with **$2.96 estimated** for 50 additional attempts without usage. Estimated combined expenditure is **$29.71**. These figures include the fixed CedarLens judge and both agents' smoke requests. Original evaluation results and run files remain separate.
