# Phase 3A.7 performance, reliability and full application acceptance

December 24, 2026

## 1. Initial state

- **Git branch:** `insightos-2`
- **HEAD:** `b63b128c49f3`
- **Expected Phase 3A.6 baseline:** `b63b128c49f38668323c37b6d1f3b`
- **Live worktree:** 676 changed or untracked entries were already present.
- **Preservation status:** No destructive Git operation was run. Existing files and acceptance reports were retained.

The live HEAD matches the known Phase 3A.6 historical HEAD. The worktree is already heavily modified, so this phase does not attribute existing changes to Phase 3A.7.

## 2. Phase 3A.7.1 architecture findings

### Backend

- FastAPI owns authentication, authorization, dataset/file identity, workflow admission, and artifact validation.
- PostgreSQL is the durable source for projects, datasets, files, conversations, EDA, dashboards, workflows, and preprocessing history.
- LangGraph PostgreSQL checkpoint storage is initialized at application lifespan.
- Redis is healthy and available, but the current worker is a readiness/health process rather than a job queue consumer.
- MinIO and all Docker application services are healthy.
- SQLAlchemy uses `pool_pre_ping=True`. PostgreSQL is not given explicit pool-size or overflow configuration, so it uses SQLAlchemy defaults.
- SQLAlchemy sessions are created explicitly across many route and agent modules. Blocking synchronous routes remain a normal FastAPI pattern for existing database and storage operations.
- Authentication uses a digest-indexed session table and owner-indexed conversation and dataset tables.
- The migration head is `f44a1b2c3d4e`.
- PostgreSQL has 20 public tables and 63 indexes.
- No `pg_stat_statements` extension is installed, so production query latency and call counts cannot be obtained without adding instrumentation or the extension.

### Frontend

- `DataWorkspace` initially loads workspace profile and projects, then loads datasets and files.
- Embedded `ConversationWorkspace` separately loads provider status, analytics capabilities, projects, and datasets.
- The data workspace and embedded chat both fetch projects and datasets, creating a likely duplicate-project/dataset request pattern on My Data.
- Conversation restoration loads the conversation, then optionally loads the last message page in a second request.
- `ConversationWorkspace` has request-token protection for stale conversation responses.
- Dataset switching uses a keyed workspace and project/dataset state, but exact server-side request binding must remain the authoritative check.
- The long-response indicator waits 15 seconds before enabling a warning state.
- The frontend uses a 472.78 KiB main JavaScript chunk and a 413.27 KiB lazy dashboard PDF chunk in the baseline production build.
- The initial route and main module are both served in roughly 10 ms from the local Vite process.

### Redis and workers

- Redis is healthy.
- Redis baseline counters showed zero keyspace hits and misses and an empty keyspace.
- The worker reports readiness but does not consume a durable job queue.
- No Redis queue retry storm or unbounded queue was observed.
- Redis-backed model locking is not currently needed by the worker because the worker does not execute model calls.

### LangGraph and model runtime

- Ollama currently has no loaded model.
- Five relevant model tags are installed:
  - `qwen3:1.7b`
  - `qwen3:8b`
  - `insightos-qwen3-8b:latest`
  - `qwen3:4b-instruct`
  - `qwen3:4b`
  - `qwen3:0.6b`
- Live model inference was not run because no model was resident and the machine baseline is near the historical admission threshold.
- Available memory was 2.7 GiB with 16 GiB total and 2.7 GiB free.
- CPU is a 13th Generation Intel Core i7-13620H with 16 logical processors.
- No GPU or offload claim is made from Ollama discovery alone.

## 3. Performance baseline

### Environment

| Item | Baseline |
|---|---|
| OS | Windows |
| CPU | Intel Core i7-13620H, 16 logical processors |
| Total RAM | 16,076.9 MiB |
| Available RAM | 2,700.3 MiB |
| Backend | Docker, healthy |
| Frontend | Vite, HTTP 200 on port 5173 |
| PostgreSQL | PostgreSQL 16, Docker, healthy |
| Redis | Redis 7, Docker, healthy |
| MinIO | Healthy |
| Migration | `f44a1b2c3d4e` at head |

### HTTP latency

Ten comparable samples were collected for each endpoint.

| Request | Median | p95 | Mean |
|---|---:|---:|---:|
| `GET /health` | 13.39 ms | 15.92 ms | 16.93 ms |
| `GET /api/v1/auth/me` (unauthenticated) | 5.14 ms | 7.72 ms | 5.91 ms |
| `GET /` frontend | 10.38 ms | 13.20 ms | 11.98 ms |
| `GET /src/main.jsx` frontend entry | 8.46 ms | 10.00 ms | 8.79 ms |

