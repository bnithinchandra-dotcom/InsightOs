# Live runtime readiness — 2026-12-18 UTC

## Repository and preservation

Branch `integration/langgraph-acceptance`, HEAD `2086f336e5b6ca2cfebe1eee418a7f9fa31cad33`. The initial working tree contained 59 modified tracked files and many untracked files. No reset, checkout, clean, stash, commit, push, model download, training, model-role change, training artifact edit, or installer rebuild was performed. Existing containers and volumes were not deleted. The named `insightos-postgres`, Redis and MinIO containers belong to a different `insightos-acceptance` Compose project and were left untouched.

## Services

| Component | Live evidence | Status |
|---|---|---|
| PostgreSQL | Existing isolated `insightos-draft1-verification-postgres` container started on `127.0.0.1:55432`; new database `insightos_live_verify_20261218` created; Alembic upgrade reached `f44a1b2c3d4e` (exit 0). Workflow tables and LangGraph checkpoint tables present. | Healthy, isolated |
| Redis | New ephemeral `insightos-liveverify-redis-20261218` on `127.0.0.1:6380`; TCP connection and `/health/redis` succeeded. | Healthy, isolated |
| MinIO | New ephemeral `insightos-liveverify-minio-20261218` on `127.0.0.1:9002`; three configured buckets initialized in this container only; MinIO and `/health/storage` returned 200. | Healthy, isolated |
| Ollama | `GET /api/version` returned 200, version `0.40.23`; `ollama list` and `POST /api/show` found all four configured local tags. | Healthy |
| FastAPI | Local Uvicorn on `127.0.0.1:8000`; `/health`, `/health/database`, `/health/redis`, `/health/storage` returned 200. | Healthy |
| Frontend | Local Vite on `127.0.0.1:5173`; root and `/health` proxy returned 200. | HTTP reachable; browser acceptance blocked |

`.env` was read for configured values but not modified. For local verification only, service addresses were overridden in child-process environments to point to the isolated PostgreSQL, Redis and MinIO ports and local Ollama API. Secrets were kept out of command output and reports. The model-role configuration was confirmed: Everyday Chat `qwen3:1.7b`, orchestrator `qwen3:8b`, analytics/data intelligence `qwen3:4b-instruct`, presentation `qwen3:0.6b`. Ollama `/api/show` returned HTTP 200 for each tag. No model was downloaded or substituted.

## Commands and results

- `docker compose ps --format json`: exit 0, no running containers for this Compose project.
- `ollama list`: exit 0, all four configured tags present.
- `docker start insightos-draft1-verification-postgres`: exit 0.
- `docker exec insightos-draft1-verification-postgres createdb -U insightos_verify insightos_live_verify_20261218`: exit 0 after confirming the name was unused.
- `.venv\\Scripts\\python.exe -m alembic upgrade head` in `backend`, with a child-process `DATABASE_URL` for only that database: exit 0.
- `docker exec ... psql ... -Atc 'select version_num from alembic_version'`: `f44a1b2c3d4e`.
- `.venv\\Scripts\\python.exe -m pytest -q --tb=short backend/tests/test_request_admission_postgres.py`, with `INSIGHTOS_TEST_POSTGRES_DSN` for the isolated database: 7 passed, exit 0. These are real PostgreSQL tests with test model doubles.
- `curl.exe` to backend and frontend health endpoints: HTTP 200 at 2026-12-18T09:26:55Z.

The disposable database and isolated service containers remain available for review. Raw service access logs are in `live_backend.log` and `live_frontend.log`; no credentials are recorded in these reports.
