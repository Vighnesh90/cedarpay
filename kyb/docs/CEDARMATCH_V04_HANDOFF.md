# CedarMatch v0.4 evaluation and CedarPay handoff

The CedarPay submission branch already includes the comparator and v0.4 fixtures at integration commit `025d16c` on `codex/kyb-submission`. The comparator matches the standalone `codex/cedarmatch-golden-v04` worktree. Port only the evaluation-runner change and reviewed result artifacts from that worktree. Keep CedarPay's existing CedarLocate and application wiring.

The approved development sweep is complete. [Leaderboard, observed errors and recommendation](CEDARMATCH_V04_RESULTS.md). The isolated Evaluation Lab commit is `fb5ac38` on `codex/cedarmatch-evaluation-lab` in the CedarPay submission repository. It includes the app change and pinned report. Cherry-pick it onto the integration branch or apply the exported Git patch. The existing app route is unchanged.

## Reproduce offline

```sh
python -m kyb.cedarmatch_golden
python -m kyb.cedarmatch_eval
python -m unittest kyb.tests.test_cedarmatch kyb.tests.test_cedarmatch_golden kyb.tests.test_cedarmatch_eval
```

The plan validates the frozen development bundle, local route outcomes, response schema and prompt. The test uses a mock HTTP transport. The plan reserves six holdout IDs from the original frozen file, with company-group separation from development. The development runner never submits those cases.

## Command used for the approved development run

Confirm that no competing paid benchmark is active. The approved run used a US$15 estimated spend authorization and a fresh output name. Preserve the existing receipts when reproducing the workflow offline. The runner estimates an allowance of US$14.2688 using the repository rates, a 4,000-input-token allowance per attempt, 6,000 initial output tokens, and 12,000 output tokens for an output-cap retry. Actual charges depend on provider usage. The approval check uses this estimate and is separate from any provider-side billing limit. There are 154 initial requests and at most 308 attempts.

```sh
mkdir -p runs/cedarmatch-v04
python -m kyb.cedarmatch_eval --approved-budget-usd 15 --out runs/cedarmatch-v04/development.json
```

The JSON report includes case-level decisions, expected labels, Python baseline, usable response coverage, false accepts and rejections, cost coverage, latency, retry and timeout counts, and the weighted leaderboard. The sibling JSONL journal records case results as they are collected. Inspect a partial journal before any rerun. Preserve both files with the result package. Record the chosen configuration only after checking every false accept and comparing the workflow and AI-eligible results with their respective baselines.

A provisional holdout candidate must show match recovery, zero observed false accepts, usable responses on all seven AI-eligible expected mismatches, and sufficient measurements for the existing composite ranking. An expected mismatch rejected after a service failure contributes to fail-closed workflow accuracy. It supplies no evidence about the model's ability to recognize a discrepancy.

## Evaluation Lab and integration

Use the report's `configurations` entries for the development leaderboard and each entry's `rows` for case-level evidence and request traces. Use the top-level `request_contract` for the prompt and schemas. Keep whole-cohort results, AI-eligible workflow results, and accuracy among usable semantic answers labelled separately. Flag partial cost receipts and unreliable configurations.

After reviewing development results, request separate approval for the six holdouts. First confirm their unchanged references pass the application evidence gate under the pinned app. The v0.4 audit confirms the holdout hash and split only. It does not establish usable holdout evidence. Keep the existing production routing until the integration owner reviews the recommendation and independent confirmation.

The English-only single-field challenge panel uses authored declarations, reference transcriptions and registry-field PDF renditions. It cannot estimate real merchant error rates, live extraction quality, or the effect of several fields being ambiguous in one request. See [the source and label review](CEDARMATCH_V04_REVIEW.md).
