# Phase 3 Stage C2.1 — Deployment and Database Migration Acceptance

**Assessment date:** 2026-12-07 (local time)

**Overall decision:** **BLOCKED — do not migrate or restart yet**

## 1. Scope and exclusions

This is a read-only operational assessment of the local acceptance stack and the C2.1 migration chain. No C2.1 application source, migration, configuration, or prior report was changed. This document is the only file added for this task.

The existing API, PostgreSQL, Redis, MinIO, and worker were not stopped, restarted, or modified. No migration, backup, restore, stale-record recovery, or application-database write was performed. Database inspection used read-only transactions. No Ollama request, inference, or benchmark was performed.

Status labels below mean:

- **PASS** — directly verified with evidence in this report.
- **FAIL** — a required condition was tested and failed.
- **BLOCKED** — execution or readiness is prevented by an unmet prerequisite or missing authorization.
- **NOT TESTED** — no test was performed.
- **RISK ACCEPTED** — an explicitly authorized risk; none was accepted here.

## 2. Repository and worktree preservation

- **PASS:** branch is `integration/langgraph-acceptance`.
- **PASS:** HEAD is `2007af24a80fde574c507de2b9946b490ee941c9`.
- **PASS:** these match the supplied expected branch and HEAD.
- At the start of this assessment, `git status --short` showed 77 modified tracked paths, 64 untracked files, and no staged changes. Existing changes include the C2.1 backend source and four untracked migration files. They were preserved.
- The source is not an immutable commit artifact: the working tree is dirty, and some C2.1 implementation/migration files are untracked. The running backend bind-mounts this working tree. A future restart would therefore load the then-current working-tree files, not a clean artifact identified by HEAD alone.
- The report is the only new untracked file from this assessment. No commit, reset, clean, stash, branch switch, push, merge, or rebase occurred.

The working-tree state is a deployment reproducibility risk. Do not remove or normalize any pre-existing changes as part of deployment.

## 3. Operational discovery

### Backend process and source mapping

- The serving container is `insightos-backend`, image `insightos-acceptance-backend`.
- The container is running and exposes port 8000 on loopback only.
- `docker top insightos-backend` showed Uvicorn PID 544 with command `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Container working directory is `/app`; no `--reload` option is present.
- The bind mount maps `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance\backend` to `/app`.
- A separate read-only Python import probe inside the container resolved `app.main` to `/app/app/main.py` and `app.agent.api` to `/app/app/agent/api.py`. The running PID's `sys.modules` was not directly introspected.
- Container start time was `2026-12-06T06:48:26.809590889Z`. On the mounted host checkout, `main.py` was modified at `2026-12-06T12:48:58.5381644Z` and `api.py` at `2026-12-06T19:19:06.4557071Z`, both after the process started.

**PASS — stale loaded application diagnosis:** the current mounted source defines and registers the route, but the active process started before the relevant source files' current modification times and has no reload mode. Its in-memory OpenAPI omits the route. Together, the command, working directory, bind mount, file timestamps, and live OpenAPI provide direct evidence that this process has not loaded the current source version. The process was not restarted.

The current source route definitions are in [`api.py`](../backend/app/agent/api.py#L2119) and [`api.py`](../backend/app/agent/api.py#L2652); the chat router is included in [`main.py`](../backend/app/main.py#L215).

### Health and routes

- **PASS:** `GET http://127.0.0.1:8000/health` returned HTTP 200 with `{"status":"healthy","service":"InsightOS","version":"0.1.0"}`.
- **FAIL:** the running API's OpenAPI did **not** contain either stream-test POST route.
- **PASS:** the running API's OpenAPI did contain the normal buffered chat message route.
- **PASS:** Docker reported PostgreSQL, Redis, MinIO, and worker health checks as healthy. The backend has no Docker healthcheck, but its HTTP health endpoint returned 200.
- No authenticated request or stream was sent to the running API.

### Actual application database target

The backend's configured database URL was parsed inside the container and only non-secret fields were reported:

