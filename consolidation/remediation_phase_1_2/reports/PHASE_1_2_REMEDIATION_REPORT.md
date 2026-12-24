# Phase 1.2 remediation report

## Validator

The Phase 1.2 acceptance validator returns structured issues for malformed envelopes and nested values. It checks queued pending actions, refusal without forced clarification, routed and planned metadata, steps, actual registered tool names and Pydantic arguments, and out-of-band backend evidence. The actual runtime has separate `SlimToolProposal` and `SlimHandoffRequest(agent=data_intelligence)` contracts; conceptual specialist steps are not assumed to be registered tools. A tool proposal requires a workflow step, but no invented specialist-to-tool mapping is imposed. Production parsing was not changed.

## 8B record and turn disposition

Total source records: 1800; assistant turns: 2175; unresolved parent records: 1425.

| Turn disposition | Count |
|---|---:|
| recoverable_original | 375 |
| requires_backend_evidence | 15 |
| requires_tool_arguments | 1575 |
| safe_turn_extractable | 210 |

The 210 `safe_turn_extractable` turns remain inside unresolved parent conversations. Their sequence and surrounding context need review before any extraction. The 1575 routing turns lack exact tool arguments; the 15 queued turns lack backend acceptance/completion/error evidence. A model proposal is not a backend execution event. No turn is approved for training. The [turn register](../8b_record_resolution/RECORD_DISPOSITION_REGISTER.csv) and parent register retain every source turn and record, including original state and reason.

Unresolved reason counts: `{"Phase 1 converted no-handoff turn; source approval pending": 375, "actual_specialist_routing_missing_exact_tool_arguments": 1575, "queued_work_requires_backend_execution_evidence": 15, "safe turn in unresolved parent; sequence review required": 210}`. Queued turns are marked `proposal_only_unverified`; there is no verified backend acceptance, completion, or error reference in these sources.

## 4B identity and provenance

The [ID binding manifest](../4b_provenance/id_binding_manifest.json) binds each source and corrected row to the review-manifest ID by split and source ordinal, then compares by ID and content hash. The original JSONL does not contain native IDs, so identity cannot be proven independently of the review manifest. 450 corrected records (300 lifts, 150 Pearson coefficients) and 450 unchanged records passed independent arithmetic and answer checks. 45 original fixtures remain missing. The [provenance decision](../4b_provenance/PROVENANCE_DECISION.md) states the approval needed.

## Reproducibility and tests

Run `python consolidation/remediation_phase_1_2/reports/build_report.py` from the repository. Set `INSIGHTOS_DATASETS_DIR` to the directory containing `8b/` and `4b/` when needed. The builder verifies source, Phase 1, and Phase 1.1 hashes and fails on missing or mismatched inputs. It ran `C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe -m pytest -q C:\Users\NITHIN\Desktop\InsightOs2\consolidation\remediation_phase_1_2\acceptance_tests` with return code `0`: 19 passed, 0 failed; status `passed`. Exact output, SHA-256 values, and comparison results are in `PHASE_1_2_RESULTS.json`. Before/after examples are in `../8b_record_resolution/before_after_examples.json` and the preserved Phase 1 4B examples.

## Blockers and decisions

- 8B: exact tool arguments and trusted backend evidence are missing; 210 safe turns need parent-level context review; source governance remains pending.
- 4B: 45 original fixtures remain missing; native source IDs are absent; governance remains pending.
- Readiness: 8B `blocked`, 4B `blocked`. Training was not started or authorized.
