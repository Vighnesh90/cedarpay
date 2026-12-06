# Recorded Evaluation Lab results

The matrices below reproduce the saved reports. CedarLens and CedarGuard pool measurements from different scheduling conditions, so both rankings are provisional. CedarMatch and CedarLocate use a historical synthetic stage matrix. No new paid benchmark was run for this update.

## CedarLens — Document understanding

The frozen comparison uses 23 documents per configuration. It contains 111 extraction checks, 92 classification checks and 7 translation checks. The leading recorded configuration, GPT-6.2 Sol with low reasoning, passed 107/111 extraction, 78/92 classification and 5/7 translation checks. At 84.20 accuracy it led GPT-6 Luna with no reasoning by 15.42 points. Its P50/P90 were 8.216/9.434 seconds versus 4.583/5.105 seconds for Luna, and it cost an estimated US$0.01524 versus US$0.00060 per attempted document. The weight on accuracy gave Sol the lead. The holdout returned usable answers on 2/3 cases. Its extraction, classification and translation counts were 8/10, 7/12 and 1/2 respectively, including the service failure in applicable denominators.

The original 11-worker sweep and 4-worker partial retest used per-document scheduling with a shared worker pool. Across the 92 repeated cases, saved prompts, schemas, input descriptors, requested model settings and service tier matched. Original captures contained four connection failures across all 253 development cases. The retest recorded no service failures on its 92 development cases. Observed latency moved in both directions. Worker count, changing cache usage and historical retry-policy differences prevent a causal conclusion. A full comparable single-worker rerun remains outstanding. [Investigation and reproduction](PHASE1.md) · [Saved pooled report](../../runs/kyb-phase1/agent1-phase1-retest-v2-complete.json)

Known estimated expenditure for the historical sequence was US$3.03144 with US$1.182 reserved for unknown charges. The pooled report separately shows US$0.15420 for priced translation grading and US$0.00651 for judge calibration. A new comparable run is estimated at US$2.15–2.30 before any new retries, with roughly 43 minutes of serialized model time plus local overhead and retries. The documented US$10 run limit is the historical reservation budget. The estimates use token receipts and model pricing.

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

## CedarGuard — Visual tampering detection

GPT-6.1 Terra with no reasoning leads the saved mixed-window retest. It achieved 63.00 balanced accuracy at P50/P90 of 2.331/3.418 seconds and US$0.00044 per document. GPT-6.2 Sol medium achieved 69.00 accuracy at 2.911/4.680 seconds and US$0.00591. Terra’s lower cost and latency offset its lower accuracy in the weighted score. It missed 33/50 manipulated receipts in the comparison and 5/10 in the holdout. It remains a candidate for review, with no routing change supported by this evaluation. The 33-worker ceiling stayed fixed while the scheduling window changed from three documents to 33 for the narrower retest. Known estimated expenditure was US$3.40344, with US$0.10761 reserved for unknown charges. [Benchmark and methods](PHASE2.md) · [Saved pooled report](../../runs/kyb-phase2/cedarguard-find-it-again-v1-retest.json)

| Model | Reasoning effort | Accuracy score | Latency score | Cost score | Overall score | Rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| gpt-6.1-terra | none | 63.00 | 86.08 | 97.28 | 68.74 | 1 |
| gpt-6.2-sol | medium | 69.00 | 72.41 | 20.95 | 64.54 | 2 |
| gpt-6.2-sol | low | 65.00 | 73.53 | 28.55 | 62.21 | 3 |
| gpt-6-luna | none | 51.00 | 100.00 | 100.00 | 60.80 | 4 |
| gpt-6.1-terra | low | 55.00 | 84.92 | 68.30 | 59.32 | 5 |
| gpt-6.1-terra | medium | 55.00 | 74.59 | 63.24 | 57.78 | 6 |
| gpt-6.1-terra | high | 59.00 | 27.88 | 47.54 | 54.74 | 7 |
| gpt-6.2-sol | high | 66.00 | 9.39 | 0.00 | 53.74 | 8 |
| gpt-6-luna | medium | 46.00 | 69.04 | 98.58 | 53.56 | 9 |
| gpt-6-luna | high | 44.00 | 67.17 | 98.04 | 51.72 | 10 |
| gpt-6-luna | low | 40.00 | 83.63 | 99.11 | 50.27 | 11 |

