# CedarMatch v0.3 offline validation

The proposed v0.4 development set has passed the offline evidence and routing audit and is ready for review before paid evaluation. [Revised dataset and baseline](CEDARMATCH_V04_REVIEW.md)

The hybrid CedarMatch implementation checks the legal business name, registered address, registration number and required expiry date with the existing Python comparator. A verified name or address with unresolved equivalence can reach one structured semantic request, grouped with any other ambiguous field. Detected deterministic failures block that request. The model receives only the ambiguous field, merchant value, extracted document value and locally verified source excerpt. It returns an outcome, explanation and a failure reason for each mismatch. It cannot replace source values or citations. Unverified or unresolved fields yield a CedarMatch mismatch. CedarGuard and CedarLocate provide their own findings. The Verification Decision Engine applies the final policy.

## Approved prompt and request contract

The approved system prompt is versioned as `cedarmatch-semantic-v1.1` and sent verbatim to the Responses API. The live and evaluation paths both use the hybrid comparison and the same strict request and response schemas. The request contains one or more ambiguous fields. Each contains only the field identifier, merchant value, extracted document value and verified source excerpt. The response must contain exactly one outcome per requested field, a concise explanation, and either `confirmed discrepancy` or `insufficient evidence` for each mismatch. Matches carry a null failure reason.

Evaluation Lab records the full prompt, input structure and strict output schema under **Request and Response Traces**. The offline report freezes the contract and the 11 planned configurations. The original offline report and historical synthetic matrix remain available as earlier evidence. [Versioned v0.3 audit and approved request contract](../data/evaluations/cedarmatch-v03-prompt-v1.1-offline.json)

## Comparison results

The specified challenge panel contains 12 names and 12 addresses, with 12 matches and 12 mismatches. It combines genuine document-side values with authored merchant entries and fictional same-record excerpts. The audit verified the split, class balance, and disjoint company groups. It evaluated routing on the 18 comparison cases and reserved six holdout cases. This constructed panel measures specific edge cases. A run with zero observed false accepts would still provide limited evidence about production safety. [Dataset and per-case provenance](../data/evaluations/cedarmatch-ambiguous-v0.3.json)

| Check on the 18 comparison cases | Result |
|---|---|
| Original Python-only baseline | 9/18 correct (50%). It rejected all nine matches and all nine mismatches. |
| Candidate ambiguity if using only the supplied text | 18/18 ambiguous |
| Ambiguity with corroborated application evidence | 2/18 ambiguous, both expected mismatches |
| Evidence gate failures | 16/18, including all nine expected matches |
| Observed model leaderboard and holdout results | Pending evidence validation |
| API expenditure | US$0.00 of US$5.00 |

The evidence check examined the required full value and citation on the frozen source page. It failed for several image-only pages, several values that span lines in the text layer, and fictional excerpts without a source document and a grounded CedarLens handoff. CM3-N04 needs that handoff for its claimed alternate display form. CM3-N10 is a reserved case with the same provenance requirement. Accepting the answer-key excerpts alone would bypass the application's evidence gate. Running the grounded cases would test two expected mismatches and offer no evidence of recovered legitimate matches. A comparable paid sweep requires supported evidence for the challenge cases and a reviewed answer key tied to the real handoff. [Offline routes and failure reasons](../data/evaluations/cedarmatch-v03-prompt-v1.1-offline.json)

## Planned model comparison

Once the panel passes evidence validation, compare the 11 supported configurations using the same input contract and response schema. Rotate configuration order and interleave up to three cases at a time across 33 workers. The shared request-level retry policy applies. Use recorded token charges including cache discounts, show cached-input percentages, and keep missing usage explicit. Keep retries at the individual request level. The six holdout cases run after candidate selection.

Hybrid accuracy averages the fraction of expected matches accepted and expected mismatches rejected with equal weight. The hybrid denominator covers both deterministic and semantic paths. AI-only metrics cover cases sent to the model. Report false accepts, false rejects, accuracy by field, invocation rate, P50 and P90, known cost, retry and failure counts, and runtime. Use the shared 80% accuracy, 10% latency and 10% cost composite. Prefer a candidate with zero observed false accepts and meaningful match recovery when the data supports one. The offline audit provides no model recommendation.

Run the audit with the frozen Phase 1 snapshots present.

```sh
python -m kyb.cedarmatch_audit
```
