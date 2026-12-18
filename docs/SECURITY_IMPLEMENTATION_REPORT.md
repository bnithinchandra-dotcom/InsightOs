# Security implementation report

## Readiness

**Multi-user isolation verified in the tested environment.** This covers the API boundary, hosted database ownership relationships, original and derived storage retrieval and workflow and checkpoint recovery in a disposable environment. Shared production rollout remains subject to identity provisioning, ingress configuration, and staging acceptance.

## Changes

| Area | Files |
|---|---|
| Authentication and authorization | Added `backend/app/auth.py` and `backend/app/authorization.py`. Updated `backend/app/main.py`, `.env.example`, and backend requirements. |
| Ownership persistence | Updated user, conversation and model registry files under `backend/app/models`. Added migration `e71b92af460c_add_authenticated_sessions.py` and `backend/scripts/provision_legacy_account.py`. |
| Agent and workflows | Updated `backend/app/agent/api.py` and `backend/app/agent/tools.py` for verified owner propagation, scoped lists and checked recovery. |
| Frontend | Added `frontend/src/SessionGate.jsx` and its tests. Updated the request client, app entry and shell, data workspace, dashboard components and styles. Added a synthetic sales fixture so the unauthenticated static build contains no workbook-derived dataset aggregates. The original untracked JSON remains in the checkout and is excluded from the bundle. |
| Verification | Reworked the workspace tests around real credential flow. Existing service fixtures explicitly inject the test principal. Updated integration fixtures to register and authenticate, and agent mocks to assert owner propagation. |
| Documentation | Endpoint audit, authentication design, isolation tests and this implementation report. |

The application exposes password registration, login and logout, an authenticated profile endpoint, and an owner-authorized original-download endpoint. Project ownership remains the source for dataset and child-resource access. Standalone conversations now have explicit owners. Session expiry, account disablement, cookie signing, CSRF verification, no-store responses, CORS allowlisting and basic per-process authentication limits are implemented. Evidence validation, analytics contracts, model inference policy and existing stored artifacts were preserved.

## Verification

- Backend regression **1,114 passed, 4 service tests skipped**, with **637 passing subtests**. The skipped cases passed separately in the isolated run.
- Isolated integration **5 passed** with PostgreSQL, MinIO and Redis running in new disposable containers. Real authorized source and processed downloads, rejected cross-user requests, ingestion, normalization, data quality and checkpoint recovery were covered.
- Alembic has one head, `e71b92af460c`. Offline PostgreSQL SQL generation, a scratch migration from the previous head with legacy data, backend compilation and dependency check passed.
- Frontend `npm.cmd test -- --run` passed **87 tests across 13 files**. `npm.cmd run build` passed with Vite 8.3.4. `npm.cmd run lint` exited zero with two existing warnings. The project uses JSX and has no configured TypeScript check.

## Rollout gates

1. Review all legacy account identities and conversation rows with no verified owner. Activate reviewed users using the operator provisioning command after approval. Preserve rows that still need ownership evidence.
2. Approve database backup and migration, secret and CORS configuration, HTTPS ingress, private infrastructure ports, and backend restart for the intended environment. Use ingress rate limiting and registration controls appropriate to that environment. Application auth throttling is process-local.
3. Run the two-user browser checklist at the staging ingress, including logout, account switching, session expiry, downloads, and no confidential data in proxy/browser caches. Verify recovery only uses checkpoints associated with the authenticated workflow.
4. Approve external provider inference separately if required for staging acceptance. Password reset, email verification and multi-node abuse controls remain operational design work for an internet-facing signup policy.

The acceptance checkout remains on `integration/langgraph-acceptance` at `2007af2`. It started with 18 modified paths and five untracked files from prior work. The final working tree contains those changes plus this phase's additions. No commits, pushes, merges, rebases, resets, worktree deletions, live migrations, service restarts or live inference were performed.
