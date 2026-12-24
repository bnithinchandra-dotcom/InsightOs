# Phase 3 - Cleaning and preprocessing implementation report

## Status

The existing partial Phase 3 implementation was rechecked and extended. The
deterministic plan, preview, confirmation, artifact-registration, provenance, source
preservation, and account-isolation path is implemented and covered by API tests.
Safe type conversion and numeric outlier detection/removal were added to the
supported registry and chat planner. This is substantial Phase 3 progress, but not
full acceptance: several chat operations, a dedicated original-versus-cleaned
comparison, and multi-table selection through chat remain outstanding.

## Defect corrections completed

The specific defects found by the Phase 3 final acceptance audit were corrected:

- Mean, median, and mode chat target-column routing now uses the normal branch
  control flow. Numeric strategies require numeric columns, mode requires a
  categorical/text column, and missing or ambiguous targets are rejected clearly.
- Cleaning-plan target validation now distinguishes operations using `columns`
  from category mapping using `column`. Canonical registry resolution validates
  category mappings and required business-rule prerequisites.
- The original-versus-cleaned endpoint rejects identical source/cleaned file IDs,
  validates both files in the owned dataset, validates persisted provenance fields,
  cross-checks source/output fingerprints, and recomputes the execution-key identity.
- Comparison numeric aggregation now supports Decimal, integer, floating-point,
  mixed, empty, and all-null numeric inputs. Empty and all-null columns are reported
  as explicitly unavailable.
- The conversation workspace comparison view now displays missing-value changes,
  numeric before/after summaries, removed/added columns, type changes, row/column
  counts, duplicate changes, operations, and unavailable statistics.
- Boolean and string categorical columns now share mode-imputation chat routing.
- Cleaned artifacts can be discovered across conversations for the same owner and
  dataset using persisted source/output provenance, rather than the original
  conversation ID.

## Existing implementation reused

The acceptance checkout already contained a bounded PyArrow transformation registry,
normalized-source verification, persisted preprocessing executions, processed-object
storage, dataset-file registration, ownership checks, cleaning-plan endpoints, and
the preview/confirmation UI. This continuation reused those components; it did not
add a separate engine, storage service, database schema, or migration.

Plan identity binds the source checksum, selected table, normalized-table fingerprint,
canonical steps/configuration, and engine version. Plans are conversation-scoped and
expire after 30 minutes. Confirmation validates owner, conversation, plan fingerprint,
expiry, source checksum, and normalized-table fingerprint. Fit-based parameters are
recomputed from the verified source at confirmation and are not returned in the plan
response. Idempotency keys protect execution and cleaned-file registration.

Confirmed plans write a new Parquet object, verify it after storage, register a
distinct DatasetFile, normalize and read it back, and compare the read-back table
with the executed result. The original source is not overwritten. Provenance records
the operation plan, source/output fingerprints, row/column counts, and cleaned-file
identity. Existing ownership checks prevent cross-account access.

## Supported transformations

The bounded registry and plan API support the existing string normalization,
duplicate removal, missing-value handling, and numeric clipping operations, along
with:

- Safe, explicit type conversion. Text-to-date/timestamp conversion requires an
  explicit format; invalid and precision-losing conversions are rejected.
- IQR and Z-score numeric outlier detection. Detection preserves values and reports
  bounded aggregate counts in preview/lineage.
- Explicit IQR-based outlier row removal, in addition to IQR clipping.

Preview executes deterministically in memory, reports before/after shape and available
per-step effects, and states that the source remains unchanged. A regression also
verified that outlier-detection counts survive the aggregate-summary allowlist without
exposing source values.

The chat planner routes supported type-conversion and outlier requests only when
targets and required options are explicit. It requires a date format for text-date
conversion and does not infer a Z-score removal/replacement policy.

## UI and remaining gaps

The conversation workspace has a cleaning preview with before/after shape and
available effects, an explicit confirmation action, and cleaned-file/history
presentation with download links. Component tests pass; no browser against a live app
was used.

Remaining gaps:

- Z-score outlier replacement/removal is not
  supported.
