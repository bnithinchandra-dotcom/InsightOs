# Phase 3A.8 acceptance closure

December 24, 2026

**Phase 3A.8 is complete.** The release-contract, regression, authenticated UI, and final health checks passed after local service recovery.

## Application startup

The existing Docker project was `insightos-acceptance`. Its FastAPI backend mounts the current workspace's `backend` directory at `/app`. PostgreSQL, Redis, MinIO, FastAPI and the Redis readiness worker were already running. The frontend was started with `npm.cmd run dev -- --configLoader native --host 127.0.0.1 --port 5173 --strictPort` and a local proxy to port 8000.

The first `docker compose -p insightos-acceptance start postgres redis minio backend worker` attempt found a stale one-shot initialization image that did not contain the database's existing revision. The running backend and database both reported `a8b3c2d1e4f5` at head. Running `python -m alembic upgrade head` inside the mounted backend completed without further migration. Rebuilding only `database-init` and running it with `--no-deps` exited zero. The application volumes and database remained in place. The worker implements readiness checks against Redis, and the health probe does not establish background task consumption.

The frontend root and proxied `/health`, direct backend `/health` and `/openapi.json`, and MinIO health responded with HTTP 200. PostgreSQL accepted connections, Redis returned PONG, and protected APIs returned 401 without authentication.

The final browser pass used the production build served on the standard Vite preview port 4173 after the development-browser attempt stalled. An application-issued session for the existing disposable test owner returned HTTP 200 for the workspace profile, projects, datasets, and conversation history. The selector showed original file 42 and derived file 43, restored file 43 on reload, and switched between conversations 92 and 93. A change to file 42 in the second tab propagated to the first. Restoring file 43 propagated to both tabs. The browser probe recorded zero uncaught exceptions.

## Repository state

The initial branch was `insightos-2` at `b63b128c49f3`. Full Git status showed 52 modified tracked files and 32,988 visible untracked paths. Some existing temporary directories denied traversal. The change is limited to the SFT validator, its regression test, and this report. No destructive Git operation, commit, push, model training, database reset, volume removal, or checkpoint change occurred. [Phase 3A.8 baseline](PHASE_3A_8_PERSISTENT_SOURCE_SELECTION_ACCEPTANCE_2026-12-24.md)

## Root cause and fix

The isolated test `Milestone4FinalizationTests.test_generated_releases_reports_attestations_and_bundle_hashes_match` failed at `validate_sft(...)` with `DatasetValidationError: line 18: tool schema get_eda_result does not match the registry`. The historical v2 declaration is at the same line in the v3 release and declares the description `Retrieve a saved exploratory data analysis result.`

| Contract | Historical declaration | Current runtime |
| --- | --- | --- |
| Tool name | `get_eda_result` | `get_eda_result` |
| Required arguments | `dataset_id`, `file_id`, `analysis_id`, all strict integers greater than zero | Same |
| Optional arguments | None | `detail_column`, a strict string of 1–255 characters or null, default null |
| Additional properties | Rejected | Rejected |
| Description | Saved result retrieval | Also describes the optional detailed stats for one analyzed column |

The current tool is registered through `ToolDefinition` using `EDAAnalysisArguments`. Its Python handler `_get_eda(arguments, *, owner)` calls the owner-scoped saved-result API first. Without `detail_column` it returns the ordinary saved result. The detail path requires verified provenance. The runtime change is additive and the historical calls are valid. Exact schema equality in the validator treated the new optional field and updated description as breaking changes.

The validator now recognizes the exact historical declaration only when the registry matches the known additive successor. Any differing identifier type, required set, or additional-property policy fails the comparison. Calls must also use fields declared by that example, so a historical example cannot pass `detail_column`. Live argument validation still applies. A regression test exercises both undeclared detail and a changed identifier type. [Validator](../../../backend/training/validate_sft_dataset.py) · [Regression test](../../../backend/tests/test_sft_dataset.py)

The attested JSONL, reports, manifests and bundle were preserved. The v3 release SHA-256 is `6d5b790f3e9521679c922d139faf4c3f31567420420c2bc89271e0dc85a0d152`. The v2 source has CRLF in the Windows worktree and is identical to the released LF bytes after line-ending normalization. The existing acceptance test verified the attestation, release files, original records and bundle hashes against their recorded values. No hashes or attestations needed regeneration.

## Regression results

| Check | Result |
| --- | --- |
| Isolated Milestone 4 failure | 1 passed, 3 deselected, 1.41 seconds |
| Focused Milestone 4, SFT, registry, graph, and EDA tests | 128 passed, 15 subtests passed, 458 warnings, 15.83 seconds |
| Full backend `python -m pytest -q -rs --tb=short` | 1,508 passed, 0 failed, 28 skipped, 774 subtests passed, 3,289 warnings, 63.29 seconds |
| Disposable PostgreSQL | 29 passed, 0 failed, 0 skipped, 50.37 seconds |
| Full frontend | 152 passed across 20 files, 16.12 seconds |
| Production frontend build and lint | PASS · 264 modules transformed; 8 lint warnings, zero lint errors |

Compared with the earlier full backend run, the failed acceptance test now passes and the added strictness test accounts for the other additional passing test. The default full suite skipped 26 PostgreSQL-only cases run with the disposable runner, one dedicated PostgreSQL/MinIO integration probe, and one live Ollama probe. The disposable suite covers workflow source binding, request idempotency, authorization, and migration rollback. The full backend suite also covers fresh cleaning plans and derived artifact lineage.

## Acceptance matrix

| Requirement | Result |
| --- | --- |
| Complete application startup | PASS · Existing services and current migration initializer verified |
| Frontend, backend, PostgreSQL, Redis and MinIO health at startup | PASS |
| Root cause and tool contract reconciliation | PASS |
| Focused Milestone 4 tests | PASS |
| Full backend regression | PASS |
| Source-selection automated regression | PASS |
| Training-release integrity | PASS |
| Authenticated browser UI regression | PASS. Authenticated production preview verified the selector, reload, conversation switching, and two-tab reconciliation. |
| Application remains healthy after testing | PASS · All five long-running services returned to healthy after a scoped Compose restart. Direct backend health and OpenAPI, frontend and proxied health, and MinIO readiness returned HTTP 200. Alembic remained at `a8b3c2d1e4f5`. |

Docker temporarily timed out while starting its health checks across the project. A graceful restart of only the five InsightOS services recovered their health. The final backend logs showed startup completion and zero matching error signatures since the restart. The application remains available on port 5173, with the production preview on port 4173.
