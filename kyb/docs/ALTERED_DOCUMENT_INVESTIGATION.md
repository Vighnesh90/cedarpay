# Altered Document verification investigation

**Conclusion.** The recorded outcome for CP-V206 matches both the golden expectation and the current policy. CedarResolve intentionally sends a structurally valid `HIGH` CedarGuard finding to human review. The merchant’s “Your evidence is with a specialist” message accurately reflects that decision. Keep this policy for the demo.

| Check | Evidence |
| --- | --- |
| Specimen | The frozen case intentionally replaces the last two registration digits. The declared number is `CS-75206`, while the original certificate shows `CS-75268` on page 1. |
| Expected result | The golden case expects `review`, acceptable document eligibility, `HIGH` visual risk, no CedarLocate call, and no CedarMatch execution. Its label calls for a person to review both the alteration and the identifier conflict. |
| CedarLens | Read `CS-75268`, Opal Cycle Components LLC, 306 Opal Lane, Portland, OR 97205, and expiry 2029-12-31. It classified the source as a US registration certificate from the Cedar State Business Registry. The registration differs from the submitted value. |
| CedarGuard | Returned `HIGH` and cited the registration field on page 1. It observed the heavier “68” glyphs and the sharply bounded beige patch behind them. This is a material visual signal consistent with an edit. The schema does not attest to authenticity, independently confirm tampering or assign a calibrated probability. |
| CedarMatch and CedarLocate | Neither ran. Reconciliation requires a clear visual check (`LOW`). Hosted address search was inapplicable, including because the source already prints an address. No independent CedarMatch verdict exists for this run. |
| CedarResolve | Received CedarLens, CedarGuard and acceptable document eligibility findings, with no address or matching result. In `kyb/core.py`, `decision()` first checks configuration and then applies the `risk == "HIGH"` branch before checking downstream stages. It returned `review` with “CedarGuard flagged possible document manipulation. A reviewer needs to assess the document.” |
| Technical health | The original live receipt, now replayed in Recorded Execution, completed in 8.610 seconds. Both API responses completed. The receipt records zero retries, service failures, refusals, incomplete responses or invalid outputs. The omitted stages were skipped by design. |
| Recent interactive live attempts | The presenter reported “Your evidence is with a specialist.” That wording maps to `review` in the demo. Separate receipts for those specific runs were unavailable in the checked worktree and local run archives. Demo jobs keep their traces in the browser’s Streamlit session. The precise guard result for each recent run cannot be recovered from the merchant banner alone. |

[Scenario manifest](../data/evaluations/submission-validation-v2/cases.json) · [Golden expectations](../data/evaluations/submission-validation-v2/golden.json) · [Original live receipt](../data/evaluations/submission-validation-v2/live-2026-12-07-initial.json) · [CedarGuard prompt and routing](../agents.py) · [CedarResolve rules](../core.py) · [Merchant status mapping](../demo/merchant.py)

## Policy boundary

- `LOW` means the supplied images are assessable and no material visual evidence was detected. It allows the remaining policy checks to proceed. It does not itself approve the business.
- `HIGH` means there is material visual evidence with a page-level signal. Policy routes this to review. The fixture designer knows the document was altered, but that ground-truth label is not a runtime input.
- `UNABLE_TO_ASSESS` routes to review because the evidence is inconclusive. An absent or invalid CedarGuard assessment also routes to review, with a distinct reason stating that the visual check was unavailable.
- A missing required downstream result after a clear visual assessment returns `error`. An unhandled demo job failure also returns `error`. These show the merchant’s unavailable state. No path enables payments without verification.

The recorded result shows deliberate routing, rather than evidence of ambiguous prompt instructions, low confidence, an inconsistent schema, a technical failure or a merchant mapping problem. The distinction between a useful visual signal and independently corroborated alteration is intentional. No routing bug was found.

If policy owners later want an automatic replacement request for confirmed material alteration, first define what independent corroboration qualifies, such as authoritative issuer evidence contradicting a critical field. Keep visual-only and uncertain findings in review. Evaluate the proposed gate on genuine alterations, benign formatting differences, false flags, partial documents and provider failures. Compare false adverse decisions, manual referral rate and operational recovery before changing the policy or golden expectations.

For the demo, show **Risk Operations → Agent findings → CedarGuard** for the page-level signal, then **CedarResolve** for the reason. For a recent live attempt, record the open case’s **Execution trace** before closing or resetting the session if specific diagnostic evidence is needed.
