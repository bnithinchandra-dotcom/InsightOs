# Draft 1 environment recheck

## Frontend restoration

The acceptance run began on `insightos-2` at `b63b128c49f38668323c37b3d5ee44f00cae6df9`. Git reported 32 modified tracked files and 32,925 untracked paths, with seven evidence directories inaccessible. The existing frontend dependencies were present and port 5173 was free. No inherited Vite API overrides or frontend environment files supplied a different target.

Started `npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort` with working directory `<local home>\Desktop\InsightOs2\frontend`. Vite 8.3.4 reported ready in 990 ms. Listener PID 10876 was Node. Both the root and Vite entry module returned 200. The unchanged Vite configuration routed `/health` and `/api` to `http://localhost:8000`. The four health routes returned 200 through port 5173, and the protected conversation route returned the same 401 `authentication_required` as the direct backend call.

Backend, worker and infrastructure reported healthy. A read-only probe through the backend engine reconfirmed `insightos` on `172.19.0.5:5432`, host port 55438, original volume `insightos-acceptance_postgres_data` and Alembic revision `f44a1b2c3d4e`. Aggregate record counts matched the prior baseline below. Dataset 31 still had Ready file 31 and a 127,606-byte raw MinIO object. The backend saw the four assigned Ollama tags. Vite was left running. No pre-existing process was restarted.

## Previous read-only baseline

Baseline on 2026-12-19. Branch `insightos-2`, HEAD `b63b128c49f38668323c37b3d5ee44f00cae6df9`. Git reported 32 modified tracked files and 32,921 untracked paths. Seven inaccessible evidence directories could not be enumerated. The historical inventory is preserved in [Original environment identity](ORIGINAL_ENVIRONMENT_IDENTITY.md).

| Check | Observation |
|---|---|
| Application services | `insightos-backend` and `insightos-worker` were healthy at `172.19.0.4` and `172.19.0.6`, with `/app` mounts. Backend health on loopback port 8000 returned 200. |
| Actual database | A read-only transaction opened through the backend's configured engine returned database `insightos` at `172.19.0.5:5432`. Docker mapped PostgreSQL to loopback port 55438 and mounted `insightos-acceptance_postgres_data`. Alembic returned `f44a1b2c3d4e`. The historical IP differs, but the new SQL server address matches the current PostgreSQL container and the original volume. |
| Aggregate records | 19 users, 15 projects, 34 datasets, 34 files, 69 conversations, 102 workflows, 1 dashboard. Dataset 31 has Ready file 31. MinIO returned raw object metadata with a size of 127,606 bytes. |
| Redis and MinIO | Backend configuration reported `redis:6379` and `minio:9000`. Mounted volumes were `insightos-acceptance_redis_data` and `insightos_minio_community_data`. Loopback ports were 6379 and 9000–9001. Backend dependency health and MinIO liveness returned 200. |
| Ollama | Initially unavailable on 11434. Later returned HTTP 200 and backend-side discovery confirmed all four assigned tags through `host.docker.internal:11434`. The first successful host residency check returned zero resident models. |
| Frontend | No listener on recorded port 5173 on either check. `frontend/vite.config.js` defaults to `http://localhost:8000` and supports environment overrides. There was no running proxy target to verify. |

Reproduce inventory with `docker ps`, targeted `docker inspect` for network and mounts, and `netstat -ano -p TCP`. For SQL, open `app.database.engine` inside the backend container, issue `SET TRANSACTION READ ONLY` first, then query `current_database()`, `inet_server_addr()`, `inet_server_port()`, `alembic_version`, and aggregate counts in the named application tables. Check file 31 with a MinIO stat through `app.storage.get_storage_client()`. Query Ollama `/api/tags` from the backend using its configured URL.

## 2026-12-19 post-recovery recheck

The browser session became available and confirmed the authenticated workspace. Branch and HEAD remained `insightos-2` / `b63b128c49f38668323c37b3d5ee44f00cae6df9`. Frontend port 5173 and backend port 8000 were responsive; backend health returned 200.

The backend alone had been restarted, with start time `2026-12-19T18:19:48Z`. PostgreSQL, worker, Redis and MinIO retained their earlier start times. PostgreSQL remained `insightos` at `172.19.0.5:5432`, host port 55438, revision `f44a1b2c3d4e`, on `insightos-acceptance_postgres_data`. Redis returned PONG and retained `insightos-acceptance_redis_data`; MinIO retained `insightos_minio_community_data`. Ollama's host endpoint returned 200 and exposed the assigned model tags. No data-service volume was replaced or restarted.

The live API and read-only ownership checks confirmed project 3 belongs to internal user reference U-2 and contains Dataset 31. See [Dataset access reconciliation](DATASET_ACCESS_RECONCILIATION.md) for API outcomes, file status and scope.
