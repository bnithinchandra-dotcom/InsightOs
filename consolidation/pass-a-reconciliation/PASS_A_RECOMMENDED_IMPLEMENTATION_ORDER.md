# Pass A — Recommended Phase 2 Closure Order

This is a future-work sequence, not authorization to change code. Keep both
original worktrees and their backups read-only. Complete each gate before
moving to the next.

## 0. Preserve evidence and establish an independent target repository

- Preserve the current target exactly as audit evidence.
- Create a fresh independent Git clone/repository at a new staging location
  from an explicitly selected commit. Do not call `git worktree add` against
  the original repository and do not reuse the shared acceptance admin
  directory.
- Transfer only reviewed target files after source reconciliation. Verify the
  new `--git-dir`, common directory, branch/HEAD, index, clean status, and
  object-store independence before treating it as the working target.
- Do not delete or replace the current target as part of this investigation.

**Gate:** target Git administration is independent, and original worktree
metadata/status are unchanged.

## 1. Decide source authority by behavior, not timestamps

Use the per-file matrix to decide which behavior to retain. Start with:

- Authentication, session and user ownership:
  `backend/app/main.py`, `backend/app/models/user.py`,
  `backend/app/models/conversation.py`, `backend/app/agent/api.py`.
- Orchestration, state and provider contract:
  `backend/app/agent/orchestrator.py`,
  `backend/app/agent/specialist_agents.py`,
  `backend/app/agent/contracts.py`, `backend/app/agent/runtime.py`,
  `backend/app/agent/model_router.py`, `backend/app/agent/model_registry.py`,
  `backend/app/agent/checkpointer.py`.
- Dataset ingestion, normalization and deterministic analytics:
  `backend/app/parsing.py`, `backend/app/normalization.py`,
  `backend/app/preprocessing.py`, `backend/app/eda.py`,
  `backend/app/multi_dataset_analytics.py`,
  `backend/app/workflow_execution.py`.
- Dashboard generation, ownership, persistence and frontend contracts:
  `backend/app/agent/api.py`, `backend/app/models/dashboard_generation.py`,
  `backend/app/agent/dashboard_quota.py`,
  `frontend/src/Dashboards.jsx`, `frontend/src/api.js`,
  `frontend/src/ConversationWorkspace.jsx`.
- Model IDs, provider namespaces and preserved local weights:
  use `PASS_A_MODEL_RUNTIME_MAPPING.md` as the evidence boundary; do not
  treat an Ollama tag as a loader for the preserved primary checkpoint or
  adapter.

Do not treat archived source snapshots under `data/` as active runtime code.
Resolve test fixtures, CI and historical duplicates separately; a hash conflict
in a test cache/archive is not by itself a product-code change request.

**Gate:** every active behavior has one chosen target implementation, tests,
and an explicit record of retained or superseded behavior; all unresolved rows
have a named reason/owner.

## 2. Reconcile migration history before schema-dependent changes

- Use `PASS_A_MIGRATION_RECONCILIATION.md` to design supported upgrade paths
  from both existing heads and a fresh database.
- Preserve primary successful dashboard rows when moving to the reservation
  ledger schema. Define conversion for IDs, timestamps, dashboard references,
  cooldown state, and users with more than five recent successes.
- Review common revision files that differ across trees. Do not reuse a
  revision ID with unreviewed alternate migration source.
- Verify only against disposable populated fixtures and an empty disposable
  SQLite DB; use PostgreSQL only after separate authorization.

**Gate:** one canonical head, no duplicate dashboard-ledger creation, no lost
ownership/history/quota data, and migration tests cover each supported source
revision. Do not proceed to a populated or production DB.

## 3. Unify local storage for desktop workflows

Future target files to reconcile:

- `backend/app/storage.py`
- `backend/app/storage_init.py`
- `backend/app/main.py` upload/download/delete routes (target and acceptance
  currently construct MinIO directly; primary delegates to the shared factory)
- `backend/app/service_health.py`
- `backend/tests/test_storage.py`
- `backend/tests/test_storage_init.py`
- `backend/tests/test_service_health.py`
- `backend/tests/test_upload_flow.py`

Ensure all route and health/init paths use one injected storage abstraction.
Health reporting should distinguish disabled/not-required Redis from a
connected healthy service; desktop currently reports Redis available without
connecting.
Run a desktop-mode API-level upload/read/list/delete round trip with a
temporary filesystem root, isolated database and no MinIO/Docker.

**Gate:** the same file is readable after a second client/app instance starts;
owner checks, metadata, errors and cleanup are verified.

## 4. Close quota and API/frontend contracts

Future target files:

- `backend/app/agent/account_budget.py`
- `backend/app/agent/dashboard_quota.py`
- `backend/app/agent/api.py`
- `backend/app/main.py`
- `frontend/src/Dashboards.jsx`
- `frontend/src/Dashboards.test.jsx`
- `backend/tests/test_account_model_budget.py`
- `backend/tests/test_dashboard_quota.py`

Keep the required 24,000-token/five-hour account policy and five-success/
three-hour dashboard policy. Align denial copy and frontend response fields.
Add exact cooldown-boundary, API payload, failure-settlement, concurrency and
cross-database tests.

**Gate:** backend and frontend consume the same contract; no failed generation
counts; one successful saved dashboard increments exactly once.

## 5. Confirm model runtime mapping without changing artifacts

Keep all existing weights, adapters, tokenizers and configs unchanged.
Reconcile orchestrator/specialist model IDs with the registry, provider config,
and runtime loader. A local artifact path must not be inferred from a model ID.
If the runtime intentionally uses an external Ollama service, document that
external dependency and do not claim the primary model artifacts are active.

**Gate:** model name, provider, exact artifact or external endpoint, tokenizer,
and loader are explicitly mapped and tested without substituting a different
checkpoint.

## 6. Reconcile active documentation and provide acceptance prerequisites

- Preserve all 22 primary-only Markdown files and both unique end-to-end
  reports until disposition approval.
- Restrict the two end-to-end reports pending environment/account sensitivity
  review. Revalidate their implementation claims before converting findings to
  current instructions.
- Select an existing project-provided raw sample and approved provider; do
  not invent data or read `.env` to discover credentials.

**Gate:** source-data sample and provider are approved, upload is proven local,
and a fresh disposable SQLite database is ready.

## 7. Run the browser acceptance and complete evidence

Use a controlled Chrome session and Computer Use, not API-only tests. Register
a reserved example.com-style disposable account with a temporary password
that never appears in logs/screenshots. Test sign-in, upload, dashboard save,
two independently checked questions, two graph edits, refresh persistence,
quota correctness and cleanup. Capture the required screenshots and record
versions/commands/results. If cleanup is unsupported, leave a clear manual
cleanup record and preserve only the isolated test DB until cleanup is
authorized.

**Gate:** all required acceptance items pass in the actual UI; failures remain
explicitly blocked/failed. Do not begin Phase 3 until the technical matrix,
migrations, storage and full E2E report are reviewed.

## Exit criteria

Stage 2 can pass only after the independent target is established, active
source conflicts are resolved, migration conversion is safe, local upload
works, retained model mapping is explicit, documentation decisions are
approved, tests pass in the target, and the complete UI acceptance succeeds.
Pass A itself implements none of these changes.
