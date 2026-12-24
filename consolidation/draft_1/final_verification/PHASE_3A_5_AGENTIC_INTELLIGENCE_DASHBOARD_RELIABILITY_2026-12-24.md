# Phase 3A.5 agentic intelligence and dashboard reliability

December 24, 2026. The two original Phase 3A.4 browser reproductions **PASS** on the updated application. The tested direct-measurement and explicit bar-chart paths are distinct from open-ended model-led analytics and presentation. The latter have a narrower verification scope in this report.

## Initial state

Branch `insightos-2` at `b63b128`. The worktree already contained tracked edits and untracked work across agent orchestration, analytics, frontend, and earlier acceptance evidence. The existing Phase 3A.4 report records the failing turns in conversation 76. Prior datasets, conversations, dashboards and EDA records were retained. No commits, pushes, database migrations on live storage, or changes to model assignments. The local bind-mounted backend was restarted to load Python changes. The frontend proxy reported transient HTTP 502 while it was starting, followed by HTTP 200 from `/health`.

## Architecture and implementation

| Path | Root cause | Change |
|---|---|---|
| Dataset chat | The everyday-chat classifier recognized analysis verbs and several open-ended dataset questions but missed the exact counts-and-total wording. Workflow 76 routed the prompt to `everyday_chat` and persisted model prose with no tool evidence. | The classifier recognizes common scoped measurement questions. The durable request graph resolves supported counts, sums, averages and grouped measurements against the current owner-authorized normalized Arrow table. The result records dataset, file, table and artifact identity. Exact measurements are rendered directly, with no model rewriting. Unsupported numeric types, missing fields and unavailable sources produce a grounded error. |
| Dashboard | Automatic dashboard generation computed a default source-grounded report and chose a fixed title. The presentation step could reorganize available candidates, but could not create a missing deterministic quantity-by-region aggregation. | Explicit title and supported grouped bar instructions are resolved against the authorized schema. The backend calculates totals or averages, validates chart candidates using the existing visualization validator, and retains the requested chart fields through presentation. The existing durable save step binds the dashboard to its conversation, file and source. Unsupported recognized chart, filter or formatting requests are rejected before save. |
| Quota label | React interpolated `window_days` even though the live quota API returned `cooldown_hours` and omitted that field. | The UI renders the count on its own when the window is absent and gives an unavailable status when the counts are absent. It retains the window display when the API provides it. |

The browser submits through `ConversationComposer` and `ConversationWorkspace`. FastAPI validates conversation ownership, binds the request to the selected file, admits it, and invokes the durable LangGraph in `request_workflow.py`. This is the live path evidenced by the persisted route metadata. The direct measurement step uses the same authorized source loader used for deterministic analytics. That loader validates source and normalized artifact identity before exposing the table. The durable graph persists the response and its structured evidence. The existing slim orchestration, model router, tool registry, EDA validation and specialist stages remain in place for other analysis requests.

For dashboards, the durable graph reserves quota, calculates candidates from the verified table, rechecks the file fingerprint at presentation, and commits the validated snapshot through the existing owner-scoped save and replay boundary. The frontend reads that snapshot to render measurements and charts. The hard-coded title and candidate limitation were in the backend, while the missing quota window was a frontend contract mismatch.

### Numeric schema

The CSV parser and `normalization._arrow_type` intentionally preserve CSV, TSV and XML fields as strings. Dataset 13's uploaded CSV, parser metadata and persisted Parquet schema therefore agree. Its profiling code can summarize parseable numeric text without assigning it a numeric Arrow type. Pearson and robust anomaly execution require typed numeric columns. Inferring types from ambiguous text would need a column-level source schema policy and validation for identifiers, leading zeros, locale, dates, nulls and precision. No implicit conversion or rewrite was performed. The existing normalization regressions exercise preservation on disposable fixtures. Dataset 27 has typed numeric measures and was used for the live correction.

## Authenticated Playwright results

