# Original application environment

Read-only inspection on 2026-12-19 established that the running backend uses the original persistent application database. The live database address matched the application PostgreSQL container, and its mounted volume matches the deployment migration acceptance record. The verification PostgreSQL instance is separate.

| Check | Observation |
|---|---|
| Git | Branch `insightos-2`, HEAD `b63b128c49f38668323c37b3d5ee44f00cae6df9`, 17 tracked modifications and 32,916 untracked paths reported by Git |
| Backend and worker | Healthy, workspace source bind mounts at `/app`, network `insightos-acceptance_default`, addresses `172.19.0.5` and `172.19.0.6` |
| Database | Actual backend SQL session returned `insightos` at `172.19.0.3:5432`, matching `insightos-postgres`; host port `55438`; volume `insightos-acceptance_postgres_data`; Alembic `f44a1b2c3d4e` |
| Existing records | 34 datasets, 34 files, 69 conversations, 102 workflows. Dataset 31 has Ready file 31 |
| Redis and MinIO | Application aliases `redis:6379` and `minio:9000`. Host ports 6379 and 9000–9001. Volumes `insightos-acceptance_redis_data` and `insightos_minio_community_data` |
| Ollama | Host port 11434, PID 15068, version 0.40.23. Backend reaches it via `host.docker.internal:11434`. All four assigned tags were listed |
| Frontend | Vite process PID 20924 references InsightOs2 and listens on 127.0.0.1:5173. Repository configuration defaults the API proxy to port 8000. Exact runtime working directory not independently established |
| Health | Backend port 8000 returned HTTP 200 for health, database, Redis, and MinIO storage including all three application buckets. Direct MinIO liveness and Ollama version returned HTTP 200 |
| Separate verification | `insightos-draft1-verification-postgres` on 55432, `insightos-liveverify-redis-20261218` on 6380 and `insightos-liveverify-minio-20261218` on 9002 were inventoried only |

The frontend root and its database and storage health proxy routes each returned HTTP 200 over port 5173. This verifies frontend-to-backend connectivity at inspection time.

Historical volume reference: [Deployment migration acceptance](../../../docs/PHASE_3_STAGE_C2_1_DEPLOYMENT_MIGRATION_ACCEPTANCE.md).
