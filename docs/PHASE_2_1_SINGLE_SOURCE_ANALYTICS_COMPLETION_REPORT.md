# Phase 2.1 — Single-Source Analytics Completion Report

## Acceptance assessment

The Phase 2.1 operations are implemented and pass the focused regression suite. The broader backend suite passes with one pre-existing pinned model-bundle contract test excluded. The unfiltered suite is **not green**: that test fails because the checked-in bundle's schemas for `analyze_multiple_datasets` and `run_monthly_forecast` differ from the current published tool schemas. Phase 2.1 does not modify either published schema or the pinned model bundle.

No authenticated live application run, live Ollama inference, service restart, or uploaded-file chat acceptance run was performed. Chat routing was tested with a controlled in-memory registry and unexpected-provider stub; the API was tested through authenticated test clients and the existing source loader contract.

## Initial repository state

- Worktree: `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`.
- Branch: `integration/langgraph-acceptance`.
- HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`.
- No staged files were reported. The checkout already contained extensive modified and untracked files from earlier work, including the Phase 2 report and implementation. They were preserved. The baseline HEAD was not used to reset or restore the tree.
- The Phase 2 report documented working grouped row counts and sums over one selected normalized file. The implementation, routing, and relevant tests matched that state.

## Files changed for Phase 2.1

| File | Change |
| --- | --- |
| `backend/app/multi_dataset_analytics.py` | Added bounded deterministic overview, null, duplicate, numeric, distribution, and date operations alongside the existing aggregation engine. |
| `backend/app/main.py` | Added a single-source request and API route using the existing authenticated normalized-source loader and result bound. |
| `backend/app/agent/tools.py` | Added an internal single-source tool with selected dataset/file checks. It is not added to the model's published `TOOL_DEFINITIONS` contract. |
| `backend/app/agent/orchestrator.py` | Added explicit intent and column resolution, pinned-file routing, result/provenance checks, and deterministic presentation. |
| `backend/app/agent/runtime.py` | Updated single-file capability guidance. No model setting, role, timeout, queue, or provider behavior changed. |
| `backend/tests/test_single_source_analytics.py` | Added independent CSV comparisons and synthetic edge cases. |
| `backend/tests/test_agent_orchestrator.py` | Added chat routing, source pinning, ambiguity, invalid provenance, and verified-date regressions; updated two old unsupported expectations to safe clarification. |
| `backend/tests/test_agent_engine_tools.py` | Added internal-tool intent and file-scope checks. |
| `backend/tests/test_multi_dataset_analytics_api.py` | Added authenticated API/source-loader regression. |

## Architecture and behavior

The orchestrator resolves the unique ready file from the selected dataset, validates the inspection handoff identity, and pins the dataset ID, file ID, table index, and source fingerprint. It resolves explicit operations and exact column references against that verified handoff. Ambiguous, absent, nonnumeric, or unverified date columns produce clarification without values. The internal tool calls a new API route that reuses `_load_multi_dataset_sources`, including ownership, file association, normalized metadata, object-integrity, and source-size checks. The deterministic function is in the existing analytics module; no generated SQL, user code, or model calculation is used.

The result contains source identity, operation parameters, deterministic values, and an execution fingerprint over the returned payload. Before presentation, the orchestrator checks the pinned source and request, recomputes that fingerprint, and validates operation-specific result shape, counts, percentages, and row coverage. Invalid provenance withholds the values. Existing grouped count/sum requests continue through the Phase 2 path; existing multi-source joins and their recommendation/dashboard source requirements remain unchanged.

Supported operations:

- Overview: row and column counts, column names, Arrow detected types, and clearly labeled inferred classifications.
- Missing values: Arrow null counts for every column and percentages using all rows as the denominator, with zero-row percentages defined as zero. Literal strings such as `N/A` are not treated as null.
- Duplicates: exact repeated rows beyond the first occurrence; percentage uses all rows. No records are changed.
- Ungrouped numeric sum, average, minimum, and maximum: only verified Arrow numeric columns; null and nonfinite numeric values are excluded; no valid values returns `null`. Existing JSON numeric formatting is retained.
- Top-N categorical distribution: N from 1 through 100, descending count with stable `repr` tie ordering. Nulls are excluded from ranking but included in the all-row percentage denominator and reported separately.
- Date range and monthly row counts: only verified Arrow date/timestamp columns; chronological month order; nulls reported. No ambiguous text date is parsed.

The selected-file chat path requires a unique ready file. It does not infer business aliases when several column names may fit; the user must name a column. This conservative resolution can require clarification for phrases such as “course categories” when the physical column is named `course_name`.

## Read-only CSV regression evidence

File: `C:\Users\NITHIN\Downloads\archive (4)\Indian_Students_Data.csv`.

SHA-256: `ea55f1cb73f4d2955af856833781a6796eeed2bd43b888e8be8e9b981b0ba378`.

Schema: 19,955 rows; 10 columns: `srno`, `order_id`, `student_name`, `payment_date`, `course_name`, `price`, `payment_status`, `payment_id`, `email`, `state`. No student-level values were printed or included in this report.

Independent Python `csv`/`Decimal` calculations were compared with an in-memory Arrow table passed to the deterministic engine:

| Measurement | Independent expected | Engine result |
| --- | ---: | ---: |
| Rows / columns | 19,955 / 10 | Match |
| Missing cells in each of 10 columns | 0 (0%) | Match |
| Duplicate rows beyond first | 0 (0%) | Match |
| `price` sum | 128,176,320 | Match |
| `price` average | 6,423.268353796041092458030569 | Match within JSON float formatting |
| `price` minimum / maximum | 2,500 / 9,500 | Match |
| Top five `course_name` counts | Tally Prime 3,379; Python 3,374; SQL 3,350; Advance Excel 3,301; Power BI 3,278 | Match |
| Grouped `payment_status` counts | authorized 1; captured 13,908; created 1; failed 6,041; refunded 4 | Match |
| Grouped `price` sums by `course_name` | Advance Excel 16,501,699; Google Sheets 8,182,500; Power BI 31,141,000; Python 32,053,000; SQL 28,475,000; Tally Prime 11,823,121 | Match |

`payment_date` is text with ambiguous day/month formatting. The engine therefore does not parse it as a verified date column. Date range and monthly grouping were tested with synthetic Arrow `date32` data, including nulls and chronological ordering. No date statistic is claimed for the CSV.

Synthetic tests also cover empty and single-row tables, nulls, repeated rows, negative and zero numeric values, text rejected as numeric, equal-frequency category ties, high cardinality, invalid N, absent columns, unsupported date types, and invalid provenance. The chat tests cover selected-file mismatch, ambiguous columns, grouped regression, and the normal unexpected-provider boundary.

## Validation

Commands were run from `backend` unless noted:

| Command | Result |
| --- | --- |
| `python -m pytest -q tests/test_single_source_analytics.py tests/test_agent_orchestrator.py tests/test_agent_engine_tools.py tests/test_multi_dataset_analytics_api.py tests/test_agent_runtime.py tests/test_agent_api.py tests/test_dashboard_api.py tests/test_dashboard_insights.py tests/test_agent_preparation.py` | **178 passed, 0 failed, 0 skipped, 0 deselected; 56 subtests passed; 780 warnings.** |
| `python -m pytest -x -q tests --disable-warnings` with workspace-local `TEMP`/`TMP` | **640 passed, 4 skipped, 1 failed** at the pinned model-bundle schema test; 570 subtests passed. |
| `python -m pytest -q tests --disable-warnings -k 'not test_pinned_bundle_matches_model_tools_contracts_and_benchmark'` with workspace-local `TEMP`/`TMP` | **1,224 passed, 4 skipped, 1 deselected, 0 failed; 746 subtests passed; 2,700 warnings.** |
| `python -m compileall -q app/multi_dataset_analytics.py app/main.py app/agent/tools.py app/agent/orchestrator.py app/agent/runtime.py` | Passed. |
| `python -m pytest -q tests/test_agent_orchestrator.py::OrchestratorTests::test_new_single_source_questions_use_pinned_deterministic_tool --disable-warnings` after the final overview-label edit | **1 passed, 9 subtests passed, 1 warning.** |
| Scoped `git diff --check` for the eight tracked Phase 2.1 code/test files | Passed. |
| `python -m ruff --version` | Unavailable: `No module named ruff`. No static type-check result is claimed. |

Warnings in the focused run were existing Pydantic and SQLAlchemy deprecations and pytest cache write warnings. The broader run used suppressed warning detail; its 2,700 warnings were counted. Its first unfiltered attempt in the sandbox failed on Windows temporary-directory permissions. Repeating with workspace-local `TEMP` and `TMP` under an approved unsandboxed command resolved that environment issue. The temporary directory was removed afterward.

The remaining broad-suite failure is genuine. A direct name-by-name comparison found no added or removed published tools, but the pinned bundle's stored schemas differ from current `analyze_multiple_datasets` and `run_monthly_forecast` schemas. Those differences predate this Phase 2.1 edit and concern the model bundle and existing tool contracts, which are outside the authorized scope. The failure is not classified as a temporary-directory issue.

## Compatibility, limits, and scope

The focused suite includes Phase 2 grouped analytics, multi-source API and join checks, dashboard API/insights, agent runtime/API, and preparation regressions. The broader run covers the remaining backend tests, including authentication and account isolation. The Phase 0.1 greeting path and buffered chat path were not changed and their relevant tests passed. No live authenticated application workflow was claimed.

No cleaning/preprocessing implementation, dashboard generation/editing, persistence, upload architecture, frontend, database schema/migration, model setting, timeout, streaming, service, or unrelated file was intentionally modified for this phase. No commit, push, rebase, reset, or service restart occurred.

**Verdict:** Phase 2.1's scoped functionality and relevant regressions pass. Unfiltered repository-wide acceptance remains blocked by the pre-existing pinned model-bundle schema test. The CSV cannot support verified date statistics without an explicit, validated date format.
