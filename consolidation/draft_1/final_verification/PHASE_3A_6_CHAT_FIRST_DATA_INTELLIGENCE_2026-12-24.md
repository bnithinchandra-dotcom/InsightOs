# Phase 3A.6 chat-first data intelligence

December 24, 2026

## Outcome

- **PASS** — The existing application has a chat-first My Data workspace with scoped conversations, dataset context, data preview, advanced manual options, persisted analysis history, and derived artifact versions.
- **PASS** — Focused backend coverage for preprocessing, data cleaning, EDA routing, and durable requests passed.
- **PASS** — The complete frontend suite passed.
- **PASS** — Disposable PostgreSQL tests passed.
- **PASS** — The frontend production build passed.
- **PASS** — Frontend lint completed with existing warnings only.
- **BLOCKED** — This session did not rerun the live authenticated Chrome acceptance. The prior dedicated-InsightOS-Testing-profile evidence remains recorded below and is not represented as a new browser run.

## Existing architecture

FastAPI remains the owner and authorization boundary. Dataset and file APIs, normalization, profile, EDA, dashboards, durable LangGraph workflows, conversation persistence, preprocessing orchestration, and artifact storage are reused. The model prepares and routes requests; verified backend tools execute measurements and transformations. The frontend does not directly mutate uploaded data.

The request path is:

1. `ConversationComposer` submits a scoped message.
2. `ConversationWorkspace` carries project, dataset, file, and conversation context.
3. FastAPI validates ownership and artifact identity.
4. Request admission and the durable workflow select deterministic measurements, EDA, cleaning, or specialist tools.
5. The backend persists evidence and workflow state.
6. `ConversationWorkspace` renders verified results and action outcomes.

No new database schema or storage policy was introduced for the Phase 3A.6 interface. The existing preprocessing execution and artifact records provide lineage.

## Product redesign

My Data presents the selected dataset name and file, row and column counts, normalization status, readiness, and a row preview. `ConversationWorkspace` is embedded and prominent, and dataset switching creates or restores the appropriate scoped conversation.

Saved URLs carry project, dataset, and conversation IDs. An embedded conversation from another project or dataset is rejected rather than rendered in the wrong context. The existing source picker changes the active dataset and keeps the chat context synchronized.

Advanced Dataset Options remains available without competing with chat. It contains upload, normalization, supervised tools, forecasting, EDA history, and the manual transformation editor.

## Shared operation contracts

Chat cleaning and manual editing call the same cleaning-plan and confirmation contracts:

- Create a plan for a dataset file and normalized table.
- Bind the plan to an authorized conversation.
- Validate the operation against the registered preprocessing schema.
- Preview row and column impact and validation results.
- Require a separate confirmation.
- Recheck ownership, expiry, plan fingerprint, and source checksum.
- Execute the existing preprocessing engine.
- Register a derived immutable artifact.
- Preserve the original source artifact.

The manual editor currently exposes operations implemented by the existing engine:

- Remove exact duplicate rows.
- Drop a column.
- Convert a column type.
- Drop rows with missing values.

The editor rejects or requires explicit input before preview where appropriate and clears stale previews when configuration changes. Arbitrary formulas, free-form filters, arbitrary renaming, reordering, and cell edits are not exposed.

## Frontend implementation

Changed frontend surfaces include:

- `frontend/src/App.jsx`
- `frontend/src/DataWorkspace.jsx`
- `frontend/src/ConversationWorkspace.jsx`
- `frontend/src/ConversationComposer.jsx`
- `frontend/src/DatasetManualOptions.jsx`
- `frontend/src/DatasetWorkspace.css`
- `frontend/src/api.js`

The dataset workspace and manual editor have focused unit coverage in:

- `frontend/src/DataWorkspace.test.jsx`
- `frontend/src/ConversationWorkspace.test.jsx`
- `frontend/src/ConversationComposer.test.jsx`
- `frontend/src/DatasetManualOptions.test.jsx`

Frontend coverage includes context validation, immediate first-response rendering, stale-preview invalidation, approval gating, preview rejection, advanced expansion, and error handling.

## Backend implementation

The existing `cleaning_plan` and `cleaning_confirm` routes use the preprocessing engine and execution registry. Chat plans and manual plans share the same operation allowlist and execution path.

Routing changes also direct scoped EDA and column-analysis prompts through the data-intelligence path instead of everyday chat. Measurements and EDA results retain dataset, file, table, and artifact evidence.

## Artifact versioning and lineage

A derived artifact has a parent file identity and preprocessing execution metadata. The original remains separate and immutable. Completed derived versions can be listed and downloaded from the source file. The UI can inspect the derived preview and the original preview.

A mutable dataset-wide rollback pointer is not implemented. Rollback is represented by retaining and selecting the original or another derived source artifact.

Idempotency is enforced through the preprocessing execution key and plan fingerprint. Expired or altered plans are rejected before execution.

## Verification

### Deterministic backend

| Check | Result |
|---|---|
| Preprocessing, orchestrator, API, data-cleaning, everyday-chat, and request-workflow suites | **PASS** — 219 tests passed; 50 subtests passed |
| Disposable PostgreSQL suite | **PASS** — 27 tests passed |

The focused rerun covers operation validation, preview and confirmation contracts, cleaning, routing, and durable workflow behavior.

### Frontend

| Check | Result |
|---|---|
| Frontend test suite | **PASS** — 20 files, 149 tests |
| Production build | **PASS** — 264 modules transformed to a fresh temporary output directory |
| Frontend lint | **PASS** — completed with existing warnings only |

### Authenticated browser evidence

Browser evidence was previously recorded in `PHASE_3A_6_CHAT_FIRST_DATA_EXPERIENCE_2026-12-24.md` using the dedicated InsightOS Testing profile:

- Dataset 13 and dataset 27 switching; **PASS**
- Saved dataset 27 conversation and reload; **PASS**
- Synthetic JSON upload and normalization; **PASS**
- Immediate and delayed chat cleaning behavior; **PASS / BLOCKED** respectively
- Manual preview, validation, confirmation, derived preview, reload, and original checksum; **PASS**
- Dashboard submission and persistence; **PASS**
- EDA routing fix and persisted EDA result; **PASS**
- EDA chat presentation; **BLOCKED** by browser disconnect before response completion
- Advanced forecasting; **PASS**
- Chat forecasting; **BLOCKED** by model-account quota
- Unauthorized dataset/file/conversation requests; **PASS** for HTTP 401

The live browser evidence should not be repeated here as a result from this session.

## Remaining limitations

- Manual editing is intentionally limited to implemented exact-duplicate, column-drop, type-conversion, and missing-row operations.
- Mean, median, mode fill, value replacement, categorical standardization, sorting, filtering expressions, calculated columns, renaming, row removal, and merge operations are not implemented as a complete manual editor.
- Chat can honestly route only to supported registered operations.
- Dataset 13 remains string-typed where numeric correlation and anomaly operations require typed numeric schema.
- Live model execution and broad prompt coverage remain quota and runtime dependent.
- A dataset-wide rollback pointer is not implemented.
- The full live browser acceptance was not rerun in this session.

## Recommended next phase

1. Expand the shared preprocessing registry and operation UI together.
2. Add type-safe manual implementations for fill strategies, value replacement, trimming, filtering, sorting, renaming, and calculated columns.
3. Add explicit optional typed-source schema support for string-backed numeric datasets.
4. Re-run live authenticated browser acceptance after model quota recovery.
5. Add an in-workspace artifact comparison and reversible version selector.
