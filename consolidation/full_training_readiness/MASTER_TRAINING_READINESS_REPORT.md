# Master training readiness report

**Training readiness: BLOCKED for all three models. Training was not started.**

| Model | Original | Candidate | Corrected | Unchanged | Unresolved records/turns | Train | Validation | Held-out |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8B | 1800 | 1800 | 1800 format conversions; 375 prior accepted conversions | 0 | 1425 records / 1800 turn issues | 1440 | 180 | 180 |
| 4B | 900 | 900 | 450 | 450 | 45 missing fixture sources | 720 | 90 | 90 |
| 0.6B | 1800 | 1800 | 0 | 1800 | runtime provenance and tokenizer compatibility | 1440 | 180 | 180 |

All original records have a transformation manifest entry. The exact candidate split files are `DATASETS/MODEL/train.jsonl`, `validation.jsonl`, and `held_out.jsonl`, where MODEL is `8b`, `4b`, or `0_6b`. **None are approved training inputs yet.** The 8B candidates pass Pydantic structure but fail full semantic/runtime action compatibility. The 4B answers pass independent arithmetic but not source-table provenance. The 0.6B answers pass JSON schema and supplied-candidate grounding, while direct runtime validation returned {'provenance_invalid': 1800}. No split leakage was detected by exact prompt, exact record, normalized prompt, or group-key checks; the method does not prove absence of all semantic near duplicates.

Independent new acceptance tests: 27 passed, 0 failed, return code 0. The existing training-area suite returned code 1: 59 passed, 1 failed, 97 setup errors. Its checked-in reference EDA split/source blueprint mismatch is a real failure; many setup errors arise from pytest temporary-directory access on this machine. Structural dry-runs passed structure for all three models but exited blocked on eligibility and tokenizer checks. Full tokenizer dry-runs exited blocked because `transformers` and pinned tokenizer files are unavailable locally. The host has CPU-only PyTorch and no CUDA device. Thus the training pipeline is implemented but has **not** passed a model/tokenizer dry-run or training smoke run. Configurations are structurally checked, not hardware verified. Held-out evaluation suites contain only held-out records and no model results; evaluation runners are prepared, not executed on a model.

See `REMAINING_BLOCKERS.md`, model reports, `PROVENANCE_REPORT.md`, and `INDEPENDENT_TEST_RESULTS.json` for evidence and decisions. No model weights, historical configurations, original datasets, or prior remediation outputs were changed.
