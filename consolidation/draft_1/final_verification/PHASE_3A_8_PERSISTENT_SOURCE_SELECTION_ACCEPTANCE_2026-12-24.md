# Phase 3A.8 persistent source selection acceptance

December 24, 2026

**Acceptance status: FAIL.** The source-selection requirements passed in the authenticated application and in the disposable PostgreSQL suite. Full backend regression has one open Milestone 4 failure, so Phase 3A.8 remains open.

## Repository and baseline

The initial worktree was on `insightos-2` at `b63b128c49f3`. Git reported 49 modified tracked files and 32,985 visible untracked paths with full untracked enumeration. Some existing temporary directories denied traversal. The partial Phase 3A.8 work already included the conversation source columns, migration, API routes, and selector. Repository history and existing work were preserved. No commit or push was created.

Phase 3A.7.2 reported original file 42, derived file 43, dataset 39, conversation 87, and preprocessing execution 12. It recorded 27,901 rows, 18 columns, three missing cells, zero exact duplicates, and an unchanged original checksum. The historical suite counts were 151 frontend tests, 192 backend tests with 54 subtests, and 27 PostgreSQL tests. These were used for comparison. [Phase 3A.7.2 acceptance](PHASE_3A_7_2_CLEANING_WORKFLOW_RELIABILITY_ACCEPTANCE_2026-12-24.md)

Read-only inspection identified both files in the current Docker database and verified that migration `a8b3c2d1e4f5` was already applied there. The updated local backend used that dataset's existing disposable account. Migration upgrade and downgrade tests ran in disposable PostgreSQL. The original CSV and its earlier derived artifact were reused.

## Architecture and implementation

- `Conversation.selected_file_id` points to the selected dataset file and `selected_file_version` advances on a change. The conversation owner, project, and dataset provide the authorization scope. The migration adds a nullable foreign key with `ON DELETE SET NULL`, an index supporting that relationship, and a version default. It preserves existing rows and leaves unbound conversations available for explicit selection.
- `GET /api/v1/chat/conversations/{id}/source` returns the selected file, version, and availability status. Detail restoration returns the validated selection. `PUT` locks the conversation row and checks the expected version supplied by the UI. The server verifies conversation ownership, project and dataset membership, file membership, readiness, normalization, and known derived lineage. Missing or out-of-scope target IDs receive a generic not-found response.
- The dataset workspace displays original, derived, and unavailable options, and includes the parent file ID on verified derived entries. The selector reconciles on restoration, focus, reconnect, and at ten-second intervals. Older responses cannot replace a confirmed write. Opening a dataset conversation from History routes to the dataset workspace. An unresolved source blocks new dataset analysis until the user chooses an eligible file.
- Chat sends the selected file and version. Durable admission checks for an existing request identity before resolving a new source. For a new request, the saved selection is validated and recorded in both workflow scope and the LangGraph checkpoint. Changing the active selection leaves those records bound to the admitted file. A retry can resend its original request ID and source payload from browser session storage.
- Before the fix, the composer could substitute the preview file, and replay could persist an old source before checking idempotency. The cleaning engine also deduplicated identical plans across workflows by source and transformation fingerprint. The real original preview hit an earlier conversation's plan, while consecutive derived previews received the same plan ID. The revised cleaning fingerprint includes the owning workflow ID for durable chat. Exact retries retain their plan and confirmation identity. New workflow operations receive separate preview IDs. Legacy preprocessing fingerprints remain readable.
- File lineage uses the completed preprocessing record, registered derived file, parent and dataset IDs, and available checksums. When a known cleaning artifact has inconsistent lineage, the selector marks it unavailable. The legacy API can still resolve a sole eligible file for an unbound conversation.

Implementation touches the chat API, request admission and graph, cleaning and preprocessing handlers, existing conversation model and migration, frontend conversation and dataset workspaces, API client, and focused tests. [Persistent source API and lifecycle](../../../backend/CHAT_ENGINE_INTEGRATION.md)

## Authenticated browser and data evidence

The built frontend was opened in an isolated local Chrome profile against the updated application and the existing disposable dataset workspace. Authentication used an application-issued session for that test owner. The browser exercised the selector, chat submission, reload, and conversation switching. Only safe source IDs, plan IDs, workflow IDs, aggregate dimensions, and selector crops were retained.