- Driver: PostgreSQL via `psycopg`.
- Service target: `postgres:5432` inside the Compose network.
- Database: `insightos`.
- PostgreSQL version: `16.15`.
- Persistent Docker volume: `insightos-acceptance_postgres_data`.
- **PASS:** a read-only connection succeeded; database timezone is `Etc/UTC`.
- Database size at inspection: 11,443,223 bytes.

No password, token, connection string, or sensitive environment value was printed. The database revision was queried from the application database, not inferred from `.env` or the checkout.

## 4. Database revision and migration review

### Revision graph

- **FAIL:** application database revision is `d4b8e3f21a67`, not the acceptance checkout head.
- **PASS:** the checkout reports one Alembic head, `c21c0f1e2a73`.
- **PASS:** `alembic history --verbose` shows a single linear path from the live revision to the checkout head:

  `d4b8e3f21a67 → e71b92af460c → af134abe7230 → b42f20ce18a7 → c21c0f1e2a73`

- All four pending migration files are present. The running container's mounted checkout also reports `c21c0f1e2a73` as its Alembic head.

### Migration effects and data transformations

The four pending files are:

- [`e71b92af460c_add_authenticated_sessions.py`](../backend/app/migrations/versions/e71b92af460c_add_authenticated_sessions.py)
- [`af134abe7230_add_account_model_cooldown.py`](../backend/app/migrations/versions/af134abe7230_add_account_model_cooldown.py)
- [`b42f20ce18a7_isolate_stream_test_conversations.py`](../backend/app/migrations/versions/b42f20ce18a7_isolate_stream_test_conversations.py)
- [`c21c0f1e2a73_add_conversation_history_classification.py`](../backend/app/migrations/versions/c21c0f1e2a73_add_conversation_history_classification.py)

**`users` and `auth_sessions`:**

- `e71b92af460c` adds nullable `password_hash` and non-null `disabled` with server default `false`.
- It creates `auth_sessions` with `token_digest` as the 64-character primary key, non-null user FK with `ON DELETE CASCADE`, non-null expiry, and indexes on user and expiry.
- It adds nullable `conversations.owner_user_id`, a users FK with default `NO ACTION` behavior, and an owner index.
- Ownership backfill derives a candidate only from a project or dataset's parent project, only when parent owners do not conflict, and only if no related workflow has a conflicting owner. It does not infer a conversation owner solely from a workflow owner.
- Read-only counts against the current data show 34 conversations: 23 eligible for this backfill, 11 with no parent owner, zero conflicting project/dataset owners, and zero workflow-owner conflicts among eligible candidates. The two stale conversations described below are in the no-parent-owner category and will remain ownerless after this migration.
- `af134abe7230` adds non-null `model_tokens_used` with server default `0` and nullable `model_cooldown_until`. It does not reconstruct historical token usage.

**`conversations`, stream reservation and finalization:**

- `b42f20ce18a7` adds non-null `is_stream_test` defaulting to `false`; it adds nullable per-user reservation ID and expiry fields.
- It positively marks stream-test history from message metadata, known stream-test error codes, or a stream marker in workflow `source_scope`.
- `c21c0f1e2a73` adds non-null `history_class` with default `'normal'`, nullable stream receipt/dispatch/settlement/finalization fields, non-null finalization attempt count defaulting to zero, and nullable finalization completion time.
- It classifies marked stream history as `stream_test`, history with a workflow whose `source_scope` is a dictionary as `normal`, and otherwise uses `legacy_unverified`. It does not delete records or change conversation/workflow Processing states.
- These migrations add no stream-reservation uniqueness constraint or index, and no new FK for stream metadata.

**`conversation_messages`, workflows and related tables:**

