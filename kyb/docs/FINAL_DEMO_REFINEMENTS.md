# Final walkthrough refinements

The altered-document demo uses the existing certificate bytes with the submitted registration changed to CS-75268. All four submitted fields match the certificate. The evaluation fixture retains CS-75206. A new live demo recording is stored in demo/recordings/altered-matching-v1.json. The recorded HIGH visual assessment requests replacement evidence and skips CedarLocate and CedarMatch. The manual reviewer can still approve the Before workflow through its existing simulation control.

The timing discrepancy came from comparing different clocks. Workflow timing starts inside investigation, while the demo job starts before SDK setup. Submission-to-resolution additionally includes the queue poll and Streamlit display update. The exact previously observed 0.23 seconds cannot be reconstructed without that run's timestamps. Completed views now use the same workflow latency. The fresh run measured 12.204 seconds of workflow processing and 12.233 seconds from job start to its completion event. Individual stages overlap. API request timing is a separate provider measurement. Recorded execution displays original workflow time.

Eligibility is a deterministic internal policy check. Reviewer timelines now show the five agreed stages, while eligibility findings remain in the decision details and original receipts.

Juniper's generic address commentary came from its archived model explanation. The display now explains a NOT_FOUND result directly from the structured status. It shows the submitted address alongside the lack of a supported discovered address. The renderer previously emitted a separate box for every source assessment, including repeated URLs. Sources are now grouped by canonical URL, with distinct claims retained within each group. Raw assessments remain available in Technical Details.

Request & Response Tracing exposes actual recorded instructions, inputs, outputs, tool calls and telemetry. Customer Data Boundaries describes captured model inputs and search queries. Values missing from a receipt are identified as unavailable. Descriptors represent images in saved request views. These views cannot establish provider retention or downstream handling.

## Proposed production controls

Before production use, define authenticated access and role-based permissions for customer documents and engineering traces. Redact unnecessary customer fields before capture, restrict trace exports, audit access, encrypt storage and define deletion schedules. Review provider data handling and approved search inputs. These are production considerations awaiting implementation and review.

## Validation and changed files

- Full deterministic/integrated regression suite: 185 tests passed (169 KYB and 16 base application tests). Existing tests include background execution, timeouts, navigation/reruns, manual review and recording replay. Local immutable benchmark snapshots were supplied from the original checkout for snapshot-dependent tests.
- After the final presentation adjustments, all 16 targeted demo tests passed again.
- Chrome browser checks exercised all three primary recorded scenarios: Spanish complete submission approved; matching-field altered document requested replacement; missing street address requested address evidence. Checked total timing, HIGH risk details, readable tracing, separate data boundaries and page overflow. Screenshots were captured separately.
- One affected demo recording was regenerated through genuine live execution: two model requests (CedarLens and CedarGuard), 12.204 seconds workflow elapsed, estimated API cost US$0.02386. CedarGuard returned HIGH, and the deterministic engine requested replacement. CedarLocate and CedarMatch were skipped. No unrelated live evaluations were run.
- Golden data, holdouts, historical receipts and historical evaluation artifacts were not edited. Prompts, models, scoring and verification policy were not changed. The demo-only input and recording are isolated from evaluation fixtures.

Modified implementation: `demo/state.py`, `demo/execution.py`, `demo/monitor.py`, `demo/workbench.py`, `demo/evidence.py`, new `demo/trace_views.py`, `demo_app.py`, and `display_text.py`. Updated tests: `tests/test_demo_ux.py` and new `tests/test_demo_final_refinements.py`. New receipt: `demo/recordings/altered-matching-v1.json`.

Limitations: the exact earlier 0.23-second difference cannot be tied to a particular execution without its timestamps. Fresh live validation was limited to the affected altered-document case; the other scenarios used genuine existing receipts and mocked execution regressions. Missing telemetry is reported as unavailable. Browser screenshots are local QA artifacts, not evaluation evidence. Proposed production data controls remain unimplemented.
