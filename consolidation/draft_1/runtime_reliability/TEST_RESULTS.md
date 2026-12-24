# Runtime Reliability Test Results

## Baseline

- Full backend: 1381 passed, 12 skipped, 4 failed.
- Frontend: 139 passed.
- Frontend build: passed.
- Frontend lint: passed, four warnings.
- Ollama: all fixed-role tags visible.
- PostgreSQL: disposable PostgreSQL 16 started and migrated successfully.

## Focused PostgreSQL

| Test | Result |
|---|---|
| `test_uncertain_engine_reservation_is_not_reexecuted` | Passed |
| Broad request/PG suites | 50 passed; 2 failed before reconciliation fix |
| Missing-assistant retry | Not completed; isolated run hung and was stopped |

## Compilation

Python compilation passed before and after the initial implementation. Final changed files require another scoped run.

## Final focused run

- Request workflow, terminal validation and uncertain engine reconciliation:
  - 31 passed
  - 1 PostgreSQL-dependent test skipped in the no-DSN scoped process
- Frontend conversation and stream parser:
  - 26 passed
- Python compilation:
  - Passed