These are local-loopback development-server measurements, not user-latency measurements.

### PostgreSQL

| Metric | Baseline |
|---|---|
| Public tables | 20 |
| PostgreSQL indexes | 63 |
| Active connections | 13 |
| Slow-query log | Not enabled |
| `pg_stat_statements` | Not installed |

Owner, conversation, workflow, file, EDA, dashboard, preprocessing, and checkpoint indexes cover the primary lookup dimensions observed in this repository. No missing index was established by query-plan evidence.

### Redis

| Metric | Baseline |
|---|---|
| Key count | 0 |
| Instantaneous operations | 0 |
| Expired keys | 0 |
| Evicted keys | 0 |
| Keyspace hits | 0 |
| Keyspace misses | 0 |

### Model runtime

| Metric | Baseline |
|---|---|
| Resident model | None |
| Cold load | NOT TESTED |
| TTFT | NOT TESTED |
| Generation throughput | NOT TESTED |
| GPU layer allocation | NOT TESTED |
| CPU fallback | NOT TESTED live |
| Memory admission | NOT TESTED live |

The machine's available memory is consistent with the previously recorded Qwen3 8B admission guard concern. Live inference remains gated.

### Frontend bundle

The baseline production build transformed 264 modules and completed in 524 ms.

The output was 1.71 MiB across 29 files. The largest visible code assets were:

| Asset | Size |
|---|---:|
| `index-BWiDSKAd.js` | 472.78 KiB |
| `dashboardPdf-DE0xzqph.js` lazy chunk | 413.27 KiB |
| `index.es-BhU6qypj?` | 151.42 KiB |
| `index-Dbo60k_d.css` | 148.80 KiB |

### Dataset preview, EDA, ETL, LangGraph, dashboard and model

These measurements remain **NOT TESTED** or **BLOCKED** in the authenticated live application:

- Dataset preview first-visible-row timing.
- EDA warm/cold execution.
- ETL transformation duration.
- LangGraph total workflow duration.
- Dashboard save and reload timing.
- Live model TTFT and generation rate.

The earlier Phase 3A.6 report provides historical browser evidence, but it is not used as a new Phase 3A.7 baseline.

## 4. Baseline findings and priorities

1. **Measured finding:** My Data and embedded chat duplicate project/dataset fetches. This was identified from code and should be verified by browser network capture before optimization.
2. **Measured finding:** PostgreSQL slow-query visibility is unavailable because `pg_stat_statements` is not installed.
3. **Measured finding:** Redis is underused; no cache key population or queue activity was observed.
4. **Measured finding:** The worker is not a processing worker and must not be assumed to improve asynchronous model or dataset work.
5. **Measured finding:** Main and PDF chunks are large, but lazy loading is already used for PDF output.
6. **Historical finding:** EDA chat presentation previously disconnected despite persistence.
7. **Historical finding:** Chat forecasting was blocked by account cooldown.
8. **Historical finding:** Advanced transformation operations passed deterministic browser and backend checks.
9. **Security finding:** Backend ownership validation remains necessary because frontend dataset state alone is not authoritative.

No index or pool change is justified by evidence at this stage. No speculative index or Redis cache is added.

## 5. Implemented optimization

### Embedded My Data project/dataset loading

- **Root cause:** `DataWorkspace` owns project and dataset context, while the embedded `ConversationWorkspace` separately fetched projects and project datasets.
- **Change:** `ConversationWorkspace` now skips general-workspace project and project-dataset loads when `datasetContext` is present.
- **Preserved behavior:** General Assistant mode still loads projects and datasets. Embedded My Data chat still receives project/dataset identity from `datasetContext`.
- **Before:** The code path had separate project and project-dataset fetches in both parent and embedded chat.
- **After:** Embedded My Data chat loads provider status and analytics capabilities only for workspace setup; it does not call `/api/v1/projects` or `/api/v1/projects/{id}/datasets`.
- **Coverage:** A focused frontend test verifies that embedded My Data chat makes no project/dataset requests.
- **Result:** One request class is removed from the embedded chat route. The optimization does not claim a network-time improvement until browser network capture is available.

## 6. Critical track evidence

### EDA chat delivery and recovery

**PASS — deterministic recovery coverage:** The repository has durable disconnect ownership, checkpoint resume, assistant response finalization, and stale-response protection. Relevant streaming and LangGraph PostgreSQL tests passed.

**BLOCKED — live browser disconnect:** The live browser page opens only as an unauthenticated sign-in page. No session cookies or credentials were used, and the dedicated profile was not available in this browser session.

### Forecasting through chat

