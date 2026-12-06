# CedarGuard failure analysis

6 December 2026 · Development panel · For review

## Executive summary

**The highest manipulation recall was 60%.** GPT-6.2 Sol high detected 30 of 50 manipulated receipts, missed 20 and falsely flagged 13 of 50 unmanipulated receipts. Sol medium detected one fewer manipulation and produced two fewer false alarms, yielding the highest balanced accuracy (68%). Seventeen manipulated receipts received LOW across all 11 configurations. All 1,100 requests ultimately produced valid verdicts.

Subtle, internally plausible edits were the hardest to detect. Within-document copy-paste was the largest source of misses. Legitimate digital markup was associated with more false alarms. The receipt-level grader also credited a HIGH verdict that cited an apparent discrepancy absent from the image and missed the actual edit. Prioritize deterministic reconciliation and independent verification for factual checks, then measure whether CedarGuard's localized visual evidence improves review outcomes.

## Results across configurations

The primary cohort is the later single-run 33-worker artifact. All configurations saw the same 50 manipulated and 50 unmanipulated development receipts. The earlier merged retest is used only to check stability. Reserved holdout cases and Astra runs were excluded. A false negative is a LOW on a manipulated receipt. A false positive is a HIGH on an unmanipulated receipt. Abstentions are reported separately and remain in recall and balanced-accuracy denominators. Balanced accuracy averages correct HIGH and correct LOW rates.

| Configuration | True HIGH | False LOW | False HIGH | True LOW | Abstain M / U | Manipulation recall | Balanced accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|
| GPT-6 Luna none | 9 | 41 | 6 | 43 | 0 / 1 | 18% | 52% |
| GPT-6 Luna low | 7 | 43 | 9 | 41 | 0 / 0 | 14% | 48% |
| GPT-6 Luna medium | 6 | 44 | 7 | 42 | 0 / 1 | 12% | 48% |
| GPT-6 Luna high | 7 | 43 | 12 | 37 | 0 / 1 | 14% | 44% |
| GPT-6.1 Terra none | 22 | 28 | 5 | 45 | 0 / 0 | 44% | 67% |
| GPT-6.1 Terra low | 10 | 40 | 5 | 45 | 0 / 0 | 20% | 55% |
| GPT-6.1 Terra medium | 9 | 40 | 3 | 47 | 1 / 0 | 18% | 56% |
| GPT-6.1 Terra high | 12 | 37 | 3 | 47 | 1 / 0 | 24% | 59% |
| GPT-6.2 Sol low | 26 | 24 | 14 | 36 | 0 / 0 | 52% | 62% |
| GPT-6.2 Sol medium | 29 | 21 | 11 | 39 | 0 / 0 | 58% | 68% |
| GPT-6.2 Sol high | 30 | 20 | 13 | 37 | 0 / 0 | 60% | 67% |
| **All configuration–receipt decisions** | **167** | **381** | **88** | **459** | **2 / 3** | **30.4%** | **56.9%** |

Three connection errors and one timeout recovered after a single technical retry each. The timeout case, CG-6617E774D896, returned HIGH on retry. There were zero terminal timeouts, refusals, invalid outputs, token-cap failures or missing verdicts. Terra medium and high abstained on manipulated CG-01D8D9967ACB, where Sol identified a missing leading digit in three totals. Luna's three abstentions occurred on two unmanipulated receipts. The [case matrix](cedarguard-case-matrix.md) identifies every false negative, false positive and abstention.

## Detection by manipulation type

Cells count HIGH verdicts. Divide each count by the number of receipts in that row for configuration-level recall. Publisher methods overlap. These are receipt-level detections and can include findings about unrelated regions. Pooled rates describe repeated decisions on the same panel.

| Publisher method | Receipts | Luna none / low / med / high | Terra none / low / med / high | Sol low / med / high | Pooled HIGH |
|---|---:|---|---|---|---:|
| Within-document copy-paste | 36 | 5 / 4 / 3 / 4 | 14 / 5 / 4 / 7 | 18 / 20 / 21 | 105/396 (27%) |
| Text removal | 13 | 2 / 2 / 2 / 1 | 9 / 3 / 3 / 3 | 10 / 10 / 11 | 56/143 (39%) |
| Freehand pixel modification | 8 | 2 / 2 / 1 / 2 | 3 / 1 / 2 / 2 | 4 / 5 / 5 | 29/88 (33%) |
| Font imitation | 4 | 2 / 2 / 2 / 2 | 3 / 3 / 3 / 3 | 3 / 3 / 3 | 29/44 (66%) |
| Cross-document copy-paste | 2 | 1 / 0 / 0 / 0 | 1 / 1 / 1 / 1 | 1 / 1 / 1 | 8/22 (36%) |
| Other edit | 3 | 0 / 0 / 0 / 0 | 2 / 1 / 1 / 2 | 2 / 2 / 2 | 12/33 (36%) |