## CedarMatch and CedarLocate

The bundled 12-document stage matrix uses frozen synthetic inputs. GPT-6 Luna low achieved 44/44 applicable field checks for CedarMatch and 4/4 eligible lookup outcomes for CedarLocate. All ranked configurations tie on accuracy in both stages, so lowest measured latency and model cost determined the two leads. The matrix covers Luna, GPT-5.4 mini and GPT-5.4. The newer Luna, Terra and Sol sweep does not establish Terra or Sol performance on these stages. External provider cost and live network latency were outside the simulated lookup measurements. [Bundled agent matrix](../data/evaluations/agent-matrix.json)

### CedarMatch — Information validation

| Model | Reasoning effort | Accuracy score | Latency score | Cost score | Overall score | Rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| gpt-6-luna | low | 100.00 | 100.00 | 100.00 | 100.00 | 1 |
| gpt-6-luna | medium | 100.00 | 93.32 | 99.90 | 99.32 | 2 |
| gpt-6-luna | high | 100.00 | 92.52 | 99.64 | 99.22 | 3 |
| gpt-5.4-mini | low | 100.00 | 97.08 | 80.68 | 97.78 | 4 |
| gpt-5.4-mini | medium | 100.00 | 92.22 | 76.33 | 96.86 | 5 |
| gpt-5.4-mini | high | 100.00 | 73.95 | 70.57 | 94.45 | 6 |
| gpt-5.4 | low | 100.00 | 80.95 | 32.13 | 91.31 | 7 |
| gpt-5.4 | medium | 100.00 | 50.68 | 22.15 | 87.28 | 8 |
| gpt-5.4 | high | 100.00 | 0.00 | 0.00 | 80.00 | 9 |

### CedarLocate — Address verification

| Model | Reasoning effort | Accuracy score | Latency score | Cost score | Overall score | Rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| gpt-6-luna | low | 100.00 | 100.00 | 100.00 | 100.00 | 1 |
| gpt-6-luna | high | 100.00 | 85.07 | 99.58 | 98.47 | 2 |
| gpt-6-luna | medium | 100.00 | 70.00 | 99.71 | 96.97 | 3 |
| gpt-5.4-mini | low | 100.00 | 68.38 | 79.79 | 94.82 | 4 |
| gpt-5.4-mini | medium | 100.00 | 61.82 | 73.38 | 93.52 | 5 |
| gpt-5.4 | low | 100.00 | 79.89 | 36.42 | 91.63 | 6 |
| gpt-5.4-mini | high | 100.00 | 36.26 | 71.16 | 90.74 | 7 |
| gpt-5.4 | medium | 100.00 | 42.31 | 20.89 | 86.32 | 8 |
| gpt-5.4 | high | 100.00 | 0.00 | 0.00 | 80.00 | 9 |

## End-to-end workflow evaluation

The recorded 29-document registry-layout runs matched 29/29 expected dispositions for both the configured and GPT-5.4 low routes on the synthetic corpus. Median latency was 9.78 seconds and 14.00 seconds respectively. The separate two-case Phase 2 leader workflow smoke matched 1/2 expected decisions. Its median was 9.495 seconds and its known estimated model cost was US$0.03918. This smoke does not establish performance on the 29-case cohort. Workflow comparisons report disposition accuracy, false acceptance, false rejection and measured workflow timings and charges. They have no authoritative composite ranking across different policy revisions and cohorts. [Configured run](../data/evaluations/registry-layout-configured.json) · [GPT-5.4 baseline](../data/evaluations/registry-layout-gpt54-low.json) · [Two-case smoke](../../runs/kyb/2026-12-06-phase2-leader-workflow-v1.json)
