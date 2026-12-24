# Multi-user isolation test report

## Test identities and resources

Real FastAPI TestClient sessions registered Alice and Bob with independent cookie jars. Both accounts created their own project, dataset, standalone conversation and dashboard. Fixtures added a ready source file, completed preprocessing artifact, completed EDA result and owned workflow per user. The same two-user API case ran once with SQLite and storage doubles and again with PostgreSQL and MinIO.

## What passed

| Area | Evidence |
|---|---|
| Authentication perimeter | Every one of the 61 protected HTTP operations in the OpenAPI inventory returned 401 without credentials. The suite covered malformed credentials, tampered signatures, ignored arbitrary identity headers, stale account headers, expired sessions, disabled/deleted users, rejected legacy impersonation, failed login, logout revocation and password-free validation errors. |
| Owner access | Alice and Bob could retrieve their own dataset, file, standalone conversation, workflow and dashboard. Both could read EDA and download their own source and processed bytes. Project and conversation lists were isolated. |
| Cross-user access | Both directions returned 404 for foreign metadata, EDA, preprocessing, original/processed downloads, conversations/messages, workflow/task result, recovery and dashboard retrieval. Dataset and dashboard deletion and normalization, quality and EDA execution were denied. The MinIO spy observed only the four owner downloads. A foreign recovery never called the checkpoint accessor. |
| Identifier manipulation | Nested foreign file and artifact IDs under an owned parent were denied. Random and malformed dataset identifiers were rejected. A supplied conversation owner field was rejected by validation. A supplied project owner field did not alter server ownership. |
| Tool and workflow propagation | Scoped agent tools were denied a foreign dataset in both directions. Existing workflow and LangGraph suites passed. The dedicated checkpoint integration exercised process restart and resume, specialist recovery, and recovery without deterministic replay. |
| Legacy migration | A scratch migration seeded two credentialless accounts and four conversation ownership cases at the previous head. Upgrade backfilled the one concordant case. It preserved unscoped, conflicting-parent and conflicting-workflow rows with null owners. User credentials and project owners were preserved. |
| Browser session state | Vitest checked that the workspace is gated before sign-in, credentialed requests carry the verification header, a 401 clears workspace data, and a different login remounts the workspace. Account-scoped sales layout preferences were tested. |

## Executed runs

- Acceptance Python environment, `python -m pytest backend/tests -q -rs --tb=short`. **1,114 passed, 4 skipped, 637 subtests passed**. The two obsolete local-profile-only capability cases were removed and redundant local-profile workflow cases were replaced with real credential and ownership tests.
- Intermediate targeted run, `python -m pytest backend/tests/test_workspace_api.py backend/tests/test_agent_runtime.py backend/tests/test_ml_forecasting_api.py -q --tb=short`. **75 passed, 10 subtests passed**.
- Scratch PostgreSQL 16, MinIO and Redis using cached Docker images and ephemeral loopback ports. `python -m alembic upgrade d4b8e3f21a67`, synthetic legacy inserts, then `python -m alembic upgrade head`. The data assertions above passed. The containers were created and stopped specifically for this run.
- Scratch services, `python -m pytest backend/tests/test_workspace_api.py::test_two_user_boundaries_cover_files_tools_and_workflows backend/tests/integration/test_postgres_minio.py backend/tests/test_langgraph_postgres_integration.py -q -ra --tb=short`. **5 passed**. This exercised all four live-service tests skipped by the offline invocation, plus the real two-user storage test. Redis returned zero keys after the authenticated operations.
- Frontend, `npm.cmd test -- --run`, `npm.cmd run build` and `npm.cmd run lint`. Results are recorded in the implementation report.

Manual browser testing behind a production ingress, external provider inference, and live deployment configuration were not part of these runs. Error and cache behavior through a shared HTTPS proxy remains a staging acceptance item.
