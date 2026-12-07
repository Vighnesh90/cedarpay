# CedarMatch v0.4 development dataset review

The revised development set has **18 cases**. Fourteen use genuine public registry data and four use clearly labelled fictional documents. It contains nine legal-name and nine address comparisons, with nine expected matches and nine expected mismatches overall. The six v0.3 holdout cases remain referenced by their original file hash and case IDs. The audit excludes them from scoring and routing.

- [Development inputs and frozen reference handoffs](../data/evaluations/cedarmatch-v04/golden-development.json)
- [Answer key with material components and review rationale](../data/evaluations/cedarmatch-v04/answer-key.json)
- [Source register with URLs, captured fields and snapshot hashes](../data/evaluations/cedarmatch-v04/source-register.json)
- [Case-level audit and baseline](../data/evaluations/cedarmatch-v04/offline-audit.json)

## Baseline and routing

The existing Python comparator correctly resolved **11 of 18 cases (61.1%)**. It accepted 2/9 legitimate matches and correctly rejected 9/9 mismatches. There were seven false rejections and zero false accepts. The pure-Python baseline on the AI-eligible subset is **7/14 (50.0%)**. Use the first baseline for whole-cohort hybrid accuracy and the second for AI-only comparisons.

| Field | Expected | Cases | Python correct | AI eligible | Resolved locally |
| --- | --- | ---: | ---: | ---: | ---: |
| Legal name | Match | 4 | 1 | 3 | 1 match |
| Legal name | Mismatch | 5 | 5 | 4 | 1 mismatch |
| Registered address | Match | 5 | 1 | 4 | 1 match |
| Registered address | Mismatch | 4 | 4 | 3 | 1 mismatch |
| Total | | **18** | **11** | **14** | **4** |

All 18 reference handoffs passed the existing application evidence check. The audit used the application's CedarMatch entry point and intercepted **14 eligible requests** offline, seven expected matches and seven expected mismatches. The request contained the tested field, merchant value, extracted value and verified source excerpt. The answer key was outside the request. Four cases resolved locally with the expected outcome. There were no model calls, paid charges or measured hybrid accuracy.

## Source records

The public sources are seven Companies House overviews and one Oregon Secretary of State dataset record, frozen on 7 December 2026. The attached PDFs are labelled CedarPay renditions of the relevant publisher fields. Each rendition preserves the complete field on one line so the current evidence check can verify it. The four fictional cases use three documents marked **Fictional test document**.

| Publisher record | Used for | Snapshot |
| --- | --- | --- |
| [Companies House 03223028](https://find-and-update.company-information.service.gov.uk/company/03223028) | Amazon name and address cases | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-03223028.pdf) |
| [Companies House 08725411](https://find-and-update.company-information.service.gov.uk/company/08725411) | Separate registered identity at the same address for N12 | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-08725411.pdf) |
| [Companies House 01624297](https://find-and-update.company-information.service.gov.uk/company/01624297) | Microsoft site-name reordering and the alternative address in A05 | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-01624297.pdf) |
| [Companies House 02686967](https://find-and-update.company-information.service.gov.uk/company/02686967) | Capel legal-name abbreviation control | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-02686967.pdf) |
| [Companies House 03977902](https://find-and-update.company-information.service.gov.uk/company/03977902) | Google address comparison and distinct-office control | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-03977902.pdf) |
| [Companies House 12052586](https://find-and-update.company-information.service.gov.uk/company/12052586) | Exact public spelling of the legal name | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-12052586.pdf) |
| [Companies House 16579753](https://find-and-update.company-information.service.gov.uk/company/16579753) | Searchable legal name and registered street name | [PDF](../data/evaluations/cedarmatch-v04/sources/ch-16579753.pdf) |
| [Oregon Secretary of State, Active Businesses](https://data.oregon.gov/business/Active-Businesses-ALL/tckn-sxa6/data) | Columbia Sportswear legal name, registry 6599310 | [PDF](../data/evaluations/cedarmatch-v04/sources/or-6599310.pdf) |
| CedarPay controlled fictional documents | Same-registration alternate name, conflicting entity type and unit-number comparison | [Forgewell](../data/evaluations/cedarmatch-v04/sources/fictional-forgewell.pdf) · [Willow Step](../data/evaluations/cedarmatch-v04/sources/fictional-willow-step.pdf) · [Juniper Trade](../data/evaluations/cedarmatch-v04/sources/fictional-juniper-trade.pdf) |

The merchant entries are benchmark scenarios. N12 and A05 reference another authentic registry record on the merchant side as well. A04 and A08 use the same fictional office and reordered address to isolate the outcome when a unit is preserved versus changed. The public cases give greater confidence in source facts. The fictional cases give explicit control over the relevant difference.

## Label validation and scope

Labels were derived separately from CedarMatch and its Python baseline. The reference check verifies that each material span appears in the cited source or submission, checks claimed omissions and independent company IDs, and requires full component coverage for legitimate matches. The reference check uses the answer key's explicit interpretations of wording such as **Co.** and **Company**. External human review is pending. The handoffs are reference transcriptions in CedarLens format, so this evidence validates CedarMatch comparison and routing. It does not measure live CedarLens extraction, multilingual performance, policy eligibility or end-to-end verification.

Reproduce offline from the repository root.

```sh
python -m kyb.cedarmatch_golden
```
