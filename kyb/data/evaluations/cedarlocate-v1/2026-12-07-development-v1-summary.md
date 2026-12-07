# CedarLocate development evaluation

## Coverage and expenditure

- 20 development cases across 16 compatible configurations. 320 results with 325 API attempts and 5 retries.
- Estimated development charges USD 25.272462 across 773 web-search calls and model tokens. Search accounted for USD 7.730000 and model tokens for USD 17.542462.
- Estimated compatibility charges USD 0.637690 across 16 attempts and 24 web-search calls. Combined estimated charges USD 25.910152.
- Unpriced attempts 0 in development and 0 in compatibility. Totals use recorded usage and published rates.
- Requests set a 5-call processing limit. The receipts also expose 29 extra unfinished search items. The estimate conservatively includes all reported search items. The provider invoice has not been reconciled.
- Terminal outcomes gradable 319, incomplete_response 1.
- No holdout cases were sent.

## Measured components before independent evidence review

Pending evidence contributes no high-quality credit until validated. Row order follows the benchmark configuration list. No final leaderboard or recommendation is produced while review is pending.

| Model | Reasoning | Address discovery | High-quality evidence credited so far | Combined accuracy so far | P50 (s) | P90 (s) | Estimated cost per case (US$) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| gpt-6-luna | none | 80% (16/20) | 25% (5/20) | 52.5% | 6.20 | 9.59 | 0.018428 |
| gpt-6-luna | low | 80% (16/20) | 30% (6/20) | 55.0% | 5.43 | 6.81 | 0.013478 |
| gpt-6-luna | medium | 70% (14/20) | 25% (5/20) | 47.5% | 5.73 | 8.49 | 0.014764 |
| gpt-6-luna | high | 70% (14/20) | 25% (5/20) | 47.5% | 6.28 | 9.11 | 0.015236 |
| gpt-6-luna | xhigh | 75% (15/20) | 30% (6/20) | 52.5% | 8.04 | 10.83 | 0.018612 |
| gpt-6-luna | max | 70% (14/20) | 20% (4/20) | 45.0% | 13.02 | 27.33 | 0.031099 |
| gpt-6.2-sol | low | 70% (14/20) | 30% (6/20) | 50.0% | 8.00 | 9.92 | 0.027928 |
| gpt-6.2-sol | medium | 70% (14/20) | 15% (3/20) | 42.5% | 10.98 | 16.02 | 0.046105 |
| gpt-6.2-sol | high | 75% (15/20) | 15% (3/20) | 45.0% | 16.13 | 25.27 | 0.084587 |
| gpt-6.2-sol | xhigh | 75% (15/20) | 25% (5/20) | 50.0% | 25.12 | 36.13 | 0.119750 |
| gpt-6.2-sol | max | 80% (16/20) | 20% (4/20) | 50.0% | 47.51 | 69.88 | 0.168179 |
| gpt-6.2-astra | low | 40% (8/20) | 25% (5/20) | 32.5% | 8.61 | 11.23 | 0.064315 |
| gpt-6.2-astra | medium | 45% (9/20) | 25% (5/20) | 35.0% | 10.57 | 13.01 | 0.076740 |
| gpt-6.2-astra | high | 40% (8/20) | 25% (5/20) | 32.5% | 11.09 | 19.32 | 0.120767 |
| gpt-6.2-astra | xhigh | 50% (10/20) | 25% (5/20) | 37.5% | 15.01 | 20.52 | 0.153565 |
| gpt-6.2-astra | max | 65% (13/20) | 25% (5/20) | 45.0% | 28.74 | 43.65 | 0.290068 |

## Blinded evidence review

237 groups across 92 hosts and 17 cases. 172 groups contain an unknown source (120 distinct URLs) and 237 contain inconclusive support. A group may count in both categories.
The [review index](2026-12-07-development-v1-evidence-index.md) lists every group. The [grouped evidence](2026-12-07-development-v1-evidence-groups.json) combines merchant, address and URL records while preserving distinct excerpts and each review key. The [exact review queue](2026-12-07-development-v1-evidence-review.json) uses those keys for regrading. Both omit model identities.
