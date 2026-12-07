# Final integration and pre-submission audit — 7 December 2026

Integration branch: `codex/final-submission-integration`. This audit covers the integrated application, not the separately delivered slides, financial analysis or final recording. No paid API requests were made during integration or this audit.

## Verified branch heads and reconciliation

| Branch | Remote head verified before integration | Treatment |
|---|---|---|
| codex/kyb-demo-experience | aff6a182011062f8de115b75a79d55a2711bd2fb | Base: preserve latest merchant, reviewer, monitor, timing, evidence, trace and demo recording behavior. |
| codex/evaluation-lab-clarity | 4b00749b6a9c1404bb1eb890d5aeb254b4c3ae92 | Integrate both diverged Lab commits, scoring, policy validation and holdout preparation. |
| main | eecc8ab446f746353a12d397b74155226cca6e6e | Its tree exactly equals historical submission ancestor 0d7a6ac. Preserve ancestry; retain the newer application. |
| codex/kyb-submission | 9581e7a2f9acc03eb1167ebd9788d59e2262f144 | Carry forward blind reference-review packet generation/checking, blank review, proposed transcription, documentation and tests. Retain newer runtime verifier, matching, HIGH-risk policy and naming. |
| codex/kyb-evaluation-lab-layout | cd565eaf509e3ddf3a1181f919df549ced478312 | Its tree equals historical ancestor e4edc5c; main already contains this branch. New Lab supersedes its layout. |

GitHub confirmed main was four commits ahead and 27 behind the demo. Lab clarity was two ahead and three behind demo. The sole textual merge conflict was duplicate CedarLocate dataset-disclosure placement in `kyb/app.py`: retained the newer detailed Lab section and current policy disclosure, removed the obsolete duplicate. No unresolved conflicts remain. Historical branches are retained; no force-push is required.

## Preserved and refined

The integration keeps matching-field Opal inputs and its genuine live recording; parallel Lens/Guard; HIGH-risk short-circuit and replacement; five visible verification stages; internal eligibility; genuine Juniper search traces; current public-source verification; confirmed mismatch policy; manual reviewer oversight simulation and policy-aware After review; session audit history; resubmission details; optional background monitor; consistent completed workflow timing; and the reordered address scenario.

Readable tables/sections now show request inputs and structured outputs in demo traces and archived Lab traces. Original exchange JSON remains in advanced details. Source cards separately describe credibility, recorded consultation, identity relevance and address support. Missing address claims are no longer described as failed searches of an entire registry. Duplicate URLs are grouped without dropping distinct findings. Data boundaries distinguish model requests, deterministic processing, workflow skips and unknown telemetry; lack of capture is not evidence of withheld data.

The root README now starts the KYB demo rather than the earlier refund application. Refund setup remains in `REFUND_DEMO.md`. Dated readiness/submission reports are explicitly labeled historical. Current Guard weights and configured-versus-leading models are explicit.

## Validation

- Clean clone, Python 3.11, all eight installed package versions exactly match `kyb/requirements.txt`. Used the existing pinned environment; did not redownload packages into a new virtual environment.
- Complete clean-checkout suite: **178 KYB tests, 177 passed and one expected snapshot skip; 16 root tests passed**. After readable Lab trace expansion, one old UI test expected a single expander; updated that presentation assertion while retaining all raw prompt/schema/input/output preservation assertions, then reran the full KYB suite.
- The 18-test phase-one evaluator suite also passed with the external original publisher manifest/snapshots supplied, including the otherwise skipped test.
- **20/20 deterministic policy checks** pass. Seven-case submission preflight passes; this is manifest/policy validation, not a fresh seven-case live run.
- Browser QA: all three Recorded Execution scenarios, actual timings, HIGH findings, skipped stages, source/action details, data boundaries and tracing. Spanish approved; Opal requested replacement; Juniper requested address evidence. Manual Opal oversight approval also passed. Browser checked all four agent Lab sections, scoring, archived traces, policy checks/replay, historical workflow disclosures, sample document switching and an 840px viewport. No application exceptions or page-wide overflow were observed. Wide comparison tables scroll within their container on narrow screens; top presenter selectors truncate at that width.
- Clean checkout displays the documented missing-publisher-snapshot message for the optional removal annotation image. The initial browser harness expected a local image; adjusted the check to verify the clean-checkout fallback and reran the Lab checks successfully.
- Existing mocked live regressions cover slow CedarLocate, navigation, monitor toggling, repeated reruns, background errors, pending review and final outcomes without duplicate dispatch. No new live behavior is claimed from mocks. The preserved fresh Opal receipt is from the prior demo task (12.204 seconds, estimated US$0.02386, two model requests), not this audit.
- CedarLocate six-case holdout preparation passes without calls. Generated a separate draft holdout packet and exercised the CedarGuard runner with mocked transport; neither is independent performance evidence. CedarMatch remains blocked by source grounding, accurately disclosed.