- The pending migrations do not add, delete, or rewrite message rows. `b42f20ce18a7` reads message metadata to identify positively evidenced stream-test conversations.
- They do not modify workflow task, task dependency, or PostgreSQL checkpoint tables.
- At inspection, exact row counts were: 1 user, 34 conversations, 40 workflow executions, 74 messages, 47 workflow tasks, and 48 task dependencies.
- Current pre-migration constraints include conversation status/processing-state checks; workflow status/current-step checks; message role/positive-sequence checks and unique `(conversation_id, sequence)`; and the existing project/dataset/workflow/message foreign keys and indexes.
- The migrations' new FK, PK, indexes, nullability and defaults were reviewed in source. No pending **upgrade** operation deletes rows or drops existing columns.
- Downgrades are not a safe rollback: `e71` drops ownership/session/authentication data, `af134` drops usage/cooldown data, `b42` refuses downgrade when stream isolation or reservations exist and otherwise drops that state, and `c21` drops history classification and stream finalization data. Use a verified backup/restore plan rather than `alembic downgrade`.

### Constraint mismatch found

**FAIL — model/migration constraint parity:** [`Conversation`](../backend/app/models/conversation.py) declares `ck_conversations_history_class`, restricting values to `normal`, `stream_test`, and `legacy_unverified`. The `c21c0f1e2a73` migration adds and populates the column but does **not** create that check constraint. The live database is still at `d4b8e3f21a67`, so the post-migration schema has not been observed; based on the migration code, this check will remain absent. The prior disposable run compared selected column sets, not full constraint parity, so it did not catch this. The C2.1 source/migration is frozen under this task; no correction was made. This discrepancy must be resolved through a separately authorized review/correction before declaring migration acceptance.

The upgrade appears additive and the earlier migration graph is unambiguous, but the missing check constraint and unresolved ownerless Processing conversations mean this is **not approved or ready to execute**.

## 5. Backup readiness and rollback

### Current evidence

- `pg_dump` and `pg_restore` are installed inside `insightos-postgres`, both version 16.15.
- Host C: had 180,503,142,400 bytes free when checked. The database itself was approximately 11.4 MB; the Postgres data volume also reported ample free space.
- No backup was found in the checked acceptance, backend, or sibling `backups` directories. This is not an exhaustive search of all user storage.
- Proposed target, outside the repository:

  `C:\Users\NITHIN\Documents\InsightOS-Backups\2026-12-07\insightos-pre-c2-1.dump`
- The target file and parent directory do not currently exist.
- **NOT TESTED:** no backup was created, no archive integrity check was run, and no restore test was completed.

### Exact backup procedure for a separately authorized operation

After authorization, create the parent directory and refuse to overwrite an existing target. This Python/PowerShell form preserves the binary custom archive and does not print container credentials:

```powershell
$backup = 'C:\Users\NITHIN\Documents\InsightOS-Backups\2026-12-07\insightos-pre-c2-1.dump'
New-Item -ItemType Directory -Path (Split-Path $backup -Parent) -Force | Out-Null
@'
import subprocess
from pathlib import Path

target = Path(r'C:\Users\NITHIN\Documents\InsightOS-Backups\2026-12-07\insightos-pre-c2-1.dump')
with target.open('xb') as archive:
    result = subprocess.run(
        ['docker', 'exec', 'insightos-postgres', 'sh', '-c',
         'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
        stdout=archive,
        check=False,
    )
if result.returncode:
    raise SystemExit(result.returncode)
'@ | python -
```

Do not continue if the command fails or leaves a partial file; preserve it for review rather than silently deleting it. A custom database dump does not include cluster-wide role definitions. Any additional globals backup would contain sensitive role material and must be separately authorized and stored with restricted local ACLs.

After creating a backup, inspect the archive with `pg_restore --list` and perform a full restore test against a separate PostgreSQL 16 disposable instance. Verify the restored Alembic revision, representative row counts, constraints/FKs/indexes, and the two Processing records before calling the backup recoverable. A TOC listing alone is not a restore test.

**BLOCKED — backup readiness:** there is no verified backup or restore evidence, so migration must not proceed. The listed free space and installed tools establish feasibility only, not recoverability. Database-only backup also does not preserve MinIO objects; a complete application-data recovery plan must account for local object storage separately.

