# KYB submission build

Run from the repository root with Python 3.11 and the dependencies in `kyb/requirements.txt`.

```sh
python -m pip install -r kyb/requirements.txt
python -m unittest discover -s kyb/tests -v
python -m streamlit run kyb/app.py
```

The manual walkthrough, historical reports, and Evaluation Lab open without an API key. After AI submissions and the Lab's Run a test action make live requests when a key is configured. Use only fictional demo documents.

## Configured routes and evidence

| Stage | App default | Selection evidence |
| --- | --- | --- |
| CedarLens | GPT-6.2 Sol medium | Selected from the serial benchmark and Astra extension. The combined composite is 85.56. The same configuration answered all three holdout documents, scoring 10/10 extraction, 11/12 classification and 1/2 translation. |
| CedarGuard | GPT-6.2 Sol medium | Selected for broad manipulation review. HIGH and inconclusive findings go to manual review. Terra none leads the broad composite by 0.03 points. Sol high led the retrospective removal evidence slice. |
| CedarMatch | Python, then GPT-6 Luna medium for eligible ambiguity | 18/18 development cases versus 11/18 with Python alone. Seven legitimate matches recovered and zero observed false accepts. The reserved holdout is blocked on source evidence (0/6 passed grounding). |
| CedarLocate | GPT-6 Luna low with hosted web search | Approved at 78.00/100 across all 16 configurations. The automated review covered 237 blinded evidence groups. Six reserved cases were never run. [Final CedarLocate evaluation](CEDARLOCATE.md) |
| CedarResolve | Local policy | Applies eligibility, evidence grounding, identity binding, field agreement and expiry checks. Payments are simulated. |

The Lab recomputes comparable development ranks from the named reconciled reports and uses 80% accuracy, 10% latency and 10% cost. Latency weights normalized median and 90th-percentile times 75/25. The baseline and Astra cohorts used different worker counts. Holdouts, retries, and terminal failures are visible separately. Receipt-backed charges and estimates for missing usage have separate labels.

The bundled receipts preserve case evidence and the archived request data needed by the UI. Opaque encrypted reasoning is redacted from the two CedarLens receipt copies. The original report digests remain recorded in the source metadata. The app and offline regression suite need no files from the source worktrees. The large publisher snapshots used for historical benchmark replay remain outside Git. Their manifest hashes, provenance, and preparation notes are under [CedarLens sources](../data/phase1/README.md) and [CedarGuard sources](../data/phase2/README.md).

### Spanish reference review

The six original BORME notices were checked against the frozen v1 headings and the expanded draft v2 panel. All 29 Spanish v2 passages matched the cited pages. The visible notice heading is below the Gazette masthead. The masthead and its translation are separate from the ranked heading target. The frozen benchmark labels and scores are preserved. These checks did not find a material reason to reverse the Sol medium selection.

An independent bilingual reviewer should confirm accepted legal equivalents and the grading boundary for the following cases before the submission makes stronger translation claims.

- **4166, 5288, 5925** – Confirm “conversion” or “change of legal form” for *transformación*. Confirm rendering of the two corporate forms, and keep a changed legal denomination distinct from an informal trade name. In 5288, retain the full voting-eligibility and prior-filing exception. In 5925, distinguish creditors' claims from guarantees and retain the employee-report exception.
- **2829, 5015** – Confirm whether “notices of shareholders’ meetings” and “general meeting notices” are both accepted. Preserve first and second calls, quorum, statutory qualifiers, and the conditional audit/management reports. Do not label the masked meeting venue in 5015 as available evidence.
- **3764** – Confirm “mergers and mergers by absorption” as the holdout heading equivalent. Preserve the legal distinctions between dissolution without liquidation, transfer of the estate as a whole, and direct ownership. Keep the source’s audit exemption and unchanged articles qualifiers in the expanded panel.

[Versioned source passages and reference labels](../data/phase1/translation_targets_v2.json) · [Frozen v1 headings and publisher URLs](../data/phase1/manifest.json)

## Final live end-to-end smoke test

Run the approved 11-case panel using:

```sh
python -m kyb.submission_smoke --output-dir runs/kyb-submission-live
```

The runner verifies the effective model and reasoning routes before dispatch and shares a USD 0.65 limit across the three panels. Reservations cover the output cap, a conservative input allowance and hosted-search usage. Usage receipts and a separate reserve for unpriced attempts drive the limit. Do not reuse the output directory or repeat a paid run without authorization.

| Pass | Cases | Purpose |
| --- | --- | --- |
| Scored workflow | CP-K102, K103, K104, K111, K121, K123, K126, K129 | Eight golden synthetic cases, with explicit address fixtures. |
| Hosted lookup | CP-K121, K122 | Verify dispatch if the live eligibility gate is reached. The fictional merchants should never be automatically verified on missing or unsupported public evidence. |
| Semantic comparison | CP-K102 with the submitted address reordered to `Lantern Avenue 410, Portland, OR 97205` | Verify that a grounded ambiguity invokes CedarMatch and CedarResolve runs locally. |

Final receipts are reported separately from historical results. Accuracy uses the eight scored cases. The hosted and semantic panels report route coverage and safe dispositions separately.

### Recorded outcomes

The 7 December 2026 SGT smoke used policy **US-KYB-2.1** and the selected routes. It completed all 11 case executions with **23 priced requests**, **USD 0.24396** in usage-based charges, and **zero retries, service failures or unpriced requests**. Median case latency across the three panels was **9.77 s**. All 11 cases ended in manual review.

| Panel | Result | Median latency | Recorded cost |
| --- | --- | ---: | ---: |
| Eight scored cases | **4/8 exact dispositions (50%)**, zero false approvals. Three expected approvals and one expected resubmission went to manual review. | 9.747 s | USD 0.194012 |
| Two hosted-search cases | Both stopped at document eligibility. No web-search request was sent. | 9.677 s | USD 0.037629 |
| One semantic case | Luna medium matched the reordered address. CedarResolve sent the case to review because document eligibility remained uncorroborated. | 12.094 s | USD 0.012321 |

CedarLens returned unknown issuing jurisdiction or document-purpose uncertainty on several fictional specimens, including the two lookup candidates. The fictional issuer captions did not explicitly establish jurisdiction. CedarGuard flagged isolated typography in the benign Spanish sample, and it correctly sent the altered registration example to review under the new policy. The demo copy reflects the observed review behavior. The evidence gates remain in place. A new paid run with appropriately sourced specimens would be needed to validate an automatic-approval path and hosted-search dispatch end to end. Hosted search request and policy behavior remain covered offline and in the finalized independent development benchmark.

[Scored receipts](../data/evaluations/submission-smoke/scored.json) · [Hosted receipts](../data/evaluations/submission-smoke/hosted.json) · [Semantic receipt](../data/evaluations/submission-smoke/semantic.json)
