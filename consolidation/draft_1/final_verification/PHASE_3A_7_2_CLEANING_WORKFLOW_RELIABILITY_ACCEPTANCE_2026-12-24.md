# Phase 3A.7.2 cleaning workflow reliability acceptance

December 24, 2026

## 1. Initial repository state

- Branch: `insightos-2`
- HEAD: `b63b128c49f3`
- The live worktree already contained extensive Phase 3A.7 changes and acceptance work.
- No destructive Git operation was performed.
- No commit or push was created.
- Existing project, dataset, conversation, model, and report work was preserved.

## 2. Privacy-safe dataset inspection

The exact local file was verified and read:

- Original CSV stored locally
- Size: 2,807,716 bytes
- Rows: 27,901
- Columns: 18
- Missing cells: 3
- Exact duplicate rows: 0
- Source SHA-256: `a3e159e246789be5a61dcc7b4290fbc238f0140f3d95727585af50a61fd35404`

The original CSV was not modified. Sensitive rows and values were not printed or stored in the report. The browser preview was used only to verify aggregate and file behavior.

## 3. Root causes

### A. Duplicate confirmation presentation

The frontend confirmation card had no local submitted state, and confirmation submission was coupled to the general conversation composer. The first confirmation could remain actionable during the pending workflow and a stale or replayed render could submit the confirmation again. This could create duplicate user/assistant turns even though backend idempotency prevented duplicate preprocessing execution.

Fix:

- Added a per-plan submitted state to the cleaning card.
- The confirmation button changes to `Confirmation submitted` and becomes disabled after the first click.
- The parent keeps a submitted-plan set so the plan cannot be submitted twice during that render lifecycle.
- Backend idempotency and request-ID replay remain authoritative.

### B. Cleaning source-file binding

The backend chat request schema and deployed FastAPI route had become inconsistent. `file_id` was sent by the intended frontend source, but the live deployed OpenAPI/request model rejected it as `extra_forbidden`. In addition, reconstructed workflows and stale checkpoints could contain no file ID, and fallback logic could become ambiguous after an original and derived file were both Ready.

Fix:

- Restored and verified `file_id` in `UserMessageRequest`.
- Added explicit file ID to chat message requests from the dataset workspace.
- Preserved the selected preview file identity in `datasetContext`.
- Backend admission validates an explicit file against the conversation dataset and owner.
- Ambiguous datasets with multiple ready files no longer silently choose a derived file.
- Reconstructed checkpoints and cleaning nodes require a valid explicit source or a single uniquely available ready source.
- No silent `latest ready file` fallback remains in cleaning execution.

## 4. Implementation changes

### Frontend

- `frontend/src/api.js`
  - Sends optional `file_id` with conversation messages.
- `frontend/src/DataWorkspace.jsx`
  - Provides the selected preview file ID through `datasetContext`.
  - Uses the selected preview file instead of a derived-file fallback.
- `frontend/src/ConversationWorkspace.jsx`
  - Disables cleaning confirmation after the first click.
  - Tracks submitted plan IDs.
  - Keeps the submitted confirmation state across card renders.
- `frontend/src/ConversationWorkspace.test.jsx`
  - Covers one-click confirmation.
  - Covers explicit file-ID chat payload propagation.

### Backend

- `backend/app/agent/api.py`
  - Exposes `file_id` on `UserMessageRequest`.
- `backend/app/agent/request_admission.py`
  - Validates and binds explicit file ID to owner, project, dataset, conversation, workflow scope, and checkpoint.
  - Resolves no unrelated file when multiple ready files exist.
- `backend/app/agent/request_workflow.py`
  - Cleaning plan and confirmation nodes require the admitted file ID.

No database migration or schema change was required.

## 5. Test results

### Focused frontend

- `ConversationWorkspace.test.jsx` and `DataWorkspace.test.jsx`
- **PASS:** 40 tests passed.

### Full frontend

- **PASS:** 20 test files, 151 tests passed.

### Cleaning and workflow backend

- Cleaning, preprocessing, request-admission, request-workflow, and agent API suites.
- **PASS:** 192 tests passed, 21 skipped, 54 subtests passed.

### Disposable PostgreSQL

- **PASS:** 27 tests passed.

### Frontend build

- **PASS:** 264 modules transformed.

### Frontend lint

- **PASS:** completed with existing warnings only.

## 6. Authenticated browser evidence

The disposable account, project, dataset, upload, and chat flow were executed through the live UI.

Authenticated dataset setup:

- Project: `Phase 3A7.2 Student Dataset`
- Dataset: `Student Depression Real CSV`
- Original file ID: `42`
- Derived file ID: `43`
- Conversation: `87`

