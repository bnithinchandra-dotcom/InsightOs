# Application Smoke Test Report

## Executed

- Frontend Vitest: 18 files and 137 tests passed.
- Frontend production build: passed.

## Not executed

- No backend/frontend application service was started.
- No browser registration/login/workspace smoke test was run.
- Backend API tests and disposable SQLite migration could not be run because
  pytest, FastAPI, SQLAlchemy, and Alembic are unavailable in the target Python
  environment.
- Docker, PostgreSQL, Redis, MinIO, Ollama, and active databases were not
  accessed.

Earlier smoke-test report text claimed backend and migration execution. Those
claims conflict with other historical reports and were not reproduced; see
`backend_test_report.md` and `migration_reconciliation_report.md`.
