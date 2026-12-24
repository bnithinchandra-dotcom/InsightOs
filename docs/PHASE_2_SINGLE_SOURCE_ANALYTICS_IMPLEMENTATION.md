# Phase 2 — Single-Source Deterministic Analytics

## Summary

Phase 2 enables the existing deterministic grouped-analytics engine to handle an explicitly requested aggregation over one selected dataset file, without a join. This closes the gap where chat could report inspection metadata but could not answer supported grouped questions from that dataset.

The chat path supports grouped row counts and sums only. It does not delegate numeric calculation to the language model. The selected dataset and file remain pinned through tool dispatch, and the result is checked against the selected source identity and requested operation before any values are presented.

## Implementation

- [`backend/app/multi_dataset_analytics.py`](../backend/app/multi_dataset_analytics.py): Allows one source for `execute_join_aggregation`, while preserving the previous two-source minimum for callers that do not explicitly opt in. Existing row and group limits remain active. A sum group with no valid numeric values is represented as `null`, not zero.
- [`backend/app/main.py`](../backend/app/main.py): The existing `POST /api/v1/analytics/multi-dataset/analyze` contract now accepts one to four sources and zero to three joins. The existing source loader still enforces owner access, file-to-dataset association, ready normalized data, object integrity, and normalization metadata validation. Join recommendations and dashboard definitions retain their multi-source requirements.
- [`backend/app/agent/tools.py`](../backend/app/agent/tools.py): Exposes the existing analytics tool for explicit grouped-count/sum requests only when selected dataset and file context are present. It enforces one source, no joins, and the selected file ID.
- [`backend/app/agent/runtime.py`](../backend/app/agent/runtime.py): Adds concise guidance for the bounded single-source grouped analytics capability.
- [`backend/app/agent/orchestrator.py`](../backend/app/agent/orchestrator.py): Recognizes explicit grouped count/sum requests, resolves exactly one category column (and one numeric metric for sums) from the verified inspection handoff, dispatches the existing analytics tool, and validates source IDs, table, source fingerprint, execution fingerprint, metric, result shape, group/evidence counts, and row coverage. Invalid results are not presented. Empty grouped results and missing/null categories are rendered explicitly.

No new endpoint, analytics service, persistence mechanism, or database schema was introduced.

## Regression coverage

Focused tests were added or extended in:

- [`backend/tests/test_multi_dataset_analytics_api.py`](../backend/tests/test_multi_dataset_analytics_api.py): One-source/no-join count and sum results, source provenance, missing values, invalid text sums, row/group limits, and preservation of join-recommendation/dashboard constraints.
- [`backend/tests/test_agent_orchestrator.py`](../backend/tests/test_agent_orchestrator.py): Deterministic chat handling for grouped count and sum, selected-file/source evidence, and refusal to return values for ambiguous or unsupported requests.
- [`backend/tests/test_agent_engine_tools.py`](../backend/tests/test_agent_engine_tools.py): Explicit-intent availability, selected dataset/file requirements, and rejection of mismatched-file or joined plans.

The targeted run also included runtime, buffered agent API, dashboard API, dashboard insights, and agent preparation regressions.

## Validation evidence

Command, run from `backend`:

```text
python -m pytest -q tests/test_agent_orchestrator.py tests/test_agent_engine_tools.py tests/test_multi_dataset_analytics_api.py tests/test_agent_runtime.py tests/test_agent_api.py tests/test_dashboard_api.py tests/test_dashboard_insights.py tests/test_agent_preparation.py
```

Result: **167 passed, 45 subtests passed, 765 warnings** in 10.98 seconds. Warnings were Pydantic and SQLAlchemy deprecations. No test in this command failed or was skipped.

The exact local acceptance CSV, `C:\Users\NITHIN\Downloads\archive (4)\Indian_Students_Data.csv`, was run through the shared deterministic analytics engine in memory. Its grouped outputs were compared with independent Python CSV/`Decimal` aggregates; both matched. No student-level rows or personal fields were printed:

- 19,955 rows and 10 columns.
- Zero blank cells and zero exact duplicate rows.
- Grouped `payment_status` row counts: authorized 1, captured 13,908, created 1, failed 6,041, refunded 4; counts total 19,955.
- Grouped `price` sums by `course_name`: Advance Excel 16,501,699; Google Sheets 8,182,500; Power BI 31,141,000; Python 32,053,000; SQL 28,475,000; Tally Prime 11,823,121. The group sums total 128,176,320.
- SHA-256: `ea55f1cb73f4d2955af856833781a6796eeed2bd43b888e8be8e9b981b0ba378`.

These are offline calculations against the local CSV, not a live upload-to-chat integration test. The chat regressions exercise the buffered agent/tool path with controlled in-memory tables and an unexpected-provider stub; no live model inference or database/object-store mutation was performed.

### Lint and type checking

The selected Python interpreter does not have Ruff installed (`python -m ruff` returned `No module named ruff`). No backend Ruff, mypy, or Pyright command is declared in the backend manifests/configuration inspected. No lint or static type-check result is claimed.

## Compatibility and scope

- Existing multi-source joins still require the same number of joins as sources minus one; the join and recommendation regression tests passed.
- Join recommendations and dashboard-definition validation continue to require multiple sources. Dashboard API and insight tests passed.
- The analyzer remains deterministic and bounded; no model role, model name, provider timeout/retry, queue/concurrency policy, or lifecycle setting was changed.
- Existing authentication, dataset ownership, selected-file scoping, normalized-source integrity checks, and source provenance contracts were retained.
- No migration, frontend change, dataset write, cleaning artifact, visualization generation, or dashboard persistence behavior was added in this phase.
- The worktree contained numerous unrelated modified and untracked files. They were not cleaned, restored, or otherwise intentionally altered by this work.

## Remaining limitations

- The supported conversational aggregate set is intentionally limited to grouped row counts and sums by one category, with an explicit column reference. Average, ranking, ungrouped totals, trends, forecast, arbitrary questions, and multi-dimensional grouping are not included.
- An end-to-end acceptance run through an authenticated live application with the uploaded CSV and persisted dataset metadata was not performed. That needs a test environment with the corresponding registered dataset/file and object storage; no live records were changed for this implementation.
- Cleaning, cleaned-artifact registration, chart/dashboard generation from a cleaned artifact, and reload persistence remain outside Phase 2.
