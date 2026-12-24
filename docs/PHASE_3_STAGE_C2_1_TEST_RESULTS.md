# InsightOS Phase 3 Stage C2.1 test results

## Round 2 correction verification

Focused correction command:

```powershell
python -m pytest backend/tests/test_agent_stream_test_migration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py::AgentProviderTests::test_marked_legacy_stream_test_reply_and_prompt_are_excluded_from_history backend/tests/test_agent_streaming_integration.py -q
```

Result:

- **83 passed**
- **77 subtests passed**
- **0 failed**

Full backend command:

```powershell
python -m pytest backend/tests -q
```

Result:

- **1198 passed**
- **4 skipped**
- **724 subtests passed**
- **0 failed**

## Independent audit correction runs

The focused tests exercise the production route, in-memory SQLite persistence, a concrete provider over mocked HTTP, and the real account ledger. The scratch revision tests exercise upgrade and guarded downgrade. Live integrations were disabled for the regression and full-suite commands.


| Current correction run | Passed | Passing subtests | Skipped | Failed |
| --- | ---: | ---: | ---: | ---: |
| Focused provider, route, and scratch migration | 79 | 60 | 0 | 0 |
| Related backend regression | 257 | 88 | 0 | 0 |
| Full backend, approved rerun | 1194 | 707 | 4 | 0 |

The approved full run took 75.24 seconds. It skipped the dedicated PostgreSQL/MinIO test at line 86 of test_postgres_minio.py and three live LangGraph PostgreSQL cases at lines 450, 460, and 470 of test_langgraph_postgres_integration.py. These require dedicated services or a live test DSN. The mock HTTP and scratch SQLite runs do not establish live Ollama or PostgreSQL behavior.

Repository verification counted 76 modified tracked paths and 56 untracked paths after the correction. Compared with the initial snapshot, 13 existing dirty paths changed within scope, four paths entered the status listing, and every other path kept its SHA-256. The independent report retained SHA-256 `D8388B382D44AE868D1846FF95599BA5AF9E41495D612C47BA9F3261EDFD9265`.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
& ../InsightOs-acceptance-env/Scripts/python.exe -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_stream_test_migration.py -q --tb=short -rs -p no:cacheprovider --disable-warnings

$env:INSIGHTOS_RUN_INTEGRATION='0'
$env:INSIGHTOS_TEST_POSTGRES_DSN=''
$testTemp=(New-Item -ItemType Directory -Path ("backend/artifacts/c2-1-audit-pytest-"+[guid]::NewGuid().ToString('N'))).FullName
$env:TEMP=$testTemp
$env:TMP=$testTemp
& ../InsightOs-acceptance-env/Scripts/python.exe -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_stream_test_migration.py backend/tests/test_agent_api.py backend/tests/test_agent_runtime.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_model_router.py backend/tests/test_agent_token_budgets.py backend/tests/test_account_model_budget.py backend/tests/test_workflow_execution.py backend/tests/test_workspace_api.py backend/tests/test_hardening.py -q --tb=short -rs -p no:cacheprovider --disable-warnings

