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
| CedarGuard | GPT-6 Luna low | Existing demo route. Terra none leads the reconciled benchmark by 0.03 points over Sol medium, and the lead changes with missing-cost estimates. A valid LOW clears the visual check only. |
| CedarMatch | Python, then GPT-6 Luna low for eligible ambiguity | The v0.4 source and answer-key review is pending. Offline validation covered 18 cases, including 14 eligible for semantic comparison. Six holdouts are reserved. |
| CedarLocate | GPT-6 Luna low with hosted web search | Current demo route. The development run completed 320 results. Independent review is pending for 237 evidence groups. Holdout and final selection are pending. |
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

## Proposed live end-to-end smoke test

**Status: planned, zero new paid calls.** Freeze the commit, policy date, and model/effort settings before running. Save fresh receipts under `runs/kyb/`. Report expected and observed dispositions, any false approval, review or resubmission, branches actually reached, service failures, retries, and measured token and search charges. A run that skips lookup or matching does not establish those branches' live behavior.

| Pass | Cases | Purpose |
| --- | --- | --- |
| Scored workflow | CP-K102, K103, K104, K111, K121, K123, K126, K129 | Eight synthetic cases for matched and translated evidence, conflicting identifiers, expiry, corroborated and unavailable address fixtures, suspicious typography, and obscured issuer. Uses the integrated code and explicit synthetic address fixtures. |
| Hosted lookup smoke | CP-K121 and K122, with `--live-address` | Verify the real hosted-search path if the lookup gate is reached. These merchants are fictional. A missing or unsupported public result must not verify the application. Judge dispatch and safe disposition separately from fixture-based accuracy. |
| Semantic comparison smoke | One CP-K102 copy in the app with the submitted address changed to `Lantern Avenue 410, Portland, OR 97205` | Exercise the supported address reordering through CedarMatch. Check the request contains the grounded document excerpt, the outcome is consistent with the evidence, and CedarResolve runs locally. Capture the Risk Operations receipt. |

The first two passes are ready to run from the repository root after approval.

```sh
python -m kyb.evaluate --cases CP-K102 CP-K103 CP-K104 CP-K111 CP-K121 CP-K123 CP-K126 CP-K129
python -m kyb.evaluate --live-address --cases CP-K121 CP-K122
```

Expected cost is **USD 0.25–0.65** for 11 case executions, based on the saved Sol medium visual receipts, Luna costs and observed hosted-search usage. This is a planning estimate. Retries, image size and extra search items can raise it. Run once, retain the receipts, and investigate mismatches before proposing any repeat. The existing CLI is not a hard spend cap. No wider sweep or holdout is required to make the demo submission claim.