## Evaluation arithmetic and integrity

CedarGuard recomputation uses 90% accuracy, 5% latency and 5% cost; accuracy is 80% manipulated-class recall plus 20% clean-class recall. Effective overall weights are 72/18/5/5. Archived class counts and original normalization population reproduce Sol High **65.3451663217** and Sol Medium **65.2137129881**. High detects 30/50 manipulations and clears 37/50 clean receipts; Medium detects 29/50 and clears 39/50. High leads by 0.1314533336 points, not demonstrated statistical significance. Medium remains configured pending paired independent validation. Other agents retain their existing weighting.

All **125 pre-existing tracked data/evidence/recording files** compared byte-for-byte against the demo head are unchanged. Two previously authored submission-branch draft review files are added, not passed off as approved labels. Runtime prompts, model configuration, source verification and decision policy files are unchanged from the demo head. Gold answers remain in evaluation grading and replay binding, not live discovery input. Scoring is recomputed separately from immutable historical artifacts. Development evidence, exposed holdouts, unresolved annotation quality and pending independent sign-off remain disclosed.

## Security and external dependencies

Tracked-tree pattern scans found no API-key/private-key/token patterns, tracked `.env`/secret files or opaque encrypted reasoning payloads. This is a scoped scan and source review, not a full history forensic audit or penetration test. Demo failure logging emits job ID and exception class, not raw exception bodies. Model traces deliberately retain public/synthetic document fields, prompts, excerpts and response IDs for observability; image bytes/auth headers are excluded and encrypted reasoning is redacted. Public-source retrieval rejects non-public IPs, credentials, non-HTTPS schemes and redirects; bounds content size and socket timeouts. Documents and sources remain untrusted evidence with structured parsing and deterministic approval gates.

The prototype has no authenticated role enforcement, tenant isolation, durable background queue or durable audit store. Presenter-only labels are not authorization. Run on localhost with public/synthetic material; production requires access control, retention/redaction decisions and approved storage. DNS resolution and total multi-page search latency are not governed by a single end-to-end deadline; socket/content bounds and background execution mitigate demo disruption but are not a production SLA.

External reproduction inputs: phase-one publisher snapshots (paths, source URLs and hashes in `data/phase1/manifest.json`), phase-two Find It Again images (archive hash and preparation in `data/phase2/README.md`), and three hash-pinned public PDFs for optional independent review packet staging. These are unnecessary for the default recorded app or archived numeric results. The optional Guard image viewer accepts `CEDARPAY_GUARD_SNAPSHOT_DIR`. Live use additionally requires an API key, enabled live environment flag, available configured models and quota.

## Prioritized integration findings and recommendation

**P0:** No unresolved application integration blocker found by the executed checks. This is not proof of production safety.

**P1:** Independent holdouts remain unsigned/blocked; Guard receipt-domain transfer and source-grounding generalization are unproven. Keep these limitations explicit; do not claim validated production fraud prevention or a fresh independent accuracy estimate. No new end-to-end live calls were made on this integrated commit. Existing real receipts plus unchanged runtime and mocked regressions support compatibility, not guaranteed future provider/search behavior. Production access and persistence are prerequisites to real merchant deployment, not mandatory take-home features.

**P2:** Narrow presenter selectors truncate; wide Lab tables require internal scrolling. Use a desktop viewport for recording. Optionally consolidate large legacy Lab modules later; do not add orchestration, more live sweeps or enterprise infrastructure for this submission.

**Integration recommendation: GO for a reviewed merge of the prototype**, subject to the verified heads remaining unchanged. No unresolved conflicts. Separate application assessment uses the official assignment supplied by the user; final slides, financial projections, recording duration, actual exercise effort and submission deadline compliance require separate assessment and are not scored here.
