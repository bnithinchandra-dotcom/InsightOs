# Phase 3A.4 live application acceptance

December 22, 2026. **BLOCKED for live authenticated acceptance.** The requester reported that their browser displayed the signed-in Chat uploads workspace with 10 datasets. Browser automation returned an empty inventory. The reported workspace state was not independently observed, and the existing session was left untouched.

## Repository and live infrastructure

The root was <local home>/Desktop/InsightOs2, branch insightos-2, HEAD b63b128. Git reported 41 tracked changes and 663 visible untracked entries in its default short-status output. Git emitted permission warnings for several pre-existing directories, so those counts are not an exhaustive file inventory. Existing work was preserved. No production services were restarted, and no production records, credentials or sessions were accessed or changed.

| Check | Status | Evidence |
|---|---|---|
| Vite page and execution module | PASS | GET / and /src/execution.js returned 200 on port 5173 |
| Vite API proxy and backend | PASS | GET /health through the proxy returned 200 |
| Original infrastructure | PASS | Docker reported backend, worker, PostgreSQL, Redis and MinIO healthy. Redis PING succeeded and MinIO readiness returned 200. |
| Login route wiring | PASS | POST /api/v1/auth/login with an empty JSON object returned 422. No credentials were submitted. |
| Unauthenticated access controls | PASS | Workspace profile, projects, and conversations returned 401 without a session. |
| Authenticated workspace, identity, history and project navigation | BLOCKED | The application tab and its session were unavailable to automation. |
| Dataset details, schema, row counts, preview, summaries and persisted results through the UI | BLOCKED | No authenticated browser connection. |
| Browser reload, console and browser-network inspection | BLOCKED | No authenticated browser connection. Direct HTTP probes were used for the reachable routes. |
| Live EDA and agentic analysis against existing data | BLOCKED | Live UI could not be exercised. Write-oriented verification uses isolated fixtures. |
| Intel UHD execution and live cold/warm inference | BLOCKED | Read-only preflight measured 2.02 GiB available against 6.87 GiB required. |

The installed qwen3:8b tag matched Q4_K_M and digest 500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41. Ollama had no resident models. No inference was dispatched and no offload was attempted. Actual TTFT, planner decisions across the four model roles, and GPU layer execution remain unverified.

## Defects, fixes and scope

No live defect was reproduced by the HTTP probes. No application code was changed and no new regression tests were added for this phase. Isolated fixtures cover deterministic P90 and correlations, EDA validation and persistence, idempotency, owner-scoped replay, and checkpoint recovery. Their results are separate from browser acceptance.

## Commands

From the repository root:

    git rev-parse --show-toplevel
    git branch --show-current
    git rev-parse --short HEAD
    git status --short
    git status --porcelain=v1 -uno
    docker ps --format '{{.Names}} {{.Status}}'
    curl.exe -sS -o NUL -w '%{http_code}' http://127.0.0.1:5173/health
    curl.exe -sS -o NUL -w '%{http_code}' -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:5173/api/v1/auth/login
    .venv/Scripts/python.exe backend/scripts/benchmarks/qwen3_ttft_benchmark.py
    $suite='agent_model_router','agent_model_lifecycle','agent_runtime','slim_orchestrator','request_workflow','langgraph_orchestrator','qwen3_ttft_benchmark','qwen3_live_benchmark','agent_engine_tools','agent_streaming_integration','eda','hardening','preprocessing_api','multi_dataset_analytics_api','agent_api','eda_api','multi_dataset_analytics'
    $files=$suite | ForEach-Object {"backend/tests/test_$_.py"}
    .venv/Scripts/python.exe -m pytest -q $files -p no:cacheprovider --tb=line
    .venv/Scripts/python.exe backend/scripts/run_disposable_postgres_tests.py

From frontend:

    npm.cmd test -- --configLoader native --pool threads
    $build=Join-Path $env:TEMP ("insightos-phase3a4-build-"+[guid]::NewGuid())
    npm.cmd run build -- --configLoader native --outDir $build

## Test results

- Expanded backend suite PASS. 611 tests and 147 subtests passed, one skipped, zero failures. The suite includes the previous baseline plus EDA API and multi-dataset analytics coverage. It emitted 1,846 warnings.
- Frontend PASS. 142 tests in 19 files passed. The production build passed with 262 modules transformed and wrote to a fresh Windows temporary directory.

The final proxied health request still returned healthy. A worktree-wide git diff --check reported whitespace in pre-existing planner changes. This phase left those files in place. The report is the only new workspace deliverable.

