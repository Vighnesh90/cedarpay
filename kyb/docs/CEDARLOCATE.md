# CedarLocate review package

## Runtime

CedarLens must genuinely lack a required address on an eligible, complete, corroborated document. The existing eligibility, document and tampering gates still apply. CedarLocate uses OpenAI Responses with hosted web search, required search, a strict JSON schema and a five-tool-call ceiling. Only authorized merchant identifiers and location hints enter the prompt. CedarMatch receives an external address after Python corroborates it. The simulated provider remains available for offline workflow fixtures and historical comparisons.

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

The [source registry](../data/cedarlocate_sources.json) matches exact hosts and full URL-path patterns or a verified merchant-specific site. A search receipt or domain match establishes provenance. Route to CedarMatch only when the engine consulted the URL and a reviewed record independently supports the same merchant and physical address. A reviewed claim can be added with its exact key. Unseen URLs and inconclusive evidence go to review. An unresolved conflicting candidate prevents automatic routing. The registry includes explicitly validated development sources and operating-address bindings. Gold references never add source authority at scoring time. Identity-only filings and multi-branch listings establish no operating-address binding on their own. Holdout references are kept separate from registry tuning. A lookup failure requests evidence and carries a separate CedarMatch receipt. A real address disagreement remains a mismatch under existing policy.

## Golden dataset for review

[Review the manifest and source evidence](../data/cedarlocate/golden_v1.json). The development cases contain 10 readily discoverable addresses, four more challenging addresses, three ambiguous merchants and three invented merchants. The six-case holdout contains four independently checked addresses, one ambiguous merchant and one invented merchant, with no merchant overlap or tuning. The difficulty labels are design hypotheses based on branch disambiguation and source discoverability.

The corpus reuses three Oregon entities from CedarLens and Amazon UK Services from Companies House. Their operating locations were cross-checked on separate company pages. Other CedarLens records did not have enough independent evidence of a specific operating location, or supplied a registered office alone. New cases use merchant location pages, bookseller associations and other public references. The split is biased toward US bookstores and public headquarters. Alternative valid sources can qualify after independent review. The model never receives gold labels, reference addresses or source notes.

## Benchmark readiness

Accuracy is 50% correct address discovery and 50% independently supported high-quality evidence. Correct abstention is credited against the expected outcome. Deterministic grading uses bounded address normalization and matching evidence records. Final selection keeps the 80% accuracy, 10% latency and 10% cost weights, with latency based on P50 and P90. Model token and hosted-search estimates are tracked separately in receipts and combined for the leaderboard. Unreported usage remains unknown.

~~~sh
python -m kyb.cedarlocate_eval plan
python -m unittest discover -s kyb/tests -v
~~~

The target cohort is Luna at none, low, medium, high, xhigh and max, plus Sol and Astra at low through max. The model identifiers and tool contract were checked against the public catalog. Account access and each reasoning/search combination are checked by paid compatibility probes that use a separate synthetic input. The runner flags API rejections and unavailable or unconfirmed configurations. [Web-search contract](https://developers.openai.com/api/docs/guides/tools-web-search) · [Model catalog](https://developers.openai.com/api/docs/models) · [Pricing](https://developers.openai.com/api/docs/pricing)

If every target is available, 20 cases × 16 configurations means 320 development runs. One worker per supported configuration shares each case round. SDK retries are disabled. The common evaluation policy may retry once. All configurations use the same timeout, output cap, service tier and hosted-search controls. Check that other paid evaluations are idle before executing.

Compatibility checks do not send any golden inputs. They write request receipts to a new artifact. Golden-case runs require approval of the exact dataset and source registry hashes printed by the plan command. Pass the saved compatibility report to reuse those results. The CLI records token and tool charges from available receipts, with unpriced attempts counted separately.

~~~sh
python -m kyb.cedarlocate_eval preflight --out runs/kyb-cedarlocate/compatibility.json
python -m kyb.cedarlocate_eval run --compatibility-report runs/kyb-cedarlocate/compatibility.json \
  --approved-manifest-sha256 APPROVED_DATASET_HASH --approved-registry-sha256 APPROVED_REGISTRY_HASH \
  --out runs/kyb-cedarlocate/raw.json
~~~

## Evidence review and handoff

~~~sh
python -m kyb.cedarlocate_eval score --raw runs/kyb-cedarlocate/raw.json \
  --out runs/kyb-cedarlocate/development-scored.json
~~~

A separate review JSON file consolidates unknown or inconclusive evidence and omits model identities. Add the independent reviewer's quality and support decisions against each exact review key. Re-score the original run with --judgments and a new --registry-out. A correction to a gold reference uses a revised manifest. The regrade records the old and new case and refuses changes to merchant inputs. Saved model responses can be reused.

Only finalize a development ranking when evidence review is resolved. The holdout command requires the finalized development report for the same manifest. Evaluation Lab shows the two accuracy components, P50/P90, estimated cost, scores and any pending review. The detailed evidence stays in raw files.