Browser checks:

- Login: **PASS**
- Project creation: **PASS**
- Dataset creation: **PASS**
- CSV upload: **PASS**
- Parsing reported 27,901 rows: **PASS**
- Normalization: **PASS**
- Ready and normalized status: **PASS**
- Chat row/column measurement: **PASS**, verified 27,901 rows and 18 columns
- Cleaning preview: **PASS**, 27,901 → 27,901 rows and 18 → 18 columns
- Single confirmation: **PASS**
- Exactly one successful confirmation response: **PASS**
- Exactly one derived artifact: **PASS**, file 43
- Reload restoration: **PASS**
- Subsequent cleaning preview after reload: **PASS**, HTTP 200 and no missing-source error
- Account isolation: **PASS**

The dataset contains zero exact duplicate rows, so the preview correctly reported zero rows removed and zero values changed. No duplicate fixture was manufactured into the original CSV.

## 7. Artifact and lineage evidence

Original file:

- File ID: `42`
- Status: Ready
- Normalization: Ready
- SHA-256: `a3e159e246789be5a61dcc7b4290fbc238f0140f3d95727585af50a61fd35404`

Derived file:

- File ID: `43`
- Status: Ready
- Normalization: Ready
- SHA-256: `556fd50453f9f980afc5d9f62b97249b667922f84897d9af5d316ec3c0499b8d`

Preprocessing execution `12` binds:

- Source file: `42`
- Derived file: `43`
- Source dataset: `39`
- Rows before/after: 27,901 / 27,901
- Columns before/after: 18 / 18
- Rows removed: 0
- Values changed: 0

## 8. Privacy and cleanup

- The original local CSV was not modified.
- No sensitive records or personal values were printed into logs or reports.
- Browser validation used the authenticated local application only.
- No external model or cloud service received the dataset.
- Temporary browser helper CSV artifacts from earlier testing were removed.
- The real dataset upload and derived test artifact remain in the disposable testing account workspace for inspection.

## 9. Remaining limitations

- Live model-led EDA and forecasting were not executed in this phase.
- A live duplicate-row fixture was not used because the real dataset has zero exact duplicates.
- The browser test does not change or delete the original CSV.
- Stale browser request replay behavior should continue to be covered as idempotency evidence rather than as a new preview request.

## 10. Final matrix

| Item | Result |
|---|---|
| Repository safety | PASS |
| Privacy-safe dataset inspection | PASS |
| Confirmation duplicate root cause | PASS |
| Confirmation UI fix | PASS |
| Source binding root cause | PASS |
| Explicit file binding fix | PASS |
| Backend regression suites | PASS |
| Frontend regression suites | PASS |
| Disposable PostgreSQL | PASS |
| Real CSV upload and normalization | PASS |
| Real CSV chat measurement | PASS |
| Real CSV cleaning preview | PASS |
| One confirmation / one artifact | PASS |
| Reload and subsequent preview | PASS |
| Original checksum unchanged | PASS |
| Derived lineage | PASS |
| Account isolation | PASS |
| Live model execution | NOT TESTED |
| Duplicate-row fixture | NOT TESTED — dataset has zero exact duplicates |

## 11. Recommended next phase

1. Add a dedicated source-file selector to My Data chat when multiple ready files exist.
2. Persist the selected file ID in conversation metadata or URL state, rather than relying only on request context.
3. Add a fresh-preview request identity distinction for repeated identical chat prompts after reload.
4. Expand browser coverage to explicit derived-file selection and stale workflow reconnect cases.
5. Add privacy-safe browser screenshots that exclude table record values.

## Concise execution summary

- **What was broken?** Cleaning confirmation could remain duplicate-actionable and chat workflows could lose the explicit source file.
- **What caused it?** The confirmation card lacked a settled submitted state, and the live FastAPI route rejected `file_id` while stale workflow source state could not bind the intended file.
- **What was changed?** Added explicit file-ID chat payloads and live request-schema support, constrained ambiguous file selection, disabled confirmation after first click, and added plan/client guards.
- **Which tests passed?** 151 frontend tests, 192 backend tests with 54 subtests, 27 disposable PostgreSQL tests, production build, lint, and focused browser checks.
- **Did the actual dataset workflow pass?** Yes. Upload, normalization, measurement, preview, confirmation, derived artifact, reload, and subsequent preview passed.
- **Are both issues fully resolved?** Browser confirmation and source binding are passing for the real dataset. Live model-led execution remains outside scope.
- **What should we do next?** Add persistent selected-file conversation metadata and a user-visible source selector for datasets with multiple ready artifacts.
