# CedarMatch reserved holdout evidence audit

GPT-6 Luna Medium is the selected configuration pending holdout confirmation. The six original cases and their hash are unchanged. The audit checks their excerpts under the same grounding function used in the application and confirms that the prompt and schema match the completed development sweep.

| Cases | Evidence result |
|---|---|
| CM3-N03, CM3-N10, CM3-A09, CM3-A10, CM3-A12 | The reservation supplies authored excerpts without source documents or grounded CedarLens citations. |
| CM3-N11 | The pinned TEKenable certificate is present, but its cited page has no extractable text. The frozen evidence gate cannot ground the full legal name. |

**Zero of six cases passed the evidence gate.** No model requests ran. Holdout API expenditure was US$0.00. Model accuracy, false accepts, false rejections and latency are unmeasured. The offline Python string comparator scored 3/6 with three false rejections and zero false accepts. This baseline is a comparison of the frozen labels and strings. The fail-closed evidence gate cannot supply evidence of model performance.

Resume confirmation only when the original cases have verifiable source documents and page-bound reference handoffs. For the five fictional cases, locate the original supporting fixtures if they exist. If they do not, explicitly review any proposed addition of controlled source documents before running the reserved evaluation. For CM3-N11, review a text-bearing source artifact whose full field is demonstrably bound to the pinned certificate. Keep the labels, submitted values, implementation, prompt and scoring unchanged.

The development results remain valid for the small English-only, single-field panel with reference transcriptions. The reserved panel contains a bilingual fictional case. Since it could not be run, the results establish no bilingual holdout performance.

## Integration handoff

The isolated Evaluation Lab branch `codex/cedarmatch-evaluation-lab` at `84ee553` contains the 11-configuration development leaderboard, the Python-only versus hybrid accuracy comparison, recovered legitimate matches, false accepts introduced, and a separate blocked holdout evidence panel. The submission branch at `025d16c` already includes the hybrid comparator from the evaluated implementation. Apply the Lab-only changes independently of production routing. The submission uses Luna Medium for eligible cases as a provisional route. Independent confirmation requires a valid holdout.

Reproduce the offline check with `python -m kyb.cedarmatch_audit --holdout`. [Machine-readable evidence audit](../data/evaluations/cedarmatch-v04/holdout-evidence-audit.json) · [Development results](CEDARMATCH_V04_RESULTS.md)
