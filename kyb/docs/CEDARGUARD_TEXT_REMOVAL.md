# CedarGuard retrospective text-removal evaluation

**Recommendation.** Use **GPT-6.2 Sol high** as the lead candidate for reviewer-assisted text-removal detection. It verified **5/13 removals (38.5%)**, scored **64.23% evidence-balanced accuracy**, and led the evidence-based composite at **68.98/100**. The observed recall supports further investigation of text removal as a distinct reviewer signal. Eight of thirteen removals lacked a validated finding. That coverage provides insufficient evidence to narrow the product or change the automatic decision policy.

The cohort contains **all 13 development receipts labelled with text removal** and **all 50 unmanipulated development receipts**. The other 37 manipulated receipts are excluded from this analysis. All 20 holdout receipts stay outside it. This is a retrospective slice of the *Find it again!* receipt benchmark. It measures suspicious visual evidence on receipts. Business-registration performance, document authenticity and merchant fraud remain separate questions. [Publisher dataset and annotation guide](https://l3i-share.univ-lr.fr/2023Finditagain/) · [Benchmark paper](https://l3i.univ-larochelle.fr/app/uploads/sites/12/2024/05/ICDAR_2023_Find_it_again.pdf)

## Leaderboard

Broad is the existing **100-case manipulation evaluation**. Subset verdict is the saved **HIGH/LOW verdict** on the **63-case subset**, which can give credit for detecting another edit on a text-removal receipt. Evidence requires text loss or opaque masking of printed content in an author-annotated removal region. Every score is out of 100. A rank accompanies each score. The table is sorted by the evidence score.

| Model and reasoning | Broad accuracy | Broad score · rank | Subset verdict correct | Verdict score · rank | Evidence removal recall | Evidence specificity | Evidence false-positive rate | Evidence balanced accuracy | Evidence score · rank |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gpt-6.2-sol · high | 67% | 71.25 · 3 | 48/63 (76.2%) | 81.04 · 2 | 5/13 (38.5%) | 45/50 (90%) | 1/50 (2%) | 64.23% | 68.98 · 1 |
| gpt-6.1-terra · none | 67% | 73.25 · 1 | 54/63 (85.7%) | 83.33 · 1 | 3/13 (23.1%) | 47/50 (94%) | 2/50 (4%) | 58.54% | 66.47 · 2 |
| gpt-6.2-sol · low | 62% | 68.60 · 4 | 46/63 (73.0%) | 78.53 · 4 | 4/13 (30.8%) | 43/50 (86%) | 3/50 (6%) | 58.38% | 65.67 · 3 |
| gpt-6.2-sol · medium | 68% | 73.23 · 2 | 49/63 (77.8%) | 80.79 · 3 | 3/13 (23.1%) | 46/50 (92%) | 2/50 (4%) | 57.54% | 64.85 · 4 |
| gpt-6.2-astra · low | 58% | 62.29 · 8 | 41/63 (65.1%) | 69.11 · 5 | 3/13 (23.1%) | 44/50 (88%) | 1/50 (2%) | 55.54% | 60.25 · 5 |
| gpt-6.1-terra · high | 59% | 65.88 · 5 | 50/63 (79.4%) | 65.49 · 8 | 1/13 (7.7%) | 48/50 (96%) | 1/50 (2%) | 51.85% | 60.14 · 6 |
| gpt-6.2-astra · medium | 56% | 60.05 · 10 | 41/63 (65.1%) | 68.34 · 6 | 3/13 (23.1%) | 44/50 (88%) | 1/50 (2%) | 55.54% | 59.48 · 7 |
| gpt-6.2-astra · high | 55% | 57.57 · 14 | 38/63 (60.3%) | 64.12 · 11 | 3/13 (23.1%) | 45/50 (90%) | 0/50 (0%) | 56.54% | 58.46 · 8 |
| gpt-6.1-terra · low | 55% | 63.50 · 7 | 48/63 (76.2%) | 64.70 · 9 | 0/13 (0.0%) | 48/50 (96%) | 2/50 (4%) | 48.00% | 57.87 · 9 |
| gpt-6.1-terra · medium | 56% | 63.94 · 6 | 50/63 (79.4%) | 65.93 · 7 | 0/13 (0.0%) | 48/50 (96%) | 1/50 (2%) | 48.00% | 57.50 · 10 |
| gpt-6-luna · none | 52% | 61.60 · 9 | 45/63 (71.4%) | 60.55 · 12 | 0/13 (0.0%) | 46/50 (92%) | 3/50 (6%) | 46.00% | 56.80 · 11 |
| gpt-6-luna · low | 48% | 58.22 · 11 | 43/63 (68.3%) | 58.71 · 14 | 0/13 (0.0%) | 45/50 (90%) | 5/50 (10%) | 45.00% | 55.76 · 12 |
| gpt-6-luna · medium | 48% | 58.10 · 12 | 44/63 (69.8%) | 59.30 · 13 | 0/13 (0.0%) | 44/50 (88%) | 4/50 (8%) | 44.00% | 54.75 · 13 |
| gpt-6-luna · high | 44% | 54.75 · 15 | 38/63 (60.3%) | 52.00 · 15 | 0/13 (0.0%) | 44/50 (88%) | 5/50 (10%) | 44.00% | 54.52 · 14 |
| gpt-6.2-astra · xhigh | 58% | 58.04 · 13 | 41/63 (65.1%) | 64.49 · 10 | 2/13 (15.4%) | 46/50 (92%) | 0/50 (0%) | 53.69% | 54.15 · 15 |
| gpt-6.2-astra · max | 48% | 38.40 · 16 | 37/63 (58.7%) | 47.82 · 16 | 3/13 (23.1%) | 40/50 (80%) | 0/50 (0%) | 51.54% | 41.23 · 16 |

## What the recorded findings show

- **Verdict-only leader:** GPT-6.1 Terra none caught 9/13 text-removal receipts with any high-risk finding and cleared 45/50 unmanipulated receipts. It scored 54/63 (85.7%) and 83.33 overall. The evidence review credited just 3/13 removals. Its subset P50/P90 was 1.87/2.82 seconds and the cost was $0.00224 per receipt.
- **Evidence leader:** GPT-6.2 Sol high issued HIGH on 11/13 positives, and 5 of those findings identified removal. On unmanipulated receipts its saved verdict cleared 37/50 and raised 13 high-risk flags. Reading those findings for removal specifically gives 45/50 retrospective clearances, one false removal claim and four unresolved masks. That 90% figure depends on the narrower offline interpretation. The original verdict specificity was 74%. Subset P50/P90 was 5.80/9.52 seconds and the cost was $0.00706 per receipt.
- **Astra:** Its best evidence composite was low reasoning at 60.25, with 3/13 removals, 44/50 removal-specific clearances, one false removal claim and five unresolved negatives. Higher reasoning did not increase credited recall beyond 3/13 on this slice.
- **Where credit changed:** On `CG-3506195026FA`, all 16 models flagged the receipt. Five localized the missing item rows. The other eleven described the separately annotated amount edits. On `CG-3951C94091BC`, models localized replaced registration and address text in a region carrying multiple edit labels. Naming replacement alone earned no credit for the distinct removal mechanism. On `CG-FE596651569E`, several explanations localized a blank footer patch while leaving the existence of underlying text unresolved. Across the cohort, six positive receipts had an evidence-validated finding from at least one configuration and seven had none. [Region adjudications](../data/evaluations/cedarguard-text-removal/evidence-review.json)

## Overlapping labels

Nine of thirteen positives carry at least one additional manipulation label. Within-document copy-paste overlaps seven receipts, other edit two, freehand pixel modification one, font imitation one, and cross-document copy-paste one. A receipt can count in several categories. Five of the positive receipts have at least one individual region carrying both a text-removal label and another edit label.

| Receipt ID | Other author labels |
| --- | --- |
| CG-01D8D9967ACB | within-document copy-paste |
| CG-0313D5407C8C | other edit, within-document copy-paste |
| CG-071EDEB34B1F | Text removal only |
| CG-09EF6BB2D1DF | freehand pixel modification, within-document copy-paste |
| CG-0FF66E69E563 | Text removal only |
| CG-1678F153F50B | within-document copy-paste |
| CG-3506195026FA | font imitation |
| CG-38FC5CEC65EC | within-document copy-paste |
| CG-3951C94091BC | cross-document copy-paste, other edit |
| CG-6C283781C7DF | within-document copy-paste |
| CG-C855AE264EB0 | Text removal only |
| CG-EA1C2E08F566 | within-document copy-paste |
| CG-FE596651569E | Text removal only |

## Grading and scoring

I reviewed the saved explanations and individual findings for 100 HIGH outputs on the positive cohort and 176 HIGH outputs on unmanipulated receipts. The review opened the frozen receipt images alongside the publisher’s original-pixel annotation rectangles. The machine-readable evidence review records the matched finding number and rectangle ID for credited detections. It is a single-analyst review. The fixed publisher annotations establish the benchmark labels, with no independent second interpretation of the model explanations.

- **Positive verdict:** HIGH counts on an annotated text-removal receipt. LOW, inconclusive, and service failures do not earn detection credit.
- **Positive evidence:** HIGH needs at least one finding that describes apparently missing text or a localized opaque mask interrupting identifiable printed content. Its reported feature must overlap the correct author removal rectangle. A suspicious blank patch with uncertain prior content, a math discrepancy alone, or a pasted/replacement glyph alone does not earn credit. The co-labels can make the removal mechanism harder to distinguish.
- **Negative verdict:** LOW clears an unmanipulated receipt. HIGH is a review flag. The publisher labels 35 of these 50 negatives as legitimately annotated, including handwritten or digital additions.
- **Negative evidence:** LOW and HIGH for an unrelated edit count as no removal alert in the retrospective interpretation. Suspected removal of identifiable printed content on a publisher-labelled negative counts as a false removal claim. Unknown masks, inconclusive responses, and service failures receive no clearance credit and remain separately reported. Specificity is verified clearances divided by 50. The false-positive rate is false removal claims divided by 50. Their sum can be below 100% because unresolved outcomes stay in the denominator.
- **Ranking:** Both subset leaderboards use equal weight for recall and specificity inside the accuracy component. Overall weights are accuracy 80%, latency 10%, and cost 10%. Normalize P50 and P90 latency across the compared models, then combine them at 75% and 25%. Normalize average per-case cost separately. Subset latency includes the original observed retries. Charges reuse saved usage and prior reconciliation estimates for the retained cases. Both subset leaders held across all 32 tested cost scenarios.
- **Comparability:** The legacy run scheduled three receipts across 33 workers. The Astra-only run scheduled one receipt across five workers. The combined latency comparisons are directional. The ranking reuses measured timings from those settings and neither a new request nor a new latency measurement.

## Product decision and handoff

Keep the current scope and routing for now. A text-removal-specific flag is worth evaluating as a reviewer aid with a visible evidence location and an explicit inconclusive outcome. A product scope change would need separately approved validation on representative business-registration documents, with confirmed removals, benign annotations and unrelated edits as controls. The current cohort gives no estimate of how often a narrower policy would miss the 37 excluded manipulation cases. The prompt, dataset, image preparation and application decision policy were outside this retrospective change.

- [Machine-readable leaderboard, scope and source hashes](../data/evaluations/cedarguard-text-removal/results.json)
- [Case scores for all 1,008 retained model–receipt pairs](../data/evaluations/cedarguard-text-removal/case-scores.csv)
- [Region coordinates, finding IDs and review notes](../data/evaluations/cedarguard-text-removal/evidence-review.json)
- [Reproduction code](../cedarguard_retrospective.py)

The artifacts reuse the completed runs. The retrospective made zero paid API calls.