**PASS — deterministic forecast engine:** Invalid dates, insufficient history, duplicate month aggregation, and forecast API idempotency and ownership scenarios pass.

**BLOCKED — live chat execution:** Ollama has no resident model and the machine has 2.7 GiB available memory. Live model execution was not attempted beyond the existing admission boundary.

### Advanced transformation integrity

**PASS — deterministic coverage:** Preprocessing, cleaning-plan, confirmation, ownership, derived-artifact, and idempotency suites pass.

**NOT TESTED — live browser special cases:** The live browser transformations and original checksum verification are not rerun here.

### Dataset switching and execution isolation

**PASS — frontend and backend coverage:** Embedded chat rejects a conversation from another dataset, stale execution persistence is rejected with HTTP 409, engine results with mismatched source identity are rejected, and dataset/file mismatch tests pass.

**BLOCKED — live rapid switching:** Authenticated browser switching was not available.

### Saved conversation restoration

**PASS — frontend coverage:** The conversation workspace preserves a newly created first response, rejects mismatched dataset conversations, and restores scoped conversation state.

**BLOCKED — live reload/login restoration:** Authenticated browser reload and logout/login restoration were not available.

## 7. Verification results

| Check | Result |
|---|---|
| Critical backend workflows | **PASS** — 285 tests passed; 72 subtests passed |
| Forecasting, LangGraph and streaming suites | **PASS** — 89 tests passed; 52 subtests passed; 3 skipped |
| Full frontend suite after optimization | **PASS** — 20 files, 150 tests |
| Focused ConversationWorkspace suite | **PASS** — 28 tests |
| Disposable PostgreSQL suite | **PASS** — 27 tests passed in prior deterministic run |
| Frontend production build | **PASS** — 264 modules transformed |
| Frontend lint | **PASS** with existing warnings only |
| Migration head | **PASS** — `f44a1b2c3d4e` |
| Live backend health | **PASS** |
| Docker service health | **PASS** |
| Authenticated browser acceptance | **PARTIAL** — account creation, login, upload, normalization, measurement, reload, and derived artifact passed; cleaning preview after artifact creation failed |
| Live model forecasting | **BLOCKED** — no resident model and memory admission boundary |
| Live GPU acceleration | **NOT TESTED** |

## 8. Remaining blockers

### Live authenticated browser results

**PASS — testing account and login:** A disposable account was created through the UI and signed in successfully.

**PASS — project and dataset setup:** Project `16` and disposable dataset `38` were created through the UI. Dataset file `40` was uploaded and normalized successfully.

**PASS — My Data chat measurement:** Conversation `84` returned the verified result `8 rows, 4 columns` against the normalized disposable CSV.

**PASS — reload restoration:** Conversation `84` restored after a full browser reload with the same project, dataset, chat history, preview, and measured result.

**PASS — cleaning preview and derived artifact:** The exact-duplicate cleaning preview reported `8 -> 8` rows and `4 -> 4` columns. Confirmation created derived file `41`, and the reload showed two ready files plus both the original and cleaned previews.

**FAIL — duplicate confirmation presentation:** One live confirm click produced a second confirmation message and a false follow-up `Select a ready dataset file` result. The backend idempotency record prevented duplicate artifact creation, but the presentation was incorrect.

**FAIL — fresh cleaning preview after derived artifacts:** Repeated preview requests in conversations `84`, `85`, and `86` returned `Select a ready dataset file in this conversation before planning cleaning` even though files `40` and `41` were Ready and Normalized. New source-binding fallbacks were implemented in admission and the cleaning node, but the browser flow has not passed after those fixes.

**PASS — account isolation:** The testing account could see only its own project, dataset, files, and conversations.

**BLOCKED — live model forecasting and EDA presentation:** No live model execution was attempted for the low-memory cold-8B condition.

- Authenticated browser workflows cannot run because this browser session contains no authenticated InsightOS profile.
- Live model execution cannot run safely while the 8B model is cold and available memory is low.
- Authenticated route latency, dataset preview timing, EDA timing, ETL timing, and dashboard reload timing remain not measured.
- `pg_stat_statements` is not installed, so call-count and slow-query evidence is unavailable.
- Redis has no cache/queue population in the baseline, so Redis optimization evidence is absent.

## 9. Next phase

Continue with evidence-driven implementation tracks:

1. Add browser-network capture or deterministic request-count tests for My Data duplicate fetching.
2. Investigate EDA reconnection and assistant-response finalization.
3. Verify chat forecasting through deterministic routing and admission tests.
4. Expand transformation integrity tests.
5. Verify dataset switching and conversation restoration under stale responses.
6. Repeatedly measure only the bottlenecks confirmed by evidence.
