# CedarPay KYB · Phase 1 live results

## Provisional model comparison

The original sweep and four-configuration retest ran under different concurrency and retry conditions. The pooled historical scores below use seven configurations from the original sweep and four from the retest. A fresh fixed-worker sweep has not run. [Recorded pooled measurements and traces](../../runs/kyb-phase1/agent1-phase1-retest-v2-complete.json)

| Model | Reasoning effort | Accuracy score | Latency score | Cost score | Overall score | Rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| gpt-6.2-sol | low | 84.20 | 68.09 | 19.75 | 76.15 | 1 |
| gpt-6-luna | none | 68.78 | 100.00 | 100.00 | 75.02 | 2 |
| gpt-6-luna | low | 67.39 | 95.14 | 99.55 | 73.38 | 3 |
| gpt-6-luna | high | 68.72 | 43.94 | 96.33 | 69.00 | 4 |
| gpt-6.2-sol | high | 79.44 | 34.38 | 0.00 | 66.99 | 5 |
| gpt-6-luna | medium | 62.57 | 67.70 | 98.01 | 66.62 | 6 |
| gpt-6.1-terra | low | 63.95 | 76.72 | 73.60 | 66.19 | 7 |
| gpt-6.2-sol | medium | 74.14 | 53.46 | 14.55 | 66.11 | 8 |
| gpt-6.1-terra | none | 61.12 | 83.75 | 76.09 | 64.88 | 9 |
| gpt-6.1-terra | medium | 64.85 | 35.54 | 63.19 | 61.76 | 10 |
| gpt-6.1-terra | high | 63.89 | 0.00 | 50.62 | 56.18 | 11 |

**Provisional leader.** GPT-6.2 Sol at low reasoning achieved 84.20 accuracy, including 107/111 extraction checks, 78/92 classification checks and 5/7 translation checks. Luna with no reasoning achieved 68.78 accuracy, reached 4.583 s P50 versus Sol's 8.216 s and cost about US$0.000603 per document versus US$0.015240. The 15.42-point accuracy lead was enough to outweigh the latency and cost differences in the pooled score. Luna at high reasoning fabricated a registration identifier in one case. Sol at low reasoning had zero recorded critical development errors and a service failure on one holdout case. Route selection remains provisional.

**Worked example.** Sol's accuracy is 100 × (107/111 + 78/92 + 5/7) ÷ 3 = 84.202526. Its 8.216 s P50 normalizes to 64.881585 between 4.583 and 14.928 s. Its 9.4342 s P90 normalizes to 77.734005 between 5.1048 and 24.5488 s. The weighted latency score is 68.094690. The US$0.01524026087 average normalizes to 19.749526 between US$0.00060314174 and US$0.01884243478. The overall score is 0.80 × 84.202526 + 0.10 × 68.094690 + 0.10 × 19.749526 = 76.15. Rounding occurs after scoring.

## Concurrency investigation

The original run used one shared pool capped at 11 workers, and the retest used one pool capped at four. Each scheduled a single document across its candidates and waited for that round to finish. The bounds therefore applied both to the sweep process and to each document. They are configured maxima. Actual overlap and provider-side queueing were not instrumented.

| Retested configuration | Original P50 / P90 (s) | Retest P50 / P90 (s) |
| --- | ---: | ---: |
| Terra low | 7.614 / 10.344 | 7.034 / 9.394 |
| Terra medium | 11.243 / 15.619 | 11.654 / 15.372 |
| Terra high | 16.108 / 29.284 | 14.928 / 24.549 |
| Sol low | 8.613 / 9.334 | 8.216 / 9.434 |

- The original development sweep recorded four connection errors in 253 attempts. The errors affected four configurations, each with one failed document, and left four costs unknown. No development request was retried and no rate-limit error was recorded. The retest recorded 92 first-attempt responses, all priced, with zero retries and zero recorded service failures or rate-limit errors.
- The original Luna holdout returned three answers. Sol's later holdout returned two of three. The Spanish notice exhausted a technical retry in 105.607 s and the terminal error was a timeout. Both exchanges lacked billing usage. The retry delay was unavailable in this historical receipt. The shared protocol now records a 0.5 s technical delay.
- The retest references the original file digest and identical dataset and request-contract digests. All 92 paired first-request views match, including instructions, schema, model, effort, token limit, service tier and input image descriptors. The receipt views record image metadata in place of raw bytes. The matching source-code fingerprints and frozen document hashes establish the expected rendering path and case bytes. Provider-side execution remained unobserved.
- Across the 22 matched priced cases per Terra configuration, mean input stayed at 4,399.32 tokens and mean cached input moved from 1,712.00 tokens to 1,634.18 in the retest. Sol's matched mean input stayed at 4,493.32 with zero cache hits in both runs. Mean billed output changed in every retested configuration. For example, Terra medium rose from 858.50 to 902.59 tokens and Sol low fell from 636.41 to 625.23.