### Rollback/recovery procedure

Do not use the pending Alembic downgrades as rollback. Preserve the pre-migration archive and the original database. If recovery is required, restore the archive to a separate local PostgreSQL 16 database/instance, validate it, and only then consider a separately authorized connection-target change. Do not overwrite the migrated database or change live configuration until the restored copy has been verified.

## 6. Stale Processing record disposition

Two records remain in `Processing`. References below are assessment labels only; raw conversation/workflow IDs and message content are omitted.

| Record | Current evidence | Disposition |
|---|---|---|
| **A** | Approximately 36.50 hours old. Conversation is `Processing`; one related workflow is `running`, with no completion timestamp, `current_step=0`, no persisted task, no checkpoint/write row, one user message, and no assistant message. A processing token is present and matches the workflow idempotency key. The workflow's owner row exists and its `conversation_id` matches the conversation, but the conversation has no owner column in the current schema, no project, and no dataset. | **Cannot be safely determined; leave untouched.** Dispatch and token settlement are unknown. |
| **B** | Approximately 26.71 hours old. Same observable state as A: one running related workflow, no completion timestamp/task/checkpoint/final assistant message, processing token matches idempotency key, workflow owner row exists, but no conversation owner/project/dataset. | **Cannot be safely determined; leave untouched.** Dispatch and token settlement are unknown. |

The live schema predates stream receipt/dispatch/settlement and reservation fields, so their absence cannot be interpreted as proof that no inference was dispatched or no tokens were consumed. The existing source scope and message metadata contain no stream-test marker, but they do not prove whether an older model request reached a provider. Neither record has a final assistant message.

The existing recovery handler requires the authenticated workflow owner **and** `conversation.owner_user_id` to match, as well as a normal/stream-test history classification. The current schema has no conversation owner. The `e71` backfill will not infer one from the workflow owner and will leave both records ownerless. Consequently the supported recovery route cannot safely reconcile either record after migration without a separately approved ownership/recovery decision. Replaying could duplicate an unknown provider operation or misstate usage. No state was changed.

## 7. Deployment runbook and authorization gates

This is a local acceptance deployment only, not production certification. Do not run any command below until each listed approval is independently explicit.

### Preconditions

1. Obtain **separate database-migration approval** naming the exact source revision and `d4b8e3f21a67 → c21c0f1e2a73`.
2. Obtain **separate backend/worker quiescence and restart approval**. Approval to migrate does not authorize stopping/restarting the application; approval to restart does not authorize a migration.
3. Resolve the missing history-class check constraint through an authorized migration review/correction, without changing frozen source under this task.
4. Decide the disposition/ownership of stale records A and B. Migration/restart approval does not authorize record recovery.
5. Create and verify the backup and complete a separate PostgreSQL 16 restore test. Confirm target path, protected local permissions, and adequate free space.
6. Confirm branch/HEAD and review the exact dirty worktree again. The active source is a bind-mounted working tree, not an immutable image-only artifact.
7. Announce a maintenance window, close local clients, stop new writes, and drain/stop the worker. If writes cannot be quiesced, do not migrate.

### Operation 1 — Database migration (requires its own approval)

Expected start: `d4b8e3f21a67`. Expected end: `c21c0f1e2a73`.

After the separate quiescence approval and verified backup, use the Compose service's environment and mounted acceptance source:

```powershell
docker compose run --rm --no-deps backend alembic upgrade head
docker compose run --rm --no-deps backend alembic current
```

Require the second command to report exactly `c21c0f1e2a73`. Stop on any unexpected starting revision, migration error, or unexpected data change. Do not run `alembic downgrade` as rollback.

### Operation 2 — Backend deployment/restart (requires separate approval)

Only after the migration result is known and compatible with the source:

```powershell
docker compose start backend worker
```

If the services were not previously stopped as part of the approved maintenance window, do not restart them merely because the database migration was approved. Do not restart PostgreSQL, Redis, MinIO, or Ollama for this change.

### Post-deployment verification

