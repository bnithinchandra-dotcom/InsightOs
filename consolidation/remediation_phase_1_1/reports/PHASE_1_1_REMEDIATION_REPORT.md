# Phase 1.1 remediation report

## Validator contract

The proposed `insightos.orchestration.v1` envelope has exactly these top-level fields: `schema_version`, `intent`, `objective`, `ordered_steps`, `clarification`, `routing_handoff`, `execution_state`, `user_response`, and `tool_calls`. `tool_calls` is an explicit list of objects with exactly `name` and `arguments`. Names come from `TOOL_DEFINITIONS`; arguments are validated with each definition's Pydantic model. The runtime `SlimOrchestratorTurn` is validated separately. Proposed envelopes are never passed through the runtime model.

Completed actions require evidence passed out of band by the trusted backend caller: `{"source":"backend","actions":{"action":{"status":"completed","result_id":"..."}}}`. Model-authored `backend_evidence` is an invalid envelope field and cannot satisfy the evidence check. Callers must supply only backend results through this argument. Dependency cycles, routing, clarification, refusal, and queued states have separate checks. This validator is an acceptance artifact; it does not replace the production runtime parser.

## 8B reconciled counts

| Metric | Count |
|---|---:|
| Records | 1800 |
| Assistant turns | 2175 |
| Records with actual routing | 1410 |
| Assistant turns requiring actual routing | 1575 |
| Records with queued work | 15 |
| Assistant turns with queued work | 15 |
| Records with clarification | 585 |
| Records with refusal | 120 |
| Corrected records / converted turns | 375 / 375 |
| Unresolved records / turns | 1425 / 1590 |

The new unresolved turn register repairs 210 Phase 1 rows that marked safe assistant turns unresolved. Those 210 turns remain in unresolved records and were not converted or exported as separate corrected examples. The new register retains the original reason for every unresolved turn. All 375 converted turns were compared against their original intent, response, questions, refusal state, and non-assistant messages; the review found 0 questionable conversions. The semantic register remains available even when empty. Review checks are deterministic and do not establish external factual accuracy.

## 4B independent acceptance

All 900 source records and split assignments are preserved. The manifest distinguishes 450 corrected records from 450 unchanged records. Independent Decimal/ROUND_HALF_UP recalculation and exact answer replacement passed for 300 lifts and 150 Pearson coefficients. All 45 original fixtures remain explicitly marked missing. Embedded prompt values support arithmetic verification only; source-table provenance is not established.

## Examples and hashes

Before/after examples are in `../8b_acceptance/before_after_examples.json` and Phase 1's `4b_remediation/before_after_examples.json`. Per-file SHA-256 hashes and source/Phase 1 hash comparisons are in `PHASE_1_1_RESULTS.json`. Source and Phase 1 corrected JSONL hashes match their existing manifests.

## Tests and commands

`python -m pytest -q consolidation/remediation_phase_1_1/validator_repairs/test_validator.py consolidation/remediation_phase_1_1/8b_acceptance/test_8b_acceptance.py consolidation/remediation_phase_1_1/4b_acceptance/test_4b_acceptance.py` — 13 passed, 0 failed.

`python consolidation/remediation_phase_1_1/8b_acceptance/review.py`

`python consolidation/remediation_phase_1_1/4b_acceptance/audit.py`

`python consolidation/remediation_phase_1_1/reports/build_report.py`

## Remaining blockers and decisions

- **8B training blocked:** 1425 records need exact registered tool arguments or trustworthy backend execution/routing evidence. The 210 safe turns inside unresolved records still require record-level disposition. Source approval status is pending.
- **4B training blocked:** 45 original source fixtures are missing, so source-table provenance remains unverified; correction approval and governance remain outstanding.
- **Neither model is training-ready. No training was started or authorized.**
