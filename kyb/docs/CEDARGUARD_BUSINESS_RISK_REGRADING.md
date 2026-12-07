# CedarGuard business-risk regrade

The sixteen configurations were recalculated from archived class counts and full-precision latency and reconciled cost measurements. The source receipts, original weights and original rankings are preserved. The original latency normalization compares P50 and P90 independently on a 0–100 scale with the fastest configuration at 100, the slowest at 0, and weights of 75% and 25%. Cost uses the same lower-is-better normalization. The denominator for each accuracy class includes inconclusive and unavailable responses.

**Weighted accuracy = 0.80 × manipulation detection rate + 0.20 × non-manipulation detection rate.**

**Overall score = 0.90 × weighted accuracy + 0.05 × latency + 0.05 × cost.**

| Rank | Model | Reasoning | Weighted accuracy | Latency score | Cost score | Overall |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | gpt-6.2-sol | high | 62.8000 | 86.4545 | 90.0488 | 65.345166 |
| 2 | gpt-6.2-sol | medium | 62.0000 | 95.9862 | 92.2881 | 65.213713 |
| 3 | gpt-6.2-sol | low | 56.0000 | 96.8910 | 93.0877 | 59.898938 |
| 4 | gpt-6.1-terra | none | 53.2000 | 99.4390 | 97.0947 | 57.706686 |
| 5 | gpt-6.2-astra | low | 54.4000 | 87.8620 | 71.0691 | 56.906556 |
| 6 | gpt-6.2-astra | xhigh | 54.4000 | 67.9994 | 48.4216 | 54.781052 |
| 7 | gpt-6.2-astra | high | 53.2000 | 76.4315 | 59.2286 | 54.663006 |
| 8 | gpt-6.2-astra | medium | 51.2000 | 82.7585 | 69.7280 | 53.704324 |
| 9 | gpt-6.1-terra | high | 38.0000 | 92.0062 | 94.8028 | 43.540452 |
| 10 | gpt-6.1-terra | low | 34.0000 | 98.0622 | 96.8909 | 40.347654 |
| 11 | gpt-6.1-terra | medium | 33.2000 | 95.1372 | 96.2612 | 39.449919 |
| 12 | gpt-6-luna | none | 31.6000 | 100.0000 | 100.0000 | 38.440000 |
| 13 | gpt-6.2-astra | max | 42.0000 | 0.0000 | 0.0000 | 37.800000 |
| 14 | gpt-6-luna | low | 27.6000 | 98.2347 | 99.9251 | 34.747989 |
| 15 | gpt-6-luna | medium | 26.4000 | 97.0880 | 99.8843 | 33.608613 |
| 16 | gpt-6-luna | high | 26.0000 | 95.7313 | 99.7894 | 33.176036 |

## Leading configurations

| Measure | GPT-6.2 Sol High | GPT-6.2 Sol Medium |
| --- | ---: | ---: |
| Manipulations detected | 30/50 (60%) | 29/50 (58%) |
| Unmanipulated documents cleared | 37/50 (74%) | 39/50 (78%) |
| False negatives (LOW) | 20 | 21 |
| False positives (HIGH) | 13 | 11 |
| P50 / P90 | 6.223 / 10.8425 s | 3.0355 / 5.0009 s |
| Estimated cost per case | $0.00762218 | $0.00596188 |
| Weighted accuracy | 62.8 | 62.0 |
| Overall | 65.3451663217 | 65.2137129881 |

High = 0.90 × 62.8 + 0.05 × 86.4545073801 + 0.05 × 90.0488190542.
Medium = 0.90 × 62.0 + 0.05 × 95.9861867467 + 0.05 × 92.2880730156.

High leads by about 0.13145 points. On this panel it detected one more manipulation and produced two more false flags. Medium had lower latency and estimated cost. The panel consists of receipts, and the aggregate difference does not establish statistical significance or independent business-document performance. High is now the recommended and configured runtime because CedarPay deliberately prioritizes manipulation detection under the agreed scoring methodology. This is a provisional prototype selection; independent validation on representative business registration documents is required before production deployment. The prior Medium recommendation remains documented in the historical integration audit. New live requests use High; preserved recordings retain their original model and reasoning settings. The higher receipt-evaluation cost is not a measured increase in business-document workflow cost.

[Historical scoring and results](PHASE2_RESULTS.md) · [Reconciled measurements](../data/evaluations/cedarguard-astra-extension-v1.json) · [Independent holdout preparation](INDEPENDENT_HOLDOUT_READINESS.md)
