# CedarLocate final development evaluation

## Recommendation for integration

Use **gpt-6-luna** with **low** reasoning for address verification. It scored **78.00/100** and led the runner-up by **2.43 points**. A favorable reassessment of each potentially scoring inconclusive citation would put the best contender at **77.57** with the confirmed judgments fixed. No evidence decision needs human input to choose the development winner. [Sensitivity analysis](ranking-sensitivity.json)

This result covers 20 development cases and all 16 configurations, including all five Astra configurations. The six holdout cases are outside this evaluation. The regrade reused the golden manifest, model outputs, token receipts and rubric without additional paid calls.

## Ranked results

The two accuracy components have equal weight. The overall score uses 80% accuracy, 10% latency and 10% cost. Latency combines normalized P50 and P90 with weights of 75% and 25%. Costs come from the original measured usage and published rates.

| Rank | Model | Reasoning | Address discovery | High-quality evidence | Accuracy | Latency score | Cost score | Overall | P50 / P90 (s) | USD per case | Ambiguity correct | Forced branch | Terminal failures |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | gpt-6-luna | low | 80% (16/20) | 65% (13/20) | 72.5 | 100.00 | 100.00 | **78.00** | 5.43 / 6.81 | 0.01348 | 3/3 | 0 | 0 |
| 2 | gpt-6-luna | none | 80% (16/20) | 60% (12/20) | 70.0 | 97.52 | 98.21 | **75.57** | 6.20 / 9.59 | 0.01843 | 2/3 | 0 | 0 |
| 3 | gpt-6-luna | xhigh | 75% (15/20) | 60% (12/20) | 67.5 | 93.75 | 98.14 | **73.19** | 8.04 / 10.83 | 0.01861 | 3/3 | 0 | 0 |
| 4 | gpt-6.2-sol | low | 70% (14/20) | 60% (12/20) | 65.0 | 94.17 | 94.78 | **70.89** | 8.00 / 9.92 | 0.02793 | 2/3 | 1 | 0 |
| 5 | gpt-6-luna | high | 70% (14/20) | 55% (11/20) | 62.5 | 97.57 | 99.36 | **69.69** | 6.28 / 9.11 | 0.01524 | 2/3 | 0 | 0 |
| 6 | gpt-6-luna | medium | 70% (14/20) | 50% (10/20) | 60.0 | 98.79 | 99.54 | **67.83** | 5.73 / 8.49 | 0.01476 | 2/3 | 0 | 0 |
| 7 | gpt-6.2-sol | medium | 70% (14/20) | 55% (11/20) | 62.5 | 86.44 | 88.20 | **67.46** | 10.98 / 16.02 | 0.04611 | 0/3 | 3 | 0 |
| 8 | gpt-6.2-sol | xhigh | 75% (15/20) | 55% (11/20) | 65.0 | 53.28 | 61.58 | **63.49** | 25.12 / 36.13 | 0.11975 | 1/3 | 2 | 0 |
| 9 | gpt-6.2-sol | high | 75% (15/20) | 45% (9/20) | 60.0 | 73.61 | 74.29 | **62.79** | 16.13 / 25.27 | 0.08459 | 0/3 | 3 | 0 |
| 10 | gpt-6-luna | max | 70% (14/20) | 40% (8/20) | 55.0 | 78.33 | 93.63 | **61.20** | 13.02 / 27.33 | 0.03110 | 1/3 | 0 | 1 |
| 11 | gpt-6.2-sol | max | 80% (16/20) | 45% (9/20) | 62.5 | 0.00 | 44.07 | **54.41** | 47.51 / 69.88 | 0.16818 | 1/3 | 2 | 0 |
| 12 | gpt-6.2-astra | max | 65% (13/20) | 55% (11/20) | 60.0 | 43.85 | 0.00 | **52.38** | 28.74 / 43.65 | 0.29007 | 2/3 | 1 | 0 |
| 13 | gpt-6.2-astra | xhigh | 50% (10/20) | 45% (9/20) | 47.5 | 77.48 | 49.35 | **50.68** | 15.01 / 20.52 | 0.15357 | 2/3 | 1 | 0 |
| 14 | gpt-6.2-astra | medium | 45% (9/20) | 35% (7/20) | 40.0 | 88.37 | 77.13 | **48.55** | 10.57 / 13.01 | 0.07674 | 2/3 | 1 | 0 |
| 15 | gpt-6.2-astra | low | 40% (8/20) | 35% (7/20) | 37.5 | 92.57 | 81.62 | **47.42** | 8.61 / 11.23 | 0.06431 | 2/3 | 1 | 0 |
| 16 | gpt-6.2-astra | high | 40% (8/20) | 30% (6/20) | 35.0 | 84.95 | 61.21 | **42.62** | 11.09 / 19.32 | 0.12077 | 2/3 | 1 | 0 |

## Reliability and accuracy limits

- Luna low correctly abstained on all three real multi-branch merchants and all three fictional merchants. Across the sweep, 27/48 ambiguous inputs were handled correctly and 16 received a definitive branch despite insufficient input. A real branch with inadequate grounds for selecting it counts as an overclaim.
- All 48/48 fictional inputs were correctly rejected under the existing rule. The saved tool receipts did not attest 22 cited URLs across the sweep, including 2 for Luna low. The absence of citation provenance alone does not establish fabrication.
- 5 retries occurred. Luna max hit both output caps on Half Price Books. That result remains in both 20-case accuracy denominators. Luna low needed no retries and had no terminal failures.
- The exact grader penalized some matching physical locations when an answer included the US suffix or used a storefront qualifier in the merchant name. It also treats some differing address strings as conflicting even when the public sources identify the same place. The golden references were accurate, so the benchmark retains the existing rubric.

## Blinded evidence audit

237 groups across 159 URLs. Codex inspected public pages and applied deterministic URL attestation, street, postal-code and claim checks to 597 exact claims. There was no independent human adjudication. 456 claims supported the cited physical location, 23 did not support it, and 118 remained inconclusive across 71 groups. Source quality across claims was 572 high, 21 low, and 4 unknown. Quality and address support were judged independently.

The evaluation registry contains the exact blinded decisions. The integration registry adds 21 scoped operating-address bindings and 20 source rules. It carries no benchmark claim judgments and preserves manual review for unknown, conflicting or inconclusive evidence.

The genuinely ambiguous operating cases are Third Place Books, Books Kinokuniya, and Half Price Books. Each has multiple verified stores and the original input gives no branch. A live lookup needs a branch, locality or corroborating document. Inaccessible citations retain their conservative grading. [Third Place Books locations](https://thirdplacebooks.com/about-us) · [Kinokuniya locations](https://kinokuniya-usa.squarespace.com/stores-kinokuniya) · [Half Price Books store finder](https://www.hpb.com/stores)

## Integration artifacts

- [Routing configuration](routing-recommendation.json) and [runtime source registry](../../../cedarlocate_sources.json)
- [Full scored results](scored.json) and [per-configuration diagnostics](diagnostics.json)
- [Blinded source audit](source-audit.json), and [evaluation registry with exact judgments](registry-evaluation.json)
- [Saved API responses](../2026-12-07-development-v1-raw.json) and [compatibility checks](../2026-12-07-approved-compatibility-v1.json)

The existing scorer can reproduce this report offline with the saved responses and evaluation registry.

    python -m kyb.cedarlocate_eval score --raw kyb/data/evaluations/cedarlocate-v1/2026-12-07-development-v1-raw.json --registry kyb/data/evaluations/cedarlocate-v1/final/registry-evaluation.json --out runs/kyb-cedarlocate/cedarlocate-offline-reproduction.json
