# CedarMatch reserved holdout evidence audit

GPT-6 Luna Medium is the selected configuration pending holdout confirmation. The six original cases and their hash are unchanged. The audit checks their excerpts under the same grounding function used in the application and confirms that the prompt and schema match the completed development sweep.

| Cases | Evidence result |
|---|---|
| CM3-N03, CM3-N10, CM3-A09, CM3-A10, CM3-A12 | The reservation supplies authored excerpts without source documents or grounded CedarLens citations. |
| CM3-N11 | The pinned TEKenable certificate is present, but its cited page has no extractable text. The frozen evidence gate cannot ground the full legal name. |

**Zero of six cases passed the evidence gate.** No model requests ran. Holdout API expenditure was US$0.00. Model accuracy, false accepts, false rejections and latency are unmeasured. The offline Python string comparator scored 3/6 with three false rejections and zero false accepts. This baseline is a comparison of the frozen labels and strings. The fail-closed evidence gate cannot supply evidence of model performance.

Resume confirmation only when the original cases have verifiable source documents and page-bound reference handoffs. For the five fictional cases, locate the original supporting fixtures if they exist. If they do not, explicitly review any proposed addition of controlled source documents before running the reserved evaluation. For CM3-N11, review a text-bearing source artifact whose full field is demonstrably bound to the pinned certificate. Keep the labels, submitted values, implementation, prompt and scoring unchanged.

The development results remain valid for the small English-only, single-field panel with reference transcriptions. The reserved panel contains a bilingual fictional case. Since it could not be run, the results establish no bilingual holdout performance.

## Source follow-up and reproducibility

The current submission branch includes the 11-configuration development leaderboard and the provisional Luna Medium route. The failed evidence audit remains unchanged. The five fictional cases are CM3-N03, CM3-N10, CM3-A09, CM3-A10 and CM3-A12. The approved manifest and repository contain excerpts for those cases and no bound source artifacts. An independent reviewer should approve any replacement evidence before running the original cases. A newly authored case belongs in a versioned panel if it cannot reproduce the original source-side evidence exactly.

For CM3-N11, the local snapshot matched the frozen hash. Page 1 visibly shows the full UK legal name and company number 13489193. The saved page has an empty text layer, so the application evidence gate still blocks it. Companies House separately corroborates the same name and number on its current register. An independently checked same-page OCR or a verified text-bearing version of the original source would need a new evidence hash and review. Keep the submitted value, gold label and prompt unchanged. [Companies House register](https://find-and-update.company-information.service.gov.uk/company/13489193)

```sh
python -m kyb.cedarmatch_audit --holdout
python -m kyb.cedarmatch_audit --holdout --snapshot-dir path/to/frozen-source-snapshots
```

The first command works on a fresh checkout and reports any missing source. The second verifies each provided snapshot hash before testing the same grounding gate. [Archived machine-readable evidence audit](../data/evaluations/cedarmatch-v04/holdout-evidence-audit.json) · [Development results](CEDARMATCH_V04_RESULTS.md)

### Evidence preparation follow-up

Repository and saved-checkout searches found the five fictional values only as benchmark strings or prose. No source PDFs or page-bound handoffs were recovered. Those cases need original materials or separately reviewed, versioned replacement cases.

For CM3-N11, a candidate text layer was prepared from a visual transcription of the hash-verified certificate. Companies House independently lists the same name and company number. The candidate left the rendered page pixels unchanged and supplied the exact cited legal name to the application grounding function. The candidate reached the ambiguous comparison route offline. The original snapshot and frozen panel were left in place. The repository contains the preparation receipt and hashes. The filing image and derivative stay local under the source manifest’s redistribution policy. Independent human review of the candidate evidence is pending. [Candidate receipt](../data/evaluations/cedarmatch-v04/holdout-transcription-candidate.json) · [Companies House register](https://find-and-update.company-information.service.gov.uk/company/13489193)