Within-document copy-paste had the lowest pooled recall and accounted for 289 of 381 false LOW decisions (76%, with overlap). Thirteen of the 36 receipts with this label went undetected across all configurations, including 11 of 25 tagged solely with that method. Sol high missed 15 of 36, compared with 2 of 13 tagged for text removal. Font imitation appeared easier on four examples. Cross-document copy-paste and other edits also have too few examples for a stable ranking.

## Significant failure patterns

- **Shared blind spots.** Seventeen manipulated receipts were missed by every configuration and four were caught by every configuration. An any-HIGH rule would flag 33/50 manipulated and 23/50 unmanipulated receipts. On **CG-149F9BF6E643**, the publisher marked two copied date digits and a donor region on the same receipt. The digits blend with faded print and form a plausible date. Sol discussed benign handwritten tax markup and overlooked the date. On **CG-071EDEB34B1F**, a marked removal leaves a gap near the header and invoice details in both the PNG and prepared JPEG. The gap resembles a blank or faded area. Sol dismissed the fading and cited intact invoice fields. On **CG-0313D5407C8C**, the marked totals/footer block has internally coherent values and layout. The image offers little basis to establish the original fields. On **CG-03F356C5D5FF**, all configurations missed an address edit. Sol's explanation focused on amounts, invoice number and date.
- **Reasoning helps selectively.** Sol low→high gained four HIGH verdicts on manipulated receipts and lost zero. On **CG-403643A1B292**, medium and high localized the change amount, which was nonzero despite exact cash payment. On **CG-8C7C6E6667EE**, both used the printed tax rate to expose a repeated extra leading digit despite several monetary fields agreeing. On **CG-EBE9D66E34D6**, both localized a heavier month digit by comparing it with the 8 in the year. On **CG-1678F153F50B**, high alone earned a hit by citing a total of $9.60. The image shows $8.60, which agrees with the items, net total and cash. The marked edit is in the date line. Terra none→high gained zero detections and lost ten, including one abstention. Luna none→high gained two detections, lost four and increased false positives from six to twelve. In the earlier merged retest, Sol medium and high tied at 30/50, and seven Sol-high verdicts on clean receipts differed across artifacts. The differences between nearby reasoning levels warrant replication.
- **Legitimate marks were often interpreted as material edits.** Receipts with digital markup drew 57 HIGHs in 209 unmanipulated decisions (27%), compared with 31 in 341 without digital markup (9%). Handwritten-only receipts drew 21/176 (12%) and unmarked receipts 10/165 (6%). **CG-5B29CF19E8B2** drew HIGH from all 11. Two sharply bounded white patches interrupt item rows, and the publisher labels the receipt clean with digital annotation. **CG-1B121AE33B80** drew HIGH from 10/11. Sol localized masking-like patches in the header and item row and acknowledged that the underlying content was unknown. Such visible features can justify review while leaving their purpose and effect uncertain.
- **Conspicuous edits can be localized from pixels.** All 11 caught **CG-AC54E471B0A6**, where darker, smoother year digits appear in a pale gap in otherwise grainy date printing. All 11 also caught **CG-B6D71B60AB3A**, where a handwritten-looking digit changes the apparent total and conflicts with the printed card payment.

## Root causes and strength of evidence

| Factor | Evidence-backed finding | Hypothesis or limit |
|---|---|---|
| Model capability and inspection behavior | The same prompt and image preparation produced different outcomes. The median largest publisher-marked edit rectangle covered 0.058% of the page for the 17 universally missed receipts, 0.093% for the 29 detected by some configurations, and 0.140% for the four detected by all. Crop review shows that several all-LOW cases had subtle local edits while explanations emphasized global legibility or unrelated fields. | Region area is a rough proxy for salience. These are inspection limitations under the tested contract. Intrinsic model limits and the relative effects of prompt and crops need ablation. |
| Prompt and scoring | The logged v1 prompt names typography, spacing, alignment and overlays and asks for evidence with suspicious findings. It requires no systematic field sweep, within-line comparison, arithmetic check or image coordinates. The grader compares risk labels, so unsupported or unrelated findings can receive credit. | A more specific procedure may improve coverage or induce speculative flags. Evidence localization and precision need their own measures. |
| Image preparation | Intake applies EXIF orientation, converts to RGB, caps the longest side at 2,200 pixels and encodes JPEG at quality 91. CedarGuard receives the one page at high detail. All 100 snapshot hashes were verified and recreated JPEG dimensions and byte lengths matched all request descriptors. Nine manipulated receipts were resized and drew 26/99 HIGHs (26%). The other 41 drew 141/451 (31%). Twelve of the 17 universal misses kept their original dimensions. **CG-428427F15A14** shrank from 1654×2339 to 1556×2200. Its marked date edits are roughly 8–13 pixels wide and difficult to distinguish even in the source crop. The conspicuous digit on resized CG-B6D71B60AB3A survived preparation. | JPEG can degrade weak texture and edges on all inputs. The observational resize split and paired crops cannot isolate compression, resizing or provider-side scaling as causes of verdict changes. |
| Dataset and target | The benchmark uses independently annotated edits made to real scans. The development sample is balanced and enriched for legitimate markup. Apparent masking on some clean examples exposes ambiguity between visual evidence and the publisher's label. | The example review established no confirmed labeling error. The existing artifacts supplied one image per case, edited boxes and some same-image donor boxes. No verified pre-edit counterpart was available locally for the worked examples. Exact original values and the origin of masking remain unverified. Benchmark results have limited transfer to KYB documents and real fraud prevalence. |
| Architecture | The request supplies page pixels and page numbering. A plausible date, identity, amount or coherently edited block can satisfy internal checks without establishing the underlying facts. | Issuer or transaction data can resolve some ambiguities. A blinded review with matched originals and independent records is needed to estimate the fraction with sufficient page-only evidence. |

