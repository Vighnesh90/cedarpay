# CedarMatch v0.3 evidence review

The Python baseline rejected all 18 comparison cases. It was correct on nine expected mismatches and missed all nine expected matches. Two name mismatches, CM3-N07 and CM3-N09, have sufficient evidence to reach the semantic check today. The other 16 are blocked at corroboration. With grounded text, the existing comparison routes all 18 supplied pairs as ambiguous. Changing ambiguity thresholds would therefore leave the current blocker in place.

## Why each case is blocked

| Case | Expected | What the current gate found | Proposed evidence or label check |
| --- | --- | --- | --- |
| CM3-N01 | Match | The Amazon filing snapshot is image-only. | Cross-check the name against the official register and cite the source page. An independent Russian speaker checks that the transliteration preserves the full name and legal form. |
| CM3-N02 | Match | The Juniper Reach fixture is an authored excerpt with no document or captured extraction. | Attach a fictional registry document and a grounded citation. Have a reviewer decide whether the legal-name input can include an explicit trading-as annotation. |
| CM3-N04 | Match | The Forgewell excerpt has no source file or grounded same-record citation for the two names. | Attach a fictional registry record that explicitly establishes legal equivalence, or replace the comparison. An index display name alone warrants independent review of the expected match. |
| CM3-N05 | Match | The Capel Court snapshot is image-only. | Use a text-backed official record with the same legal name. Have a reviewer confirm how an explicit correspondence addressee in the merchant's legal-name field should be treated. |
| CM3-N06 | Mismatch | The Service Compxny snapshot is image-only. | Preserve the official spelling with a grounded extraction. Verify the single-character difference and the absence of an evidenced alternate spelling. |
| CM3-N08 | Mismatch | The Willow Step fixture has no frozen document or captured extraction. | Cite a fictional registration record that includes the full distinctive name and legal form. Preserve the shortened merchant value. |
| CM3-N12 | Mismatch | The Marshbrook fixture has no frozen document or captured extraction. | Cite a fictional registration record with the full legal name. Document why the abbreviated brand wording leaves equivalence unresolved. |
| CM3-A01 | Match | The Amazon address filing is image-only. | Cite an official text-backed address record. Verify that “One” refers to the same premises number and every other component agrees. |
| CM3-A02 | Match | The eFiling address filing is image-only. | Obtain a text-backed official address for the same filing and cite the complete address. Verify that the building, farm, street and postcode survive reordering. |
| CM3-A03 | Match | The Spanish gazette has the complete address within a longer sentence. It explicitly describes the registered office, but the gate requires the complete field on its own line. | Use an official field-based record with the same address. Retain the gazette sentence as corroboration. Have a bilingual reviewer check the Japanese rendering. |
| CM3-A04 | Match | The Foundry fixture has no frozen document or captured extraction. | Cite a fictional registration record. Verify that both versions preserve the named property and civic number. |
| CM3-A05 | Mismatch | The eFiling address filing is image-only. | Use the same official snapshot replacement as A02. The farmhouse and 2A Rickyard Barn must remain distinct despite the shared postcode and estate. |
| CM3-A06 | Mismatch | The Searchable filing splits the address across source lines. The full canonical text is present, but no one line equals the complete value. | Locate an official text-backed rendering of the same filing with the full address on one line. Confirm that “Queen Street Place” is the street-address phrase and the filed address says nothing about “Place House.” |
| CM3-A07 | Mismatch | The Amazon filing is image-only. | Use the same official record as A01. Keep the missing premises number in the merchant entry as the material difference. |
| CM3-A08 | Mismatch | The Paper Mill House fixture has no frozen document or captured extraction. | Cite a fictional registration record of the registered premises and independently confirm that adding the bindery as a care-of destination fails to establish their equivalence. |
| CM3-A11 | Match | The merger gazette places the address inside a sentence. It explicitly calls this the registered office of both named entities. | Use a field-based official record tied to the intended entity and date. Keep the gazette sentence as corroboration and verify the English rendering. |

Counts by cause are seven image-only cases, six authored fixtures missing a source, and three genuine documents whose complete field is embedded in prose or split across lines. The first two groups require evidence provenance. The final group concerns the evidence gate's single-line layout assumption. The approved comparison logic and verification standards stay in effect for this proposal.

## Corroboration for proposed source changes

Companies House currently displays the complete name and registered office for record 03223028 as text, consistent with the Amazon filing's name and address. This supports investigating N01, A01 and A07 using a dated, frozen text-backed snapshot. The live page does not establish the independent transliteration judgment. [Companies House record 03223028](https://find-and-update.company-information.service.gov.uk/company/03223028)

The current record 06425086 displays a different registered office and lists EFILING LIMITED as a previous name. A02 and A05 require a dated filing tied to the original comparison, or a newly approved pair based on the current office address. [Companies House record 06425086](https://find-and-update.company-information.service.gov.uk/company/06425086)

The Spanish gazettes explicitly label the matching address phrases as the registered office. Preserve that legal role in any replacement source and in the independent bilingual review. [A03 Spanish gazette](https://www.boe.es/borme/dias/2025/05/26/pdfs/BORME-C-2025-2829.pdf) · [A11 Spanish gazette](https://www.boe.es/borme/dias/2025/06/26/pdfs/BORME-C-2025-3764.pdf)

## Proposed development panel for approval

The clearest recovery candidates are **N01, A01, A02, A03, A04 and A11**. Their comparisons cover transliteration, written numbers, address reordering and translation. **N02, N04 and N05** are conditional on an independent decision about the meaning of trading-as, alternate display names and attention lines in the legal-name input. Keep the official name and status from the source, and replace a conditional comparison only if independent adjudication leaves the answer unclear.

1. Add text-backed official snapshots for the scanned and layout-blocked records where the same dated fact can be verified. Record the source URL, page, identity, snapshot hash and date. If an official record cannot be obtained, propose a replacement case that measures the same comparison behavior.
2. Create clearly marked fictional registry fixtures for synthetic comparisons. Freeze the application’s actual CedarLens handoff, with a cited source excerpt, for every proposed case. Store the answer key separately from candidate input.
3. Have an independent reviewer derive the expected answer from the source and merchant entry, with bilingual review for transliterations and translated addresses. Record the reviewer's rationale and evidence. The current labels are benchmark hypotheses awaiting this validation for the proposed replacements.
4. Recheck both classes with the unmodified application gate. Confirm coverage of ambiguous legitimate names and addresses, and ambiguous mismatches involving spelling, company names, units or named premises. Keep all six holdout cases reserved and outside prompt tuning and candidate selection.

The current source-backed set covers two name mismatches, zero legitimate matches and zero address comparisons. The proposed multilingual comparisons measure CedarMatch in isolation. The demo’s US document-eligibility rules still govern the end-to-end workflow. This evidence review proposes changes for approval and leaves the dataset and holdout intact. [Frozen v0.3 source register and answer key](../data/evaluations/cedarmatch-ambiguous-v0.3.json) · [Routing audit](../data/evaluations/cedarmatch-v03-prompt-v1.1-offline.json)
