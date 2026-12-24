# Dataset access reconciliation

Date: 2026-12-19

## Result

**Dataset listing and access are verified; no authorization or listing defect was found. Dataset 31/file 31 is legitimately accessible to the authenticated user.**

The earlier empty-library observation was taken before the dataset view had finished loading. After it settled, the browser showed ten datasets. The authenticated API returned the same ten records without pagination parameters or a hiding filter.

## Identity and scope

- The existing browser session was authenticated as internal test reference **U-2**. The backend session principal resolved to user ID 2; the account email, password and session credentials are intentionally omitted.
- `GET /api/v1/projects` returned HTTP 200 with project 3, **Chat uploads**.
- Read-only database inspection confirmed project 3 has `user_id=2` and Dataset 31 has `project_id=3`.
- `GET /api/v1/projects/3/datasets` returned HTTP 200 with all ten datasets, including Dataset 31. The frontend calls this project-scoped endpoint directly; this response is an unpaged array.
- `GET /api/v1/datasets/31/files` returned HTTP 200 with one file, ID 31. `GET /api/v1/datasets/31/files/31` returned HTTP 200.

No ownership, project association, permission or account changes were made.

## Dataset 31 and normalized artifact

| Check | Observation |
|---|---|
| Dataset | 31, `Dataset1.xlsx`, project 3 |
| File | 31, `Dataset1.xlsx`, associated with Dataset 31 |
| File status | `Ready` |
| Normalization status | `Ready` |
| Parsed rows and columns | 1,017 rows, 25 columns; 13 headers are blank |
| Normalization endpoint | `GET /api/v1/datasets/31/files/31/normalization` returned HTTP 200 with a normalization result |

Dataset 31 is therefore accessible and its file and normalized artifact are available to U-2. It was not necessary or appropriate to change ownership or bypass authorization.

## Request-path investigation and recovery

The first analysis attempt ran while the backend process was older than the mounted workflow source. Its planner proposed listing files for dataset 3; the existing scope validation rejected the mismatched action, so it did not access another dataset. After recovery was authorized, only `insightos-backend` was restarted. It started at `2026-12-19T18:19:48Z`; PostgreSQL, the worker, Redis and MinIO retained their earlier start times and original volumes.

After the restart, Dataset 31 remained correctly visible and scoped, but its specialist schema inspection was blocked before EDA with `agent_inspection_blocked` (“Data Intelligence did not complete its evidence review”). The file's blank headers are a possible complication, not a proven cause; the persisted task does not establish a more specific cause. No production code change was made and no Dataset 31 analysis result is claimed.

The authenticated user already had another suitable dataset: Dataset 27/file 27, `Dataset1_Cleaned.xlsx`, also Ready and normalized. It was used for the bounded live acceptance recorded in [Authenticated dataset acceptance](AUTHENTICATED_DATASET_ACCEPTANCE.md).

## Environment identity

- Branch `insightos-2`, HEAD `b63b128c49f38668323c37b3d5ee44f00cae6df9`.
- PostgreSQL database `insightos`, server `172.19.0.5:5432`, host port 55438, Alembic revision `f44a1b2c3d4e`, original volume `insightos-acceptance_postgres_data`.
- Redis and MinIO remained healthy on their original volumes. Ollama's existing endpoint returned HTTP 200 and exposed the configured 1.7B, 8B, 4B Instruct and 0.6B tags. No model was downloaded, replaced or removed.
- Frontend and backend health checks returned HTTP 200.

The database, user, project, source dataset and source file records were not modified. The authorized backend-only restart did not restart or replace data services.
