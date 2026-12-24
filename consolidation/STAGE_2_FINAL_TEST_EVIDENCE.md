# Stage 2 Final Test Evidence

## Environment

- Target: `C:\Users\NITHIN\Desktop\InsightOs2`
- Backend system interpreter: Python 3.14.3. The target `.venv` did not contain
  pytest and the backend dependencies needed for these checks, so the existing
  system Python installation was used; nothing was installed.
- Frontend: Node.js 24.13.1, Vite 8.3.4, existing `node_modules`.
- All migration experiments used fresh SQLite files under the session directory.
- `INSIGHTOS_RUN_INTEGRATION=0`; no Docker, PostgreSQL, Redis, MinIO, or remote
  model provider was started or contacted.

## Frontend checks

| Command | Exit | Result |
|---|---:|---|
| `npm --prefix frontend test` | 0 | 18 test files and 137 tests passed |
| `npm --prefix frontend run lint` | 0 | Lint completed with four warnings and no errors |
| `npm --prefix frontend run build -- --outDir C:\Users\NITHIN\.copilot\session-state\3e7bb642-d82b-47a0-8a0f-f8cdeb23e914\files\stage2_frontend_build --emptyOutDir` | 0 | Vite build transformed 262 modules; output was outside the repository |

The lint warnings concerned the dashboard PDF control-character expression,
manual memoization, an unnecessary escape, and state updates in an effect.
These are reported, not changed.

## Backend suite

The first invocation forced `INSIGHTOS_RUNTIME=desktop` while running the
general backend suite. It exited 1 with 1,261 passed, 2 failed, 4 skipped, and
752 subtests passed. The two failures were:

- `test_service_health.py::StorageHealthTests::test_storage_health_check_reports_missing_buckets_without_creating_them`
- `test_storage_init.py::StorageInitializationTests::test_creates_only_missing_configured_buckets`

In forced desktop mode those functions use the local filesystem store rather
than the mocked MinIO client expected by those two tests. No application code
was changed. The result was not used as the final suite result.

The first test runner invocation was:

```powershell
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m pytest -q 'C:\Users\NITHIN\Desktop\InsightOs2\backend\tests' -p no:cacheprovider
```

Its environment set `INSIGHTOS_RUNTIME=desktop`,
`INSIGHTOS_DATA_DIR=C:\Users\NITHIN\.copilot\session-state\3e7bb642-d82b-47a0-8a0f-f8cdeb23e914\files\backend-test-data`,
`INSIGHTOS_STORAGE_PATH` to that directory's `objects` child,
`DATABASE_URL=sqlite:///C:/Users/NITHIN/.copilot/session-state/3e7bb642-d82b-47a0-8a0f-f8cdeb23e914/files/backend-test.sqlite3`,
`INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED=false`,
`INSIGHTOS_LLM_PROVIDER=none`, and `INSIGHTOS_RUN_INTEGRATION=0`.
`INSIGHTOS_SECURITY_TEST_DATABASE_URL` was removed for the process.

The corrected invocation removed desktop/local-storage overrides and used a
disposable SQLite URL:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:DATABASE_URL='sqlite:///C:/Users/NITHIN/.copilot/session-state/3e7bb642-d82b-47a0-8a0f-f8cdeb23e914/files/backend-test-default.sqlite3'
$env:INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED='false'
$env:INSIGHTOS_LLM_PROVIDER='none'
$env:INSIGHTOS_RUN_INTEGRATION='0'
Remove-Item Env:\INSIGHTOS_RUNTIME,Env:\INSIGHTOS_DATA_DIR,Env:\INSIGHTOS_STORAGE_PATH,Env:\INSIGHTOS_SECURITY_TEST_DATABASE_URL -ErrorAction SilentlyContinue
Push-Location 'C:\Users\NITHIN\Desktop\InsightOs2\backend'
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m pytest -q tests -p no:cacheprovider
Pop-Location
```

**Exit 0: 1,263 passed, 4 skipped, 3,168 warnings, 752 subtests passed.**
The skips were the PostgreSQL/MinIO-gated integration class and a test requiring
an unavailable local acceptance CSV. The focused dashboard and account-budget
tests were included in this suite.

## Migration verification

Read-only head inspection:

| Worktree | `python -m alembic heads` |
|---|---|
| Primary | `e8f4a91c6b20 (head)` |
| Acceptance | `d6f458ac12e1 (head)` |
| Target | `d6f458ac12e1 (head)` |

Fresh empty-SQLite upgrades both succeeded:

The head commands were
`& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m alembic heads`
from each worktree's `backend` directory. The upgrade/current sequence was:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:DATABASE_URL='sqlite:///C:/Users/NITHIN/.copilot/session-state/3e7bb642-d82b-47a0-8a0f-f8cdeb23e914/files/primary-migration-verification.sqlite3'
Push-Location 'C:\Users\NITHIN\Desktop\InsightOs\backend'
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m alembic upgrade head
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m alembic current
Pop-Location

$env:DATABASE_URL='sqlite:///C:/Users/NITHIN/.copilot/session-state/3e7bb642-d82b-47a0-8a0f-f8cdeb23e914/files/migration-verification.sqlite3'
Push-Location 'C:\Users\NITHIN\Desktop\InsightOs2\backend'
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m alembic upgrade head
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m alembic current
Pop-Location
```

Both `upgrade` and `current` commands exited 0. The primary current revision
was `e8f4a91c6b20 (head)`; target current revision was
`d6f458ac12e1 (head)`.

These are separate empty-database tests. They do not prove a safe conversion
from an existing primary database or the state of any deployed database.

## Quota evidence

The current backend suite passed the tests for five successful dashboard
generations, sixth-attempt denial, failed-generation reservation release,
three-hour reset behavior, 24,000-token cap, five-hour cooldown, and a fresh
allowance after expiry. Implementation review also confirmed that a dashboard
is saved only for a completed successful automatic-dashboard result, within the
same database transaction as quota completion.

The dashboard frontend/backend message mismatch remains: backend enforcement
is three hours, but denial text says “this week”; the response has no
`window_days` field while the UI formats one. This is a current verified defect,
not a quota-test failure.

## Local application smoke

The local runner applied the target migrations to a fresh session-only SQLite
database and started the API on `127.0.0.1:8123`. Vite served on
`127.0.0.1:5173`. `curl.exe` received HTTP 200 from `/health`,
`/health/database`, `/health/storage`, `/health/redis`, and the frontend root.

This was an HTTP/service smoke only. Desktop-mode Redis health returns
available without connecting to Redis, and storage health used the filesystem
store; neither response proves the production Redis/MinIO paths. The actual
browser, authentication flow, uploads, dashboard UI, and screenshots were not
tested. See the E2E reports.

## Files inspected

The focused files are listed in
[the exit audit](./STAGE_2_FINAL_EXIT_AUDIT.md). The full path/hash coverage is
in the reconciliation and preservation evidence; historical test reports were
not treated as fresh runs.

## Historical-report reconciliation

The prior Stage 2 reports said backend tests and target migrations were not
run or could not be verified. The fresh runs above supersede those claims only
for this system Python, the current source, and disposable SQLite. They do not
supersede the limits stated above or turn historical application/UI claims
into current evidence.
