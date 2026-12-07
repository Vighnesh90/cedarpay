# CedarLocate development evaluation and routing

## Runtime

CedarLens must genuinely lack a required address on an eligible, complete, corroborated document. The existing eligibility, document and tampering gates still apply. The approved route is GPT-6 Luna with low reasoning. It uses OpenAI Responses with required hosted web search, a strict JSON schema and a five-call processing limit. Only authorized merchant identifiers and location hints enter the prompt. CedarMatch receives an external address after Python corroborates it. The simulated provider remains available for offline workflow fixtures and historical comparisons.

~~~mermaid
flowchart LR
  Lens[CedarLens] --> Gate{Required address missing and lookup eligible?}
  Gate -->|Yes| Locate[CedarLocate with OpenAI web search]
  Gate -->|Address present| Match[CedarMatch]
  Locate --> Policy{Python evidence checks}
  Policy -->|Supported high quality| Match
  Policy -->|Unknown, conflicting, ambiguous| Review[Manual review]
  Policy -->|No address or low quality only| Evidence[Request better address evidence]
  Match --> Resolve[CedarResolve deterministic decision]
~~~

Under the historical evidence contract, the [source registry](../data/cedarlocate_sources.json) matches exact hosts and full URL-path patterns or a verified merchant-specific site. A search receipt or domain match establishes provenance. Route to CedarMatch only when the engine consulted the URL and a reviewed record independently supports the same merchant and physical address. The integration registry adds 21 verified operating-address bindings. Exact benchmark claim judgments are archived in the evaluation registry. Unseen URLs and inconclusive evidence go to review. An unresolved conflicting candidate prevents automatic routing. The registry includes explicitly validated development sources and operating-address bindings. Gold references never add source authority at scoring time. Identity-only filings and multi-branch listings establish no operating-address binding on their own. Holdout references are kept separate from registry tuning. A lookup failure requests evidence and carries a separate CedarMatch receipt. A real address disagreement remains a mismatch under existing policy.

## Frozen dataset

[Review the manifest and source evidence](../data/cedarlocate/golden_v1.json). The development cases contain 10 readily discoverable addresses, four more challenging addresses, three ambiguous merchants and three invented merchants. The six-case holdout contains four independently checked addresses, one ambiguous merchant and one invented merchant, with no merchant overlap or tuning. The difficulty labels are design hypotheses based on branch disambiguation and source discoverability.

The corpus reuses three Oregon entities from CedarLens and Amazon UK Services from Companies House. Their operating locations were cross-checked on separate company pages. Other CedarLens records did not have enough independent evidence of a specific operating location, or supplied a registered office alone. New cases use merchant location pages, bookseller associations and other public references. The split is biased toward US bookstores and public headquarters. Alternative valid sources can qualify after independent review. The model never receives gold labels, reference addresses or source notes.

## Final development results

GPT-6 Luna Low ranked first at **78.00/100** across all 16 configurations, including five Astra configurations. It scored **16/20** on address discovery and **13/20** on high-quality evidence. It correctly handled all three ambiguous and all three fictional merchants. P50 and P90 were **5.43 s** and **6.81 s**, and estimated cost was **US$0.01348 per case**. The 320 saved results include one terminal incomplete response from Luna Max. The six reserved cases were never run. Independent holdout validation is pending. [Final leaderboard and measurements](../data/evaluations/cedarlocate-v1/final/README.md)

Accuracy gives equal weight to discovery and high-quality evidence. Both credit appropriate abstention, and all attempted cases remain in the denominators. The overall score uses 80% accuracy, 10% latency and 10% estimated cost. Latency combines P50 and P90 at 75% and 25% after separate normalization. Costs reflect observed model tokens and web-search usage, including the bounded retry when used.

Codex inspected public sources and used deterministic provenance, merchant, street and postal-code checks across 237 blinded evidence groups. No independent human adjudication took place. The archived decisions preserve 118 inconclusive claims and four groups with unknown sources. Registered-office records establish identity, while accepting a physical address requires evidence of actual operations. A favorable interpretation of all scoring-relevant inconclusive claims leaves the selected model ahead. [Blinded audit](../data/evaluations/cedarlocate-v1/final/source-audit.json) · [Ranking sensitivity](../data/evaluations/cedarlocate-v1/final/ranking-sensitivity.json)

## Integration handoff

