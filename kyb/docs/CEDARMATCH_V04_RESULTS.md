# CedarMatch v0.4 development results

**Recommended configuration for independent confirmation:** GPT-6 Luna with medium reasoning. It scored **97.22/100** and recovered the seven legitimate matches that the Python-only baseline rejected. Workflow accuracy increased from **11/18 (61.1%) to 18/18 (100%)**, a gain of **38.9 percentage points**. On the 14 AI-eligible cases, accuracy increased from **7/14 (50%) to 14/14 (100%)**. The candidate made three name recoveries and four address recoveries, with zero false accepts or false rejections on this panel.

The 11-configuration sweep recorded **US$0.1222909** in usage-based expenditure across 154 priced requests, using the rates saved in the report. All requests returned usable structured decisions. The run consumed 65,634 input and 13,120 output tokens, including 3,550 reasoning tokens and zero cached input tokens. There were zero timeouts, retries, or unpriced attempts. Runtime was 21.589 seconds. No holdout requests were made.

## Weighted leaderboard

The shared score weights balanced workflow accuracy at 80%, latency at 10%, and mean API cost at 10%. Latency combines the normalized P50 (75%) and P90 (25%) across each configuration's 14 AI-eligible cases. Cost below is the sum of those requests. All configurations had identical development inputs and grounded excerpts.

| Rank | Model | Reasoning | Workflow correct | AI-eligible correct | False accepts | False rejections | P50 / P90 (s) | API cost (USD) | Score |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | gpt-6-luna | medium | 18/18 | 14/14 | 0 | 0 | 1.522 / 3.986 | 0.0014261 | 97.22 |
| 2 | gpt-6-luna | high | 18/18 | 14/14 | 0 | 0 | 1.591 / 4.031 | 0.0015206 | 96.48 |
| 3 | gpt-6-luna | none | 17/18 | 13/14 | 1 | 0 | 1.266 / 4.040 | 0.0009831 | 95.00 |
| 4 | gpt-6.1-terra | none | 18/18 | 14/14 | 0 | 0 | 1.574 / 4.177 | 0.0095660 | 93.06 |
| 5 | gpt-6.1-terra | low | 18/18 | 14/14 | 0 | 0 | 1.644 / 4.232 | 0.0102010 | 92.06 |
| 6 | gpt-6-luna | low | 16/18 | 12/14 | 2 | 0 | 1.346 / 3.825 | 0.0011051 | 90.38 |
| 7 | gpt-6.1-terra | medium | 18/18 | 14/14 | 0 | 0 | 1.895 / 4.458 | 0.0110010 | 89.02 |
| 8 | gpt-6.2-sol | medium | 18/18 | 14/14 | 0 | 0 | 1.789 / 4.342 | 0.0235740 | 85.24 |
| 9 | gpt-6.1-terra | high | 18/18 | 14/14 | 0 | 0 | 2.141 / 4.799 | 0.0137460 | 84.95 |
| 10 | gpt-6.2-sol | low | 18/18 | 14/14 | 0 | 0 | 2.058 / 4.506 | 0.0229240 | 82.78 |
| 11 | gpt-6.2-sol | high | 18/18 | 14/14 | 0 | 0 | 2.085 / 4.693 | 0.0262440 | 80.75 |

## Decision errors

- **CM4-A06** was falsely accepted by Luna none and Luna low. The merchant supplied Place House, 10 Queen Street. The registry supplied 10 Queen Street Place. Both responses treated the changed street and premises wording as equivalent.
- **CM4-A07** was falsely accepted by Luna low. The response noticed the missing premises number 1 and still accepted the submission using the other address components.
- **CM4-N04** matched across all 11 configurations. The controlled fictional source lists Forgewell Precision Tools LLC and Precision Tools, Forgewell LLC as legal names under fictional company number FICTIONAL-CM-401. Every saved request contains both names and the explicit same-company-number wording in its verified excerpt.

Luna none and Luna low are unsuitable for selection on these results. The match recovery and false-accept counts apply to a small English-only challenge panel with several cases sharing a source. Extraction used reference transcriptions, and every case compared a single field. Production routing should await separately approved confirmation and verification that the reserved cases can pass the application evidence gate.

## Evidence and integration

- [Structured results, request traces and scoring inputs](../data/evaluations/cedarmatch-v04/development-results.json)
- [Original case journal with approved budget, attempts and usage](../data/evaluations/cedarmatch-v04/development-receipts.jsonl)
- [Frozen Python baseline](../data/evaluations/cedarmatch-v04/offline-audit.json)
- [Integration and reproduction instructions](CEDARMATCH_V04_HANDOFF.md)

The CedarPay integration candidate is commit `fb5ac38` on `codex/cedarmatch-evaluation-lab`, based on submission commit `025d16c`. It loads the recorded results, shows all 11 leaderboard rows and exposes per-case traces. The integration owner can cherry-pick that commit or apply its exported Git patch.