| Operation | Browser and database evidence |
| --- | --- |
| Dataset and original source | Dataset 39 showed original file 42 and derived file 43. The original measurement returned 27,901 rows and 18 columns. |
| Original cleaning preview | Conversation 92 submitted file 42. Workflow `2fc79d4032800a7a179e09e3ef663af0` persisted file 42 and produced preview 17. |
| Switch to derived | The same prompt submitted after selecting file 43 produced workflow `9d6d9e7e1099c1c736bd6d7bbbd0938c` and preview 18. The first workflow remained bound to file 42. |
| Reload and repeat | Reload restored file 43 in conversation 92. A fresh identical preview used file 43, workflow `838d0779e2f893b7a8af15a71decdc14`, and preview 19. |
| Conversation isolation | Switching between conversations 92 and 93 restored files 43 and 42 respectively. |
| Two tabs | Both tabs opened conversation 92. Switching to file 42 and back to file 43 in one tab reconciled in the other. Database reads confirmed that all earlier execution source IDs remained intact. |
| Existing artifact lineage | Completed preprocessing execution 12 links original file 42 to derived file 43 within dataset 39. The 27,901 × 18 output and original local SHA-256 matched the stored provenance. |

The preview operations correctly waited for approval. The earlier real cleaned artifact was preserved. Selector screenshots are retained with the local acceptance evidence.

The separate browser fixture used dataset 41 and source file 44. Preview 20 showed four rows before and three after. Browser confirmation created derived file 45 with three rows and three columns. The source checksum remained equal to the synthetic CSV. The application deleted the temporary dataset and its file artifacts after verification with HTTP 200.

## Automated verification

| Check | Result |
| --- | --- |
| Full frontend suite | PASS · 152 passed, 0 failed, 0 skipped across 20 files |
| Production build | PASS · 264 modules transformed |
| Frontend lint | PASS · 8 warnings, 0 errors |
| Full backend suite | FAIL · 1,506 passed, 1 failed, 28 skipped, 772 subtests passed |
| Disposable PostgreSQL suite | PASS · 29 passed, 0 failed, 0 skipped |
| Migration and rollback | PASS · Upgrade preserved conversation rows, invalid foreign keys failed, a rolled-back selection left the row unmodified, deletion cleared the link, and downgrade preserved pre-existing fields |
| Source immutability and retry | PASS · PostgreSQL switched the source after admission, checked the original and new checkpoint file IDs, replayed the same assistant response, rejected stale writes and stale new requests, and enforced account and conversation isolation |
| Safe duplicate removal | PASS · An in-memory CSV fixture with four rows previewed and confirmed a reduction to three. A repeat confirmation returned the same artifact. The original bytes and checksum were preserved. |

The full backend failure was `Milestone4FinalizationTests.test_generated_releases_reports_attestations_and_bundle_hashes_match`. The existing SFT release JSONL declares a `get_eda_result` schema that differs from the current registry. The failure occurred in both full runs. The failing release, validator, and registry were outside the Phase 3A.8 implementation. Model training was outside the verification scope.

## Acceptance matrix

| Requirement | Status |
| --- | --- |
| Visible file selector and original/derived distinction | PASS |
| Explicit selection and durable persistence | PASS |
| Ownership, project, dataset, file scope, and readiness | PASS |
| Browser reload, conversation switching, and two-tab reconciliation | PASS |
| Immutable admitted workflow source and checkpoint binding | PASS |
| Fresh operation identity and exact retry idempotency | PASS |
| Derived artifact and execution lineage | PASS |
| Real original measurement and cleaning preview | PASS |
| Real derived cleaning preview and reload | PASS |
| Frontend tests, build, and lint | PASS |
| Full backend regression | FAIL |
| Database regression | PASS |
| Authenticated browser testing of the real dataset | PASS |
| Browser synthetic duplicate removal and cleanup | PASS |
| Privacy and repository safety | PASS |
| Live external inference | NOT TESTED |

The real CSV stayed local. External inference was disabled during the browser run. Screenshot crops contain source metadata and no student records. The original CSV was neither overwritten nor uploaded again. The initial Docker availability and Windows Vite subprocess issues were resolved through local services and the production build.

## Next milestone

Reconcile the Milestone 4 `get_eda_result` schema fixture with the runtime contract, rerun full backend regression, and close the remaining Phase 3A.8 acceptance gate. Continue to the next source-dependent workflow only after the complete acceptance matrix passes.