Evaluation Lab reads the pinned finalized report and retains the recorded requests and responses. The integration route is in the app's [model settings](../data/model_routing.json), with an [approval and registry record](../data/evaluations/cedarlocate-v1/final/routing-recommendation.json). The runtime registry contains reviewed source rules and address bindings. Benchmark-specific judgments stay in the [evaluation registry](../data/evaluations/cedarlocate-v1/final/registry-evaluation.json).

Reproduce the final leaderboard locally from the archived responses with the existing offline scorer.

~~~sh
python -m kyb.cedarlocate_eval score \
  --raw kyb/data/evaluations/cedarlocate-v1/2026-12-07-development-v1-raw.json \
  --registry kyb/data/evaluations/cedarlocate-v1/final/registry-evaluation.json \
  --out runs/kyb-cedarlocate/cedarlocate-offline-reproduction.json
~~~

## Reserved holdout confirmation

Run `python -m kyb.cedarlocate_eval prepare-holdout` offline. It verifies the reviewed development manifest and saved tool capability for **GPT-6 Luna Low**, the six disjoint case IDs, and the runtime registry hash. The runtime registry has no holdout location bindings. The completed development scoring and source judgments do not supply holdout accuracy.

The predeclared four positive addresses and the chain’s ambiguity remain supported by the saved public references checked on 7 December 2026. The sixth case is synthetic, with an expected abstention. Have an independent reviewer confirm address and branch scope against the original pages before an approved live confirmation. [Elliott Bay Book Company](https://visitseattle.org/things-to-do/arts-culture/literary-lectures/book-smart/) · [Changing Hands Phoenix](https://changinghands.com/page/usedbooks) · [Books Are Magic Montague Street](https://www.pw.org/literary_places/books_are_magic_montague_street) · [Flyleaf Books](https://flyleafbooks.com/hours) · [Barnes & Noble branch finder](https://stores.barnesandnoble.com/)

The existing benchmark runner supports a single approved holdout route. Use `run --split holdout` with the final development report and saved compatibility receipt under `kyb/data/evaluations/cedarlocate-v1/`. Pass the manifest and registry hashes printed by the offline plan and write to a new output path. Only merchant query fields enter the model request. After execution, use `score` to export unresolved citations to a blinded review packet. Have a reviewer independently record source quality and whether the retrieved text supports the correct physical location. Preserve the raw response, uncertainty, citations and original labels in the confirmation report. [Frozen manifest](../data/cedarlocate/golden_v1.json) · [Compatibility receipt](../data/evaluations/cedarlocate-v1/2026-12-07-approved-compatibility-v1.json) · [Final development ranking](../data/evaluations/cedarlocate-v1/final/scored.json)

### Runtime quote grounding

The runtime registry can retain an optional `source_passage` alongside a verified location's `excerpt`. The passage must come from the same independently reviewed page and address record. A longer quote must contain the reviewed excerpt and match a contiguous span of the passage, after case, whitespace and punctuation normalization. A model response cannot supply the passage. Existing records with only an excerpt support quotes contained within that excerpt.

### Integrated missing-address decision matrix

The hosted request receives the identity extracted from the registration document, with any locality context. The merchant's submitted address stays in CedarMatch. The integrated schema returns a status and a list of cited address claims. The standalone benchmark continues to use its frozen schema and archived scoring protocol.

The app accepts only URLs present in the hosted search receipt. Python rates the actual URL using the fixed host and path rules. A model's source category cannot upgrade an unknown or low-quality domain. An eligible claim also needs an applicable address type and the correct merchant name. A conflicting registration number reported by search requires review. CedarMatch compares all eligible addresses locally. The app relies on hosted search for the page claim and performs no separate page fetch.

| Evidence and comparison | Address check | CedarResolve for a missing-address case |
| --- | --- | --- |
| At least one applicable address from a high-quality cited URL matches | Pass | Continue applying the remaining verification gates |
| Several credible applicable addresses | Compare every verified address | Apply the same any-match rule |
| Uncertain identity, source or applicability, including ambiguous branches | Review | Human review |
| No address, only poor-quality sources, or none of the eligible addresses matches | Fail | Request more evidence |
| Unattested citation | Exclude the claim | Review or request evidence according to the remaining support |

The saved CP-V204 receipt remains historical. Offline tests replay its discovery output to verify the source-rating and address comparison paths. This is separate from a live run of the updated application.