The actual Chrome profile was **InsightOS Testing**. Both prompts ran in one new [Project Workspace conversation](http://127.0.0.1:5173/#project-workspace?projectId=3&conversationId=77), with dataset and file 27 selected.

| Check | Status | Before → after |
|---|---|---|
| Original dataset question | PASS | 100 rows, 5 columns and 12,345 units via `everyday_chat` → **1,000 rows, 12 columns, 3,008 units** via `data_intelligence`. Workflow `add6b9994b936075a074147af5c2e724`, assistant message 233. The saved `dataset_measurements` result includes dataset/file 27, table index 0, and normalized artifact SHA-256 `f839ca90237dff7e88cd6efa6853bbe5def013a52ccff37b598d41251aeb15b1`. |
| Original dashboard prompt | PASS | **Payments dashboard**, quantity by product → **Phase 3A.4 Chat Acceptance**, two requested bar charts, sum of **Quantity by Region** and sum of **Total Price by Category**. Regional quantities were West 733, South 726, East 715, North 702, Unknown 132. Revenue, orders and units remained 1,346,600, 1,000 and 3,008. |
| Dashboard persistence | PASS | [Saved dashboard](http://127.0.0.1:5173/#dashboards?dashboardId=2e9ea675d4b89c2a9153957a08b338ed) returned HTTP 200. Revision 1 is bound to conversation 77 and dataset/file 27. After a full reload, both charts, the exact title and expected KPIs rendered. The quota line was `3 of 5 dashboard generations available.` |
| Invalid dimension | PASS | An explicit bar chart grouped by `MissingDepartment` returned `dashboard_instructions_invalid` with a clear message. The dashboard inventory was identical before and after. |
| Prior EDA | PASS | Existing dataset 13 analysis 18 remained readable with HTTP 200 and 19,955 analyzed rows. |
| Reload console | PASS | Zero errors or warnings on the dashboard reload and invalid-dimension checks. The chat-history and dashboard detail requests returned HTTP 200. |

Persisted full graph invocation timings were **12,953 ms → 355 ms** for the original question and **651 ms → 582 ms** for the dashboard. These are single-run observations and exclude browser and cold-service startup overhead. The dashboard inventory contained exactly one entry with the requested title. The live record reported presentation planning `disabled`. The exact chart instructions were validated on the backend. Live model-led presentation, live specialist execution for broader data questions, and cold/warm model performance were **NOT TESTED** in these reproductions.

## Verification commands

- `.venv/Scripts/python.exe -m pytest -q <20 relevant backend suites> -p no:cacheprovider --tb=short` — **PASS**, 688 passed, one skipped, 156 subtests passed, 1,846 warnings. New request-graph tests cover exact measurements, missing and unauthorized sources, and nonnumeric measures without invoking the model. Initial failed runs exposed a chart candidate mapping error and missing session/history behavior in the test fixture. Both were corrected before this run.
- `npm.cmd --prefix frontend test -- --maxWorkers=2` — **PASS**, 145 tests across 19 files. The initial default-worker run had two timeouts under contention. The rerun passed without changing expectations.
- `npm.cmd --prefix frontend run build -- --outDir <fresh temporary directory>` — **PASS**, 262 modules transformed.
- `npm.cmd --prefix frontend run lint` — **PASS**, nine existing warnings in other frontend code.
- `.venv/Scripts/python.exe backend/scripts/run_disposable_postgres_tests.py` — **PASS**, 27 tests against a disposable PostgreSQL 16 database.

The prior Phase 3A.4 acceptance report recorded 611 backend tests and 147 subtests, 142 frontend tests, and 27 disposable PostgreSQL tests. This backend run adds everyday chat, automatic dashboard, and normalization coverage. The production build again transformed 262 modules. The final health request returned HTTP 200. Scoped `git diff --check` still reports a trailing blank line in pre-existing changes to `test_everyday_chat.py`.

## Changed files

- `backend/app/agent/dataset_measurements.py`, `everyday_chat.py`, `request_workflow.py` and `automatic_dashboard.py`
- `backend/tests/test_everyday_chat.py`, `test_request_workflow.py` and `test_automatic_dashboard.py`
- `frontend/src/Dashboards.jsx` and `Dashboards.test.jsx`

## Remaining scope

- **BLOCKED** for numeric EDA on dataset 13 until an explicit typed source schema is available. CSV inference and backfill were not performed.
- **NOT TESTED** for every prompt variant, sheet selection, dashboard type, display format, and filter combination. The explicit chart compiler supports grouped bar and horizontal-bar totals and averages. Recognized unsupported specifications are rejected.
- **NOT TESTED** for live model-led orchestration, analytics specialist and presentation specialist behavior beyond the current deterministic path. No model assignment, authentication, admission, or quota setting was changed.