After both authorized operations:

1. Confirm backend and worker containers are running; check `GET /health`.
2. Fetch `/openapi.json`; verify both isolated stream-test POST routes and the normal buffered message route.
3. Verify unauthenticated access rejection and account/ownership controls without sending provider work.
4. Run the existing mocked integration suite from `backend`:

   ```powershell
   python -m pytest -q tests/test_agent_streaming_integration.py
   ```

5. Verify the normal buffered greeting through a deterministic fixture, not Ollama.
6. Do not send an authenticated stream-test request to the normal running API unless the provider is confirmed to be mocked. No live Ollama inference is permitted in this acceptance.
7. Recheck the database revision, constraints, ownership/history invariants, row counts, and stale-record dispositions. Do not use any recovery endpoint for A or B without its separate approval.

The current active API does not expose a mock-provider switch established by this assessment. Therefore, authenticated end-to-end streaming/persistence verification against the migrated application database requires a separately reviewed deterministic-provider harness; it must not be substituted with a live inference request.

## 8. Commands executed and actual results

All commands were read-only except local HTTP GETs and imports:

- `git branch --show-current`, `git rev-parse HEAD`, `git status --short`: expected branch/HEAD; 77 modified tracked paths, 64 pre-existing untracked files, zero staged.
- `docker ps`, `docker inspect`, `docker top`: identified the Uvicorn container/process, command, working directory, start time, bind mount, and dependency health states.
- `Invoke-WebRequest http://127.0.0.1:8000/health`: HTTP 200, healthy response.
- `Invoke-RestMethod http://127.0.0.1:8000/openapi.json`: stream-test routes absent; buffered route present.
- Read-only container import probe: current checkout import resolution `/app/app/main.py` and `/app/app/agent/api.py`.
- Read-only SQLAlchemy/PostgreSQL queries in `SET TRANSACTION READ ONLY` transactions: confirmed target, PostgreSQL version, revision, table schema, constraints, row counts, stream/usage evidence availability, stale workflow metadata, and database size; each transaction was rolled back.
- `alembic heads`, `alembic history --verbose`, and `docker exec -w /app insightos-backend alembic heads`: one target head and the linear migration chain; no migration was run.
- `pg_dump --version`, `pg_restore --version`, `df`, and `Get-PSDrive C`: tools present and free-space values reported above; no backup was created.
- No tests, live migration, restore test, backend restart, authenticated stream, workflow recovery, or inference was performed in this assessment.

The earlier isolated Alembic dry run and mocked tests are documented in the [prior C2.1 issue-resolution report](./PHASE_3_STAGE_C2_1_ISSUE_1_2_RESOLUTION_REPORT.md): the scratch database was upgraded and then removed; the report records six conversations, four workflows, one message, and matching column sets. That evidence is from a disposable database only, did not test backup restoration or full constraint parity, and is **not** evidence that the live database is ready.

## 9. Acceptance decision and outstanding actions

- **PASS:** acceptance branch and HEAD match the supplied reference.
- **PASS:** API, database, Redis, MinIO, and worker responded/reported healthy at the checks described above.
- **FAIL:** active API OpenAPI does not expose the C2.1 stream-test routes; backend restart remains pending.
- **FAIL:** application database remains at `d4b8e3f21a67`, not the target head.
- **FAIL:** the target migration omits the model-declared `ck_conversations_history_class` check.
- **BLOCKED:** migration readiness, because no verified backup/restore exists and the two stale records remain unresolved.
- **BLOCKED:** deployment/restart and post-deployment checks, because no separate approvals were supplied.
- **NOT TESTED:** live migration, backup creation, restore, authenticated production-process streaming, and all Ollama inference.
- **RISK ACCEPTED:** none.

Operational acceptance is **not complete**. No live operation was performed. Before proceeding, obtain separate approval for database migration and backend/worker quiescence/restart, resolve the constraint mismatch through an authorized review, establish backup/restore readiness, and decide the two stale records without replaying or mutating them in this assessment.