- Disposable PostgreSQL PASS. All 27 admission, persistence and LangGraph recovery tests passed in 91.03 seconds. The test migrations targeted the disposable database.

## December 24 continuation — dataset pipeline and live EDA

**PASS** for the supported dataset 13 browser-to-EDA path and saved result restoration. **BLOCKED** for numeric correlation and robust anomaly execution on this dataset's current normalized schema. Full application acceptance remains open.

### Dataset inspection

Playwright resumed the dedicated **InsightOS Testing** Chrome profile. The [Project Workspace](http://127.0.0.1:5173/#project-workspace?projectId=3&conversationId=75) showed **Chat uploads** (project 3, conversation 75) and 10 dataset entries. The [dataset library](http://127.0.0.1:5173/#datasets?projectId=3&datasetId=13) showed **Indian_Students_Data.csv**, dataset and file 13.

| Check | Status | Evidence |
|---|---|---|
| Dimensions | PASS | The UI showed 19,955 rows. Backend parsing, the persisted profile, normalized table metadata, and the live preview agreed on 19,955 rows and 10 columns. |
| Schema and missing values | PASS | All columns were Arrow strings, in order: `srno`, `order_id`, `student_name`, `payment_date`, `course_name`, `price`, `payment_status`, `payment_id`, `email`, and `state`. Every column recorded zero nulls and zero empty values. The UI preview matched the normalized schema's column order. |
| Full-row duplicates | PASS | The profiler's full-row fingerprint count hit its tracking limit. Its exact per-column count reported 19,955 distinct, non-missing `srno` values over 19,955 rows. Because `srno` is part of every row and is preserved by verified normalization, the full-row duplicate count is zero. |
| Sample records | PASS | Three redacted preview projections matched the UI. Fields are `srno`, `course_name`, `price`, and `payment_status`. Values were `1 / Google Sheets / 2500 / captured`, `2 / Tally Prime / 3499 / captured`, and `3 / Advance Excel / 4999 / failed`. |
| Source and normalized metadata | PASS | CSV used UTF-8 with BOM handling, comma delimiter, and header row 1. One ready Zstandard-compressed Parquet table, index 0, 885,203 bytes. Normalization pipeline version 1 passed validation. The EDA result verified the artifact checksum, schema and row count. Artifact SHA-256 was `487cde23450029316af2c07f2b96a96a5062f4ed58a8a7e059f742357c1abf39`. Fresh normalization was **NOT TESTED** because the ready artifact already existed. |

### EDA execution and persistence

The EDA list returned HTTP 200 with zero records before execution. Source inspection showed that the POST can create an EDA record and reuses a completed result for the same source and configuration unless recomputation is requested. Playwright submitted **Run EDA** once for `price`, without recomputation. The owner-scoped FastAPI endpoint returned HTTP 200, status `Completed`, analysis **18**, and 19,955 analyzed rows. The browser-rendered result matched the POST response. GET `/api/v1/datasets/13/files/13/eda/18` returned HTTP 200 with the same result.

| Check | Status | Evidence |
|---|---|---|
| Dataset profiling and descriptive statistics | PASS | The persisted profile gave price minimum 2,500, maximum 9,500 and mean 6,423.268353796041. EDA used the string schema and returned complete value frequencies. Interpreting those labels numerically for an independent check reproduced the mean and gives median 8,500. The stored profile did not report a median. |
| Missing values and distribution | PASS | Price EDA counted 19,955 non-null rows, zero nulls and zero empty strings. Frequencies were 9,500 × 6,652, 3,499 × 3,379, 8,500 × 3,350, 4,999 × 3,301, and 2,500 × 3,273. They sum to 19,955 without truncation. |
| Numeric correlation | BLOCKED | This EDA engine selects numeric Arrow columns for correlations. The normalized table has zero. No correlation run was submitted. |
| Robust anomaly detection | BLOCKED | The browser's read-only suitability check returned HTTP 200, `unsuitable`, an empty candidate list, and `No numeric column is available.` The UI offered no screening action. |
| Reload and reopen | FAIL before fix, PASS after fix | Originally a full browser reload and reopening Advanced dataset tools lost the rendered result even though analysis 18 remained available via GET. After the fix the same browser steps restored it, with metrics matching the backend. The list still contained exactly one record, ID 18. The browser sent zero EDA POSTs during the retest. |

The frontend previously kept the POST result only in React state. Advanced dataset tools now read existing EDA history and retrieve the latest completed univariate result for the selected dataset. Before rendering, the UI checks that the stored result's normalized artifact checksum matches the current file. The regression tests verify GET-only restoration, skipping a newer failed run, and hiding a stale result.

### Browser console and network

- **PASS** for authenticated reload. The earlier console recorded `GET /api/v1/workspace/profile` returning 401. Authenticated requests later returned 200. The 401 did not recur on observed full reloads, and the original request's authentication state was unavailable. Source inspection confirmed that initialization reads the existing session, a 401 clears application session state, and there is no automatic token refresh route. The backend session lifetime is eight hours.
- **PASS** for canceled GET recovery. The Vite development build reproduced `net::ERR_ABORTED` followed by 200 for profile, project, dataset-list and preview GETs. React Strict Mode replays mount effects in development, and those effects abort the first requests during cleanup. Session initialization and the dataset workspace separately request the profile. The final trace also includes explicit Playwright GETs for evidence, which duplicate the UI's history and detail GETs. The browser submitted EDA once.
- **PASS** for the expected missing-supervised-result path. The final reload logged one console error and zero warnings. `GET /api/v1/analytics/ml/supervised?dataset_id=13&file_id=13` returned 404 because the endpoint uses that status when no supervised evaluation exists. The frontend handles that absence and EDA remained available.

### Regression and remaining scope

- **PASS** for the targeted frontend suites. DataWorkspace, SessionGate and ProjectWorkspace passed all 18 tests, including both new restore cases.
- **PASS** for the isolated backend EDA engine and API suites. 89 tests and 26 subtests passed with 456 warnings. The first sandboxed run hit Windows temporary-directory permission errors. The successful rerun used the tests' SQLite and fake storage fixtures outside the sandbox.
- **PASS** for frontend lint and scoped whitespace checks. Lint reported existing warnings in other frontend files.
- **BLOCKED** for live numeric correlation and anomaly runs on this string-only artifact. **NOT TESTED** for fresh normalization or a separate numeric fixture through the live browser. Backend fixture coverage does not establish browser acceptance for those paths.

No dataset files were modified. Analysis 18 was the only new EDA record. Existing infrastructure and prior results were preserved.

### December 24 chat-to-dashboard browser acceptance

Playwright used the existing authenticated **InsightOS Testing** profile to select **Dataset1_Cleaned.xlsx** (dataset and file 27) and created one [test conversation](http://127.0.0.1:5173/#project-workspace?projectId=3&conversationId=76). Both chat POSTs returned HTTP 200. The conversation GET returned HTTP 200 and contained both assistant turns. No existing dataset, conversation or dashboard was edited.

| Check | Status | Evidence |
|---|---|---|
| Data question delivery and persistence | PASS | Conversation creation returned 201. The data question returned 200, workflow `8431895c3e250cecba6930f8264f1dee`. Assistant message 229 was persisted. |
| Data question correctness | FAIL | Asked for Sheet1 row and column counts and total Quantity. Chat answered 100 rows, 5 columns and 12,345 units. Normalized metadata reports 1,000 rows and 12 columns. Persisted EDA analysis 17 reports total Quantity 3,008. The turn was routed to `everyday_chat` with no tools or structured evidence. The dataset-question patterns in the working-tree classifier omit this row-count and total phrasing. |
| Dashboard generation and reload | PASS | Chat routed the follow-up to `dashboard` and persisted a successful `automatic_dashboard` result (assistant message 231). The [saved dashboard](http://127.0.0.1:5173/#dashboards?dashboardId=766f9670b77284631d1d43a6017b6799) opened through chat, returned 200 from its detail API, and rendered after a full reload. It showed 1,000 orders, 3,008 units and revenue of 1,346,600. |
| Requested title and chart selection | FAIL | Dashboard saved as **Payments dashboard**, instead of **Phase 3A.4 Chat Acceptance**. Revenue by category appeared, but the requested quantity-by-region chart was absent. The refreshed dashboard showed quantity by product. The working-tree automatic dashboard implementation chooses a fixed title. |
| Dashboard quota text | FAIL | The UI displayed `4 of 5 dashboard generations available in this rolling -day period.` The quota API returned 200 and included `cooldown_hours: 3` but no `window_days`, which the UI interpolates. |
| Browser errors during chat submission and dashboard reload | PASS | Playwright recorded zero console errors and zero warnings in these steps. The two message POSTs, saved conversation GET and dashboard detail GET returned 200. |

This browser pass created one test conversation and one new dashboard. It recorded the chat and dashboard defects without changing the application implementation.