- Multi-table chat selection now supports explicit table names/indexes for this chat
  route, but broader stale-selection integration coverage remains limited.
- No live application workflow or live-storage/database acceptance was run.

## Repository state after correction

- Branch: `integration/langgraph-acceptance`
- HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`
- Existing tracked and untracked work was preserved.
- No commit, push, merge, rebase, reset, clean, stash, branch switch, migration, or
  live-service restart was performed.

## Read-only CSV verification

The CSV at C:\Users\NITHIN\Downloads\archive (4)\Indian_Students_Data.csv was read in
read-only streaming mode. Every column was explicitly treated as text to avoid date
inference; only headers and aggregates were emitted, never row values.

- Shape: 19,955 rows x 10 columns.
- Null counts: zero in all columns (with empty fields treated as null).
- SHA-256 before and after the read: ea55f1cb73f4d2955af856833781a6796eeed2bd43b888e8be8e9b981b0ba378
- Checksums matched; the CSV was not modified.

## Validation

All commands ran from
C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance.

| Validation | Result |
| --- | --- |
| Consolidated preprocessing, cleaning, agent, and analytics selection | **188 passed, 81 subtests passed.** |
| Phase 2 pinned-file mismatch regression | `backend/tests/test_agent_orchestrator.py::OrchestratorTests.test_single_source_file_mismatch_and_ambiguous_column_fail_closed` now passes after changing mismatch handling to fail closed with `dataset_scope_mismatch`. |
| Outlier detection plan -> preview -> confirmation -> artifact read-back regression | **Passed.** Preview reported the detected count; output values remained unchanged. |
| Original-versus-cleaned API comparison regression | **Passed.** The test verifies row/missing-value changes and artifact fingerprints. |
| `npm test -- --run src/ConversationWorkspace.test.jsx` | **1 test file passed, 21 tests passed.** |
| `npm run build` | **Passed.** Vite production bundle built successfully. |
| Read-only CSV checksum/schema/aggregate check | **Passed; before/after SHA-256 matched.** |
| Scoped `git diff --check` | **Passed** for cleaning and report files. |

### Phase 2 failure assessment

The exact failing test is
`test_single_source_file_mismatch_and_ambiguous_column_fail_closed` in
`backend/tests/test_agent_orchestrator.py`. It currently checks an outcome in the
first mismatch case:

- It sends `What is the total price?`.
- The conversation context pins `file_id=12`.
- The resolved/available file is `file_id=11`.
- The test expects `outcome.error_code == "dataset_scope_mismatch"`.
- The orchestrator previously filtered pinned files before checking whether the pinned
  file existed, returning `file_selection_required`.
- The orchestrator now checks pinned-file availability first and returns
  `dataset_scope_mismatch` without selecting another file.
- The focused orchestrator suite passes with this fail-closed behavior.

The exact test is not present in baseline commit
`2007af24a80fde574c507de2b9946b490ee941c9`. The baseline test suite also does not
contain the selected-file mismatch contract. The baseline orchestrator contains the
older `file_selection_required` behavior for unresolved file selection; it does not
provide the newer mismatch contract represented by this test.

This mismatch was isolated from the cleaning engine. It is now resolved in the
intended security direction: an explicitly pinned file must never be silently replaced
by another resolved file. The narrow orchestrator regression passes.

The original Phase 3 verification above did not claim an unfiltered backend suite,
static type-check, live database/storage test, migration, service restart, or live chat
session. The later quota-continuation suite results are recorded in section G.

## Files changed in this continuation

- backend/app/preprocessing.py: safe aggregate outlier-summary fields.
- backend/app/preprocessing.py: added destructive explicit column-removal operation.
- backend/app/main.py: added original-versus-cleaned comparison API using persisted
  source/cleaned artifacts and preprocessing provenance.
- backend/app/agent/data_cleaning.py: added constant fills, category mapping, column
  removal, and explicit multi-table chat table selection.
- backend/app/main.py, backend/app/agent/data_cleaning.py, and
  frontend/src/ConversationWorkspace.jsx: cleaning-plan, routing, and preview work
  described above was present in the continued implementation.
- backend/tests/test_preprocessing.py, backend/tests/test_data_cleaning.py, and
  backend/tests/test_preprocessing_api.py: transformation, routing, and workflow
  regressions.
- backend/tests/test_data_cleaning.py: mean, median, mode, constant fill, category
  mapping, and column-removal intent routing regressions.
- backend/tests/test_preprocessing.py: Decimal, mixed numeric, empty, and all-null
  comparison aggregation regressions.
- backend/tests/test_preprocessing_api.py: category-mapping preview/confirmation,
  source preservation, invalid category configurations, comparison provenance,
  identical-ID rejection, and cross-account comparison denial.
- frontend/src/ConversationWorkspace.test.jsx: missing-value, numeric, unavailable,
  empty, and error-state comparison presentation.
- backend/tests/test_data_cleaning.py: explicit and ambiguous multi-table selection,
  string/boolean mode planning, and unsupported/ambiguous imputation targets.
- backend/tests/test_preprocessing.py: deterministic boolean and string mode execution.
- backend/tests/test_preprocessing_api.py: mean/mode plan-preview-confirm-artifact
  flows, new-conversation cleaned-artifact discovery, cross-account denial,
  stale normalized-table fingerprint, cross-table confirmation, removed/added
  comparison columns, cleaned fingerprint mismatch, execution-key mismatch,
  and wrong source/output relationship.
- frontend/src/ConversationWorkspace.jsx: cleaned artifact comparison presentation.
- This report.

The checkout had many unrelated pre-existing modifications. They were preserved;
no reset, stash, commit, push, merge, or rebase was performed.

## Final live acceptance status

The bounded defect corrections are implemented and pass automated regression suites.
Live acceptance remains pending because no live FastAPI application, PostgreSQL,
MinIO, browser session, or external storage acceptance was run. Mock/in-memory
tests are not represented as live verification.

## Final acceptance section — application stability and dashboard resource policy

### A. Repository state

- Checkout: `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`
- Branch: `integration/langgraph-acceptance`
- HEAD: `2007af24a80fde574c507de2b9946b490ee941c9` (unchanged)
- This checkout already had extensive modified tracked files and untracked project
  work at task start. Those changes were preserved; no branch switch, commit,
  push, stash, reset, clean, database operation, or service restart was performed.
- Files changed in this task: `backend/requirements.txt`,
  `backend/app/agent/api.py`, `backend/app/agent/automatic_dashboard.py`,
  `backend/app/agent/dashboard_quota.py`,
  `backend/app/main.py`, `backend/app/models/__init__.py`,
  `backend/app/models/dashboard_generation.py`,
  `backend/app/migrations/versions/d6f458ac12e1_add_dashboard_generation_quota.py`,
  `backend/tests/test_agent_api.py`, `backend/tests/test_dashboard_api.py`,
  `backend/tests/test_dashboard_quota.py`, `frontend/src/Dashboards.jsx`,
  `frontend/src/Dashboards.test.jsx`, `frontend/src/api.js`, and this report.
  `backend/app/agent/automatic_dashboard.py` and this report were already
  untracked at task start; they were updated in place.

### B. Phase 3 acceptance

**PARTIAL.** The earlier sections of this report document deterministic plan,
preview, confirmation, ownership, provenance, source preservation, artifact
registration, comparison and their focused regressions. That full cleaning matrix
was not rerun during this application-stability/quota task. The complete live
cleaning-to-analytics workflow, PostgreSQL/MinIO artifacts, and the remaining
multi-table/stale-selection cases remain unverified here. The prior report's
documented unsupported operations and gaps remain open; this addendum does not
reclassify them as accepted.

### C. Application stability

- The automatic chat dashboard path is a deterministic PyArrow report builder; it
  does not invoke Ollama or another language model. It uses the existing
  verified-source loader and bounded analytics input/decoded-size policies.
- Generation quota admission fails closed when quota state cannot be reserved.
  Quota exhaustion and an already-running generation return explicit blocked chat
  outcomes; quota lookup database failures return HTTP 503. Existing dashboard
  reads are separate from quota reads, so a quota-status error does not hide saved
  dashboards.
- A generation attempt is charged only in the same database transaction that
  persists its new dashboard. Failed and superseded attempts are recorded as
  no quota event and are removed from the ledger. Dashboard deletion leaves the
  successful quota record intact. A reservation expires after one hour to recover
  from a process crash; an abandoned reservation can temporarily block another
  generation until expiry.
- Dashboard editing, renaming, viewing, and reloading do not reserve or consume a
  generated-dashboard slot. There is no continuous quota polling.
- This was not a complete audit of every frontend/API error status or application
  request path. No live browser or dependency-failure exercise was performed.

### D. Five-dashboard capacity and generation quota

- Configurable defaults: five successful generated dashboards per rolling seven
  days. `INSIGHTOS_DASHBOARD_GENERATIONS_PER_WEEK` changes the per-window count
  (1–100); `INSIGHTOS_DASHBOARD_GENERATION_WINDOW_DAYS` changes the rolling window
  (1–365 days).
- Quota is isolated by the existing authenticated `User.id`. A persistent
  `dashboard_generations` ledger survives dashboard deletion and application
  process restarts through the existing database. A test replaced the SQLAlchemy
  session factory against the same fixture database; a real application restart
  was not performed. PostgreSQL user-row locking serializes reservation/finalization;
  at most one dashboard generation can be active per account, so competing
  requests are rejected as busy instead of queued.
- Isolated tests created five separate dashboards, reloaded each through the API,
  edited one, deleted one, and verified the other four remained independently
  accessible. The chat-route fixture verified five successful generations, a
  sixth denial, and that deleting a generated dashboard does not restore quota.
  A failed and a cancelled attempt did not consume quota. The tests also verify
  owner isolation and that editing/manual dashboard CRUD does not consume
  generation quota.
- A two-thread, file-backed SQLite test verified that only one concurrent
  reservation succeeds for an account. The PostgreSQL `FOR UPDATE` behavior and
  migration application were not tested against a live PostgreSQL instance. The
  quota is a rolling generation limit, not a five-dashboard storage cap.

### E. AI model reliability and token budgets

- The checked-in acceptance environment configuration maps orchestrator to
  `qwen3:8b`, analytics to `qwen3:4b-instruct`, and presentation to `qwen3:0.6b`.
  No model assignment or runtime setting was changed. The registry marks the
  orchestrator model validated and both specialist models as candidates; no live
  inference was run, so specialist behavior remains unverified.
- Ollama reports prompt/evaluation token counts when available. Automatic
  dashboard generation itself uses no model and reports zero model tokens.
  Therefore no additional weekly or per-dashboard token budget, character-count
  estimate, or token ceiling was introduced for this deterministic path. If
  dashboard generation later invokes a model, measured input/output usage and
  cancellable output limits must be implemented before choosing those budgets.
- This does not certify general LangGraph/provider reliability or per-account
  serialization of every buffered model request.

### F. Local-first and desktop readiness

- The current application still uses its existing PostgreSQL and MinIO storage
  paths; Redis remains in the development/service health setup. The dashboard
  quota migration is required before the new quota endpoint/generation path can
  run against a deployed database.
- No Tauri configuration, installer, `.exe`, or `.msi` was found in the
  acceptance checkout. Sidecar startup/shutdown, packaged local database/storage,
  port conflicts, native permissions, and restart recovery have not been
  implemented and tested as a desktop install.
- No cloud transmission, live Ollama, service startup/shutdown, or resource
  benchmark was exercised in this task. Desktop installation is not accepted.

### G. Test results

Commands were run from the acceptance checkout; backend commands ran from
`backend\`.

| Command | Result |
|---|---|
| `python -m pytest tests/test_dashboard_quota.py tests/test_dashboard_api.py tests/test_agent_api.py tests/test_automatic_dashboard.py -q` | Exit 0; **70 passed**, 20 subtests passed; 691 warnings. |
| `npm test -- --run` | Exit 0; **18 files, 137 tests passed**. |
| `npm run build` | Exit 0; Vite production build completed, 262 modules transformed. |
| `python -m py_compile app\agent\dashboard_quota.py app\agent\automatic_dashboard.py app\agent\api.py app\main.py app\models\dashboard_generation.py app\models\__init__.py app\migrations\versions\d6f458ac12e1_add_dashboard_generation_quota.py tests\test_dashboard_quota.py tests\test_dashboard_api.py tests\test_agent_api.py` | Exit 0. |
| Parse every non-comment line in `backend/requirements.txt` with `packaging.Requirement`; `python -m pip check` | Exit 0; 18 requirements parsed and no installed dependency conflicts. The concatenated checkpoint/Argon2 requirement was split without changing either version constraint. |
| `python -m alembic heads` | Exit 0; new revision `d6f458ac12e1` is the migration head. |
| `python -m alembic upgrade c21c0f1e2a73:d6f458ac12e1 --sql` | Exit 0; quota revision SQL generated offline. No migration was applied. |
| `python -m pytest tests -q -rs --tb=short` with PostgreSQL/MinIO integration flags set to empty | **1 failed, 1,261 passed, 4 skipped, 752 subtests passed**; 3,163 warnings. The failure is `test_milestone5_baseline.py::Milestone5BaselinePreparationTests::test_pinned_bundle_matches_model_tools_contracts_and_benchmark`, where the modified baseline bundle's tool schemas differ from the current modified tool definitions. Both files were already modified before this task; neither was changed here. |
| `python -m alembic upgrade head --sql` | Failed before reaching the new revision: the pre-existing `b42f20ce18a7` migration calls `sa.inspect()` on Alembic's offline `MockConnection`. The targeted new revision SQL-generation command above passes. |
| Repository-wide `git diff --check` | Reports pre-existing trailing whitespace in modified `backend/app/agent/slim_orchestrator.py`; the task-scoped diff check passed. |

The four full-suite skips are the PostgreSQL/MinIO integration test and three
PostgreSQL LangGraph tests. They were not run because no live-service approval was
given. No live inference, model download, migration, service restart, or browser
acceptance is claimed.

### H. Known limitations

- The full backend suite has one unresolved, pre-existing model-bundle/tool-schema
  mismatch. Baseline comparison was not performed, so no claim is made that this
  is a baseline-only failure beyond the fact that its inputs were already dirty
  before this task.
- PostgreSQL locking, schema migration application, durable quota behavior across
  a real app/database restart, and live multi-user isolation remain pending.
- The one-hour reservation lease is a recovery bound, not a live cancellation
  guarantee. A disconnected client may not stop synchronous server-side table
  processing immediately.
- Model inference uses a process-local one-slot semaphore and request timeouts,
  but there is no explicit cap on the number of waiting requests; the streaming
  waiter polls at 20 ms intervals. Multiple backend processes would not share
  that semaphore. This does not establish a bounded task queue or production-wide
  CPU/RAM admission control.
- Quota ownership is the authenticated application account (`User.id`), not a
  Windows OS identity or machine-wide quota. Separate application accounts have
  separate quota ledgers. The older `APPLICATION_READINESS_REPORT.md` predates
  the current session-auth implementation; route-wide authorization and desktop
  identity acceptance remain unverified.
- There is no weekly/per-dashboard model-token budget for dashboard generation
  because the current generator is deterministic and has no inference usage to
  meter. General model generation, ordinary desktop packaging, and whole-system
  memory/CPU pressure remain outside the tests run here.
- Phase 3 and the full application workflow were not fully accepted by this
  addendum. The earlier noted cleaning gaps and all live acceptance items remain
  open.

### I. Final verdict

**C. NOT ACCEPTED — one or more blocking acceptance checks remain.**

The quota and five-dashboard offline regressions pass, but the complete backend
suite still has one failure, Phase 3 is documented as partial, and live
PostgreSQL/MinIO/Ollama/browser and desktop-install acceptance remain unperformed.
This verdict is not a claim that the quota implementation failed; it reflects the
unresolved overall acceptance scope. The application is not being labelled
production-ready or desktop-ready.