Some percentiles improved while others worsened. The repeat used a selected subset in a different execution window, with changed cache and output usage. The records do not establish how much latency or reliability difference the worker limit caused. A sequential comparison is prepared and remains pending. [Fixed-concurrency protocol and cost estimate](PHASE1.md#fixed-concurrency-reproduction)

The recorded original, subset retest and later holdout total US$3.03144 in known estimated API spend. Another US$1.182 was reserved for unknown usage, so full spend remains unknown. Retesting added US$0.92065 in known estimated spend and the further holdout added US$0.02816. Retained comparison and current holdout translation-grading receipts total US$0.15420, separate from operational cost. The original run also retains superseded candidate grades.

## Original comparison

Live Agent 1 evaluation on 6 December 2026 SGT. 11 configurations attempted 23 shared comparison cases. 7 configurations had the measurements needed for the overall ranking.

Agent 1 now extracts original values and separate issue and expiry dates, semantically classifies the document, and translates relevant evidence in one strict Responses API call. CedarPay applies the eligibility policy in Python. Evaluation Lab shows the Phase 1 rankings with underlying measurements and preserves the earlier downstream comparisons.

[Methods and reproduction](PHASE1.md) · [Full wire requests and schemas](PHASE1_API_REQUEST.json) · [Dataset and provenance](../data/phase1/README.md) · [Local raw trace and report](../../runs/kyb-phase1/agent1-phase1-v1.json) · [Aggregate JSON](../../output/phase1/agent1-phase1-v1-summary.json)

## Frozen dataset

| Dataset | Data type | Comparison | Holdout |
| --- | --- | --- | --- |
| Boletín Oficial del Registro Mercantil | genuine | 5 | 1 |
| Canada Gazette Part I, official French notices | genuine | 2 | 1 |
| CedarPay fictional specimens | synthetic | 6 | 0 |
| Companies House public filing history | genuine | 7 | 1 |
| Oregon Secretary of State Active Businesses – ALL | genuine | 3 | 0 |

Comparison denominators per configuration are **111 extraction checks, 92 classification checks, and 7 translation checks**. The holdout has **10 extraction checks, 12 classification checks, and 2 translation checks**. All inputs replay saved source snapshots, including three Oregon registry rows rendered as organization-only PDFs. The French heading references come from official English parallel notices. The Spanish heading references are provisional and were prepared before candidate inference. The translation judge passed four authored calibration examples. The answer selection and translation labels lack independent bilingual human adjudication.

## Model comparison

Scores are out of 100. Accuracy contributes 80%, latency 10%, and estimated cost 10%.

GPT-6.2 Sol at `none` was unsupported according to the model documentation.

| Model | Reasoning effort | Accuracy | Latency score | Cost score | Overall | Rank |
| --- | --- | --- | --- | --- | --- | --- |
| gpt-6-luna | none | 68.78 | 100.00 | 100.00 | 75.02 | 1 |
| gpt-6-luna | low | 67.39 | 92.80 | 99.55 | 73.15 | 2 |
| gpt-6-luna | high | 68.72 | 16.97 | 96.33 | 66.30 | 3 |
| gpt-6-luna | medium | 62.57 | 52.31 | 98.01 | 65.09 | 4 |
| gpt-6.1-terra | none | 61.12 | 76.09 | 76.09 | 64.11 | 5 |
| gpt-6.2-sol | medium | 74.14 | 31.45 | 14.55 | 63.91 | 6 |
| gpt-6.2-sol | high | 79.44 | 3.12 | 0.00 | 63.86 | 7 |
| gpt-6.1-terra | high | 61.42 | — | — | — | — |
| gpt-6.1-terra | low | 60.34 | — | — | — | — |
| gpt-6.1-terra | medium | 58.17 | — | — | — | — |
| gpt-6.2-sol | low | 72.03 | — | — | — | — |

4 attempts across 4 configurations had no usage receipt. Failed requests count against the applicable accuracy denominators. Complete per-attempt cost and the overall rank are unavailable for those configurations. Raw latency measurements remain visible.

## Underlying measurements

| Model | Reasoning | Extraction % | Classification % | Translation % | P50 s | P90 s | Input tokens avg | Output tokens avg | Reasoning tokens avg | API cost / doc US$ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6-luna | none | 91.89 | 85.87 | 28.57 | 4.583 | 5.105 | 4404.0 | 633.7 | 0.0 | 0.00060 |
| gpt-6-luna | low | 90.99 | 82.61 | 28.57 | 5.055 | 6.223 | 4404.0 | 799.1 | 174.2 | 0.00069 |
| gpt-6-luna | high | 92.79 | 84.78 | 28.57 | 10.056 | 17.844 | 4404.0 | 1971.3 | 1326.9 | 0.00127 |
| gpt-6-luna | medium | 91.89 | 81.52 | 14.29 | 8.047 | 10.691 | 4404.0 | 1358.7 | 721.5 | 0.00097 |
| gpt-6.1-terra | none | 91.89 | 77.17 | 14.29 | 6.497 | 6.948 | 4404.0 | 437.3 | 0.0 | 0.00496 |
| gpt-6.2-sol | medium | 93.69 | 85.87 | 42.86 | 9.964 | 10.964 | 4498.0 | 719.2 | 71.2 | 0.01619 |
| gpt-6.2-sol | high | 96.40 | 84.78 | 57.14 | 11.657 | 16.256 | 4498.0 | 984.7 | 340.3 | 0.01884 |
| gpt-6.1-terra | high | 92.79 | 77.17 | 14.29 | 16.108 | 29.284 | — | — | — | — |
| gpt-6.1-terra | low | 82.88 | 69.57 | 28.57 | 7.614 | 10.344 | — | — | — | — |
| gpt-6.1-terra | medium | 87.39 | 72.83 | 14.29 | 11.243 | 15.619 | — | — | — | — |
| gpt-6.2-sol | low | 92.79 | 80.43 | 42.86 | 8.613 | 9.334 | — | — | — | — |

## Original comparison findings and failures

**GPT-6 Luna at `none` reasoning** ranked first with **75.02/100**. It measured 68.78/100 accuracy and US$0.00060 estimated cost per attempted document. **GPT-6.2 Sol at high reasoning** achieved the highest measured accuracy at **79.44/100**, with 11.657 s median latency and US$0.01884 estimated cost per document. Luna was the historical leader among the seven priced configurations. The small holdout and weak translation results limit the strength of the recommendation.

| Source type | Extraction | Classification | Translation |
| --- | --- | --- | --- |
| genuine | 69/76 | 59/68 | 2/7 |
| synthetic | 33/35 | 20/24 | — |

Luna at high reasoning recorded the comparison’s sole critical failure. It supplied a business registration number for the Canada Gazette KOHO notice, where the gold label specified an absent value. Luna at `none` reasoning recorded zero critical failures in the comparison and holdout.

Luna at `none` passed **2/2 official parallel French checks** and **0/5 provisional Spanish checks** on the comparison panel. On the Spanish notices it translated the Gazette masthead. The labels specify the notice titles inside that page. The same source-selection issue appeared on the Spanish holdout. Future calibration should adjudicate heading targets with bilingual reviewers and include more independent translations of business fields.

## Untouched holdout

| Model | Reasoning | Extraction | Classification | Translation | Accuracy score | Critical failures |
| --- | --- | --- | --- | --- | --- | --- |
| gpt-6-luna | none | 7/10 | 9/12 | 1/2 | 65.00 | 0 |

## Token cap and spend

Agent 1 used the 6,000 initial cap and 12,000 retry cap for this comparison. Maximum observed output was **4,338 tokens per measured attempt**. Maximum observed reasoning usage was **3,624 tokens**. The development and holdout sets incurred **0 cap retries**. Retain the measured finite caps for the current demo and revisit them with a wider range of multi-page documents.

Known estimated API usage in the recorded run was **US$2.0826** against a **US$10.00** budget. Unpriced attempts retained **US$0.5500** of budget reservation. A separate preliminary protocol check on a fictional specimen used an estimated US$0.00079.

Evaluation-only charges are separate from candidate production measurements. Compatibility smoke calls cost an estimated US$0.0861. Judge calibration cost US$0.0065 and grading calls cost US$0.1505.

## Implementation and verification

- Production Agent 1 and eligibility policy are in `kyb/agents.py`, `kyb/core.py`, and `kyb/data/policies.json`.
- Frozen fixtures and exact scoring are in `kyb/data/phase1/`, `kyb/phase1_eval.py`, and `kyb/phase1_grading.py`.
- Evaluation Lab sections and data-backed tooltips are in `kyb/app.py` and `kyb/phase1_results.py`.
- The original run recorded 60 passing KYB tests and 16 refund regression tests. Its browser check used recorded results.

[Results screenshot](../../output/phase1/results.jpg) · [Expanded measurements screenshot](../../output/phase1/measurements.jpg) · [Full measurement table screenshot](../../output/phase1/measurements-full.jpg)