# Use a fresh checkout-local scratch directory for the full run.
$testTemp=(New-Item -ItemType Directory -Path ("backend/artifacts/c2-1-audit-pytest-"+[guid]::NewGuid().ToString('N'))).FullName
$env:TEMP=$testTemp
$env:TMP=$testTemp
& ../InsightOs-acceptance-env/Scripts/python.exe -m pytest backend/tests -q --tb=short -rs -p no:cacheprovider --disable-warnings
```

The first sandboxed full run produced temporary-directory permission errors and was stopped after the approved rerun completed. A diagnostic run with the same command plus `--maxfail=1` stopped at the first Windows `PermissionError` in `test_benchmark_validation_rejects_reference_mismatch`. It reported 298 passed, 170 passing subtests, 1 skipped and 1 failed. The full verification command was rerun with execution approval and the same disabled live fixtures.

All 150 Python files under `backend/app` and `backend/tests` compiled in memory using Python's `compile` on each file. `git -c core.whitespace=cr-at-eol diff --check` passed with existing line-ending conversion notices. This checkout has no configured backend application lint or type-check command. Frontend code was outside the correction scope.

Earlier during development, the refreshed existing focused suite passed 52 tests. Two intermediate expanded runs failed on a new test's buffered router invocation and then an incorrect fixture attribute. Subsequent runs corrected both harness errors.

## Previously reported C2.1 results

### C2.1 provider and route suite

```powershell
python -m pytest backend/tests/test_agent_streaming_integration.py -q
```

Result:

- **16 passed**
- **6 subtests passed**
- **0 failed**

### C2.1 plus relevant chat regressions

```powershell
python -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_api.py backend/tests/test_account_model_budget.py backend/tests/test_hardening.py -q --tb=short
```

Result:

- **93 passed**
- **10 subtests passed**
- **0 failed**

### Full backend suite

```powershell
python -m pytest backend/tests -q
```

Result:

- **1149 passed**
- **4 skipped**
- **653 subtests passed**
- **0 failed**

## Provider test coverage

Mocked coverage includes:

- `stream=true`
- `keep_alive=0`
- Buffered provider regression
- Fragmented NDJSON
- Multiple provider chunks
- Completion marker
- Malformed JSON
- Provider error
- Oversized chunks and output
- Request deadline
- Parser and task cancellation
- Early consumer close
- HTTP response closure
- Source close-error isolation

## Previously reported route test coverage

Mocked route coverage includes:

- Successful stream event ordering
- Persisted completion in the successful route test
- No `text_delta`
- No raw/private payload fields
- Foreign conversation rejection
- Active processing lease conflict
- Mocked lifecycle lease usage

The earlier emitter-only unit coverage also distinguishes:

- Authentication/foreign conversation/lease conflict events
- Provider, validation, and persistence failures
- Supersession and duplicate terminal events

## Focused correction coverage

The correction tests exercise the actual isolated route with in-memory SQLite,
mock Ollama streams and a real bounded semaphore. The ASGI tests control receive
and send timing, including a disconnect during provider wait through the full
FastAPI app and sends suspended inside the isolated router. They verify lock
ownership before and after cancellation, reuse by a subsequent route request,
the queue deadline, and a lease activation worker completing during cancellation.
They verify provider closure before lease exit, and inspect the committed workflow,
conversation token, and assistant messages. Provider failures, missing completion,
oversized output, rollback after the assistant insert is flushed, supersession,
and completion are covered. Event checks verify metadata-only payloads and at
most one terminal event. A disconnect can result in no terminal event.

## Previously executed focused correction tests

Run from the acceptance checkout. The environment flag keeps dedicated live
PostgreSQL and MinIO test fixtures opt-in. The focused and regression suites
use mocked provider requests, with no Ollama inference.

```powershell
$env:INSIGHTOS_RUN_INTEGRATION='0'
$python='../InsightOs-acceptance-env/Scripts/python.exe'
& $python -m pytest backend/tests/test_agent_streaming_integration.py -q --tb=short -rs -p no:cacheprovider --disable-warnings
& $python -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_api.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_model_router.py backend/tests/test_account_model_budget.py backend/tests/test_hardening.py -q --tb=short -rs -p no:cacheprovider --disable-warnings
& $python -m pytest backend/tests -q --tb=short -rs -p no:cacheprovider --disable-warnings
```

| Run | Passing tests | Passing subtests | Skipped | Failed |
| --- | ---: | ---: | ---: | ---: |
| Focused streaming integration | 29 | 11 | 0 | 0 |
| Streaming and related regressions | 137 | 25 | 0 | 0 |
| Full backend, checkout-local temporary files | 1162 | 658 | 4 | 0 |

The standard sandbox full run hit Windows access errors creating and removing
temporary fixtures. The stalled attempt was stopped after the full retry
passed. The diagnosis reproduced the failure in
`test_analysis_is_repeatable_and_does_not_mutate_artifact`, where PyArrow
could not write its temporary Parquet file.

```powershell
& $python -m pytest backend/tests/test_eda.py -x -q --tb=short -p no:cacheprovider --disable-warnings
```

The full-suite retry used an approved Windows process and new checkout-local
temporary directory. It kept live integration disabled.

```powershell
$env:INSIGHTOS_RUN_INTEGRATION='0'
$testTemp = (New-Item -ItemType Directory -Path ("backend/artifacts/c2-1-pytest-" + [guid]::NewGuid().ToString('N'))).FullName
$env:TEMP=$testTemp
$env:TMP=$testTemp
& ../InsightOs-acceptance-env/Scripts/python.exe -m pytest backend/tests -q --tb=short -rs -p no:cacheprovider --disable-warnings
```

The four skips were one dedicated PostgreSQL/MinIO test and three live
LangGraph PostgreSQL cases requiring `INSIGHTOS_TEST_POSTGRES_DSN`.
The retry collected 1,166 tests and finished in 51.36 seconds.

## Complete correction audit results

The latest focused suites cover the lock handoff and repeated cancellation
during threaded release, the concrete HTTP provider with a mocked transport,
the isolated route through ASGI and SQLite, and the event contract. New cases
include fragmented UTF-8, invalid Unicode, EOF framing, duplicate completion,
HTTP status mappings, record/wire/output quotas, partial-record timeout,
consumer close, close exceptions, buffered inference configuration, pre-commit
cancellation, workflow update rollback, recovery from transient token cleanup
failure, and real session/CSRF and cross-account rejection.

```powershell
$env:INSIGHTOS_RUN_INTEGRATION='0'
$env:INSIGHTOS_TEST_POSTGRES_DSN=''
$python='../InsightOs-acceptance-env/Scripts/python.exe'
& $python -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py -q --tb=short -rs -p no:cacheprovider --disable-warnings
& $python -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_api.py backend/tests/test_agent_runtime.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_model_router.py backend/tests/test_account_model_budget.py backend/tests/test_workspace_api.py backend/tests/test_hardening.py -q --tb=short -rs -p no:cacheprovider --disable-warnings
$testTemp=(New-Item -ItemType Directory -Path ("backend/artifacts/c2-1-audit-pytest-"+[guid]::NewGuid().ToString('N'))).FullName
$env:TEMP=$testTemp
$env:TMP=$testTemp
& $python -m pytest backend/tests -q --tb=short -rs -p no:cacheprovider --disable-warnings
```

| Run | Passing tests | Passing subtests | Skipped | Failed |
| --- | ---: | ---: | ---: | ---: |
| Focused lock, provider, route, and events | 52 | 43 | 0 | 0 |
| Buffered chat, model lifecycle, auth, and related regressions | 215 | 71 | 0 | 0 |
| Full backend | 1177 | 690 | 4 | 0 |

The full run finished in 172.30 seconds. It skipped the dedicated
PostgreSQL/MinIO test and three live LangGraph PostgreSQL cases. The live
fixtures were disabled for this review.

The first focused run during implementation passed 49 tests and 43 subtests
before the final three cases were added. The table reports the final run.

The backend compile check compiled 82 files in memory with this command.

```powershell
@'
from pathlib import Path
paths = list(Path("backend/app").rglob("*.py"))
paths.extend(Path("backend/tests").glob("test_agent_streaming_*.py"))
for path in paths:
    compile(path.read_bytes(), str(path), "exec")
print(f"Compiled {len(paths)} backend modules in memory.")
'@ | & ../InsightOs-acceptance-env/Scripts/python.exe -
git -c core.whitespace=cr-at-eol diff --check
```

No lint or type-check command is configured for the application backend.
Frontend tests were outside the verification scope because no frontend files changed.

## Not executed

- Live Ollama streaming
- Live TTFT
- Live model loading
- Live browser stream disconnect
- Live persistence interruption
- Live specialist workflow stream
- Physical or separate-device benchmark

These require separate approval and should not be inferred from mocked tests.
