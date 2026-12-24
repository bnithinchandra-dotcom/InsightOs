# Backend Test Report

## Current validation

- Target interpreter: Python 3.14.3.
- `pytest`, FastAPI, SQLAlchemy, Alembic, and LangGraph are not installed in the
  target virtual environment.
- `python -m pytest --version` failed with `No module named pytest`.
- A minimal dependency installation was attempted without changing dependency
  manifests. Package resolution failed with `No matching distribution found for
  pytest`; no backend test or migration command could be run.
- No live database, Docker container, Redis, MinIO, Ollama model, or application
  service was accessed.

## Conflicting historical claims

Earlier Stage 2 artifacts claim a 36-test focused run, a one-test persisted
history run, a broader run with one failure followed by a corrected isolated
test, a 1,263-pass complete backend run, and a disposable SQLite migration
through `d6f458ac12e1`. The earlier `final_validation.md` instead says no tests
or migrations were executed. The underlying command logs are not present in the
current evidence set, and the dependencies required to reproduce those claims
are unavailable.

These counts are retained as **unverified historical claims**, not as current
acceptance evidence. In particular, neither a complete backend pass nor a
successful SQLite migration is independently established by this audit.

## Required follow-up

Re-run focused quota/orchestration tests, then the complete backend suite and a
disposable SQLite migration chain in an approved, dependency-ready environment.
Record exact commands and unfiltered exit output. Keep PostgreSQL, Redis, MinIO,
live models, and active databases out of scope until separately authorized.