## Prioritized improvements

| Priority | Proposal and failure addressed | Expected impact, complexity and trade-offs |
|---|---|---|
| 1 | **Build a deterministic baseline.** Check quantity × price, subtotal, discounts, tax, rounding, net total, tender and change. Add date and identifier format checks and duplicate detection where submission history exists. Record each discrepancy and source field. | High potential for arithmetic cases such as CG-403643A1B292 and CG-8C7C6E6667EE. Medium complexity due to OCR confidence, tenders, locale and rounding. Coherent replacements can pass. Treat ambiguous inputs as unknown. |
| 2 | **Define a hybrid review policy.** Route rule contradictions, localized visual findings, source conflicts and inconclusive critical fields to review. Show the evidence crop, reconciled values and verification status. Distinguish visible masking from evidence that material content changed. | Reduces the consequences of unsupported HIGHs and overconfident LOWs. Medium complexity. Review capacity and turnaround are real costs, and a reviewer may need another source. |
| 3 | **Trial a field-by-field prompt.** Cover merchant details, date/ID, line items, tax and payment fields. Compare nearby glyphs, alignment and texture, require a visible anchor for material findings, and allow field-specific uncertainty. | Low-to-medium complexity. Targets missed date and address edits, removal mistaken for wear and markup confusion. Added instructions can raise latency and speculative flags. Measure localized recall and false referrals together. |
| 4 | **Trial lossless and targeted image input.** Compare current JPEG with full-page PNG and full page plus native-resolution OCR-guided crops. Retain original coordinates and explore copy-move matching to nominate regions. | Medium complexity and plausible gains on small edits such as CG-428427F15A14. Adds payload, tokens and latency. Crops can lose context and repeated legitimate glyphs can trigger matching. |
| 5 | **Verify critical facts independently.** Use authoritative registries for KYB and available issuer, POS, payment or e-invoice records for receipt fields. Track coverage and an explicit inconclusive outcome. | Strongest potential for plausible date changes or coherent blocks such as CG-149F9BF6E643 and CG-0313D5407C8C. High integration complexity. Access, source reliability and record linkage limit coverage. A discrepancy can reflect stale data or linkage errors. |

**Incremental value.** The arithmetic examples make a strong case for rules. CG-AC54E471B0A6 and CG-EBE9D66E34D6 illustrate potential AI value beyond arithmetic and format checks through localized typography evidence. The artifacts do not establish a net gain over a deterministic baseline that includes image checks and independent verification. Test CedarGuard as a review aid and measure the value of additional supported findings against additional false referrals. The observed miss rates make standalone clearance from a visual LOW unsuitable.

## Follow-up experiments for approval

1. **Audit evidence and labels.** Have two reviewers independently inspect development pages blind to labels, then review marked boxes and any verified pre-edit or issuer records available later. Record whether the edit is discernible from the full image, only from a targeted crop, or requires independent evidence. Adjudicate ambiguous masking separately. Score HIGH outputs for evidence validity, correct field or region and unrelated signals alongside receipt-level accuracy.
2. **Run paired prompt and image ablations.** After approval, compare the current prompt with the field-sweep prompt at fixed image input. Then compare baseline JPEG, lossless full page and page-plus-crops at fixed prompt. Keep publisher boxes out of crop selection. Repeat a predeclared subset for verdict stability and compare recall at similar false-positive rates, including abstention, usable output, latency and cost.
3. **Measure lift at a fixed review budget.** Compare rules alone, rules plus available independent verification, and each baseline with AI evidence added. Measure additional correctly localized edits among cases the baseline cleared, additional false referrals, confirmed facts and reviewer minutes. Use paired receipt-level intervals. Predeclare criteria and freeze the candidate before authorized confirmation. Preserve the reserved holdout for confirmation and use separate production-like KYB data to assess transfer.

## Audit trail

Primary artifact **runs/kyb-phase2/cedarguard-33-workers-20261206T123258Z.json**, SHA-256 **757fea2ff415a5e2743fc16ba65f8e44f6f52ac487a5faa54f926d4cd975303c**. Its report-level status is partial and all 1,100 development results are present. Stability reference **runs/kyb-phase2/cedarguard-find-it-again-v1-retest.json**. Dataset evidence came from **kyb/data/phase2/manifest.json**, frozen development PNGs, and train/validation annotations from the existing **cedar-guard-findit2.zip**. Code references are **kyb/phase2_eval.py**, **kyb/agents.py**, and **kyb/core.py**. The visual case review used publisher-guided crops and provides illustrative evidence.
