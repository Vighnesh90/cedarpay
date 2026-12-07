# Visual integrity policy and Altered Document verification

US-KYB-2.2 restores an automatic request for replacement evidence when CedarGuard returns a valid HIGH assessment. The **Verification Decision Engine** enforces the rule in Python. CedarLens and CedarGuard start in parallel. Once the visual findings are available, HIGH skips document eligibility, CedarLocate and CedarMatch. Payments stay disabled for the submission, and the merchant can submit a replacement.

| CedarGuard finding | US-KYB-2.1 | US-KYB-2.2 |
| --- | --- | --- |
| HIGH with supporting evidence on supplied pages | Human review | Fail the submitted document and request replacement evidence |
| LOW | Continue remaining checks | Continue remaining checks |
| UNABLE_TO_ASSESS or invalid, missing or inconclusive evidence | Human review | Human review |
| MEDIUM | Outside the schema | Outside the schema |

## Expected decisions and offline replay

Only the two specimens with known material alterations receive new golden outcomes. The versioned overlay leaves the original answer keys, fixture files, benchmark scores and live receipts in place. The older 29-case registry layout runs predate CedarGuard and cannot verify this policy from their saved outputs. [Current golden overlay](../data/golden_policy_v2_2.json) · [Original validation answer key](../data/evaluations/submission-validation-v2/golden.json)

Nineteen bound workflow receipts had sufficient inputs for deterministic replay with each receipt’s original reference date. Five changed from human review to replacement evidence and 14 kept their exact disposition. The original and current integrated validation outcomes each matched six of seven expectations. The public-reference case CP-V204 still needed review because its source evidence did not corroborate the address. The original scored smoke matched four of eight historical expectations. Its current replay matches two of eight current expectations. [Offline replay with case-level reasons](../data/evaluations/policy-v2-2/deterministic-replay.json)

| Case | Historical assessment and disposition | Current engine outcome | Current golden expectation |
| --- | --- | --- | --- |
| CP-V206 | HIGH, review | Replacement required | Changed from review to replacement for the altered registration |
| CP-K126 | HIGH, review | Replacement required | Changed from review to replacement for the altered registration |
| CP-K103 | HIGH, review | Replacement required | Verified. The eligible Spanish address attestation still warrants its original gold label |
| CP-K104 | HIGH, review | Replacement required | Human review for conflicting registration evidence |
| CP-K129 | HIGH, review | Replacement required | Human review for a document too unclear to assess |

Evaluation Lab shows the historical decisions, current golden expectations and replay outcomes separately. A merchant Recorded Execution binds the original profile and document hash, preserves the historical receipt and reevaluates the saved outputs with the current engine. Risk Operations shows both decisions. Before Agent Implementation continues through manual review.

## Single live confirmation

On 7 December 2026 SGT, the demo submitted CP-V206 once. CedarGuard cited heavier “68” glyphs and the bounded beige patch under those digits on page 1. It returned HIGH. The engine requested replacement evidence in 10.728 seconds and skipped eligibility, CedarLocate and CedarMatch. The merchant saw **This document did not pass verification** and **Replace evidence**. Risk Operations showed **Awaiting replacement** and **Visual integrity check failed**. The execution monitor named the Verification Decision Engine. The two model requests had an estimated API cost of **US$0.02364**. [New live receipt](../data/evaluations/policy-v2-2/cp-v206-live-demo.json) · [Original live receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json)

## Classification risks

CedarGuard’s existing contract requires concrete, page-specific evidence of material visual manipulation for HIGH. This threshold supported a replacement decision on both altered specimens. The contract does not authenticate documents or establish fraud. The Sol Medium configuration used during this investigation flagged 11 of 50 unmanipulated development receipts and detected 29 of 50 manipulated receipts. Those receipt results do not establish a production KYB error rate. CP-K103 shows the concrete consequence of a false HIGH in this demo policy. A replacement request is reversible, while payment activation still requires supported verification. Prompt, schema and confidence criteria retain their original definitions. The later [model-selection update](CEDARGUARD_BUSINESS_RISK_REGRADING.md) configures Sol High for new live requests; these historical findings remain unchanged. [Archived CedarGuard failure analysis](cedarguard-failure-analysis.md)
