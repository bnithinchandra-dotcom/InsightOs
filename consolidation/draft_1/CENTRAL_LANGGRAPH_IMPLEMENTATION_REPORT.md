# Central LangGraph implementation — 2026-12-17

Historical dispatcher milestone report. The completed central controller and
durable recovery implementation are described in
`CENTRAL_LANGGRAPH_ORCHESTRATION_REPORT.md`; real evidence is separated in
`END_TO_END_RECOVERY_EVIDENCE.md`. The partial status below is retained as history.

Status: **partial implementation; milestone acceptance not complete**. See
[baseline](CENTRAL_LANGGRAPH_BASELINE.md), [verification](END_TO_END_VERIFICATION_REPORT.md),
[architecture](CENTRAL_LANGGRAPH_ARCHITECTURE.md), and
[database configuration](DRAFT_1_DATABASE_CONFIGURATION.md).

## Changes made in this work

Existing working-tree modifications were retained. These are incremental edits
on top of the supplied dirty tree, not a claim of authorship of the full Git diff.

| File | Incremental change |
|---|---|
| `backend/app/agent/langgraph_orchestrator.py` | Request identity fields; final callback outcome validation; explicit completion/failure/clarification/cleaning-approval terminal nodes; missing status no longer means success |
| `backend/app/agent/api.py` | Pass admitted identifiers to graph; validate real `AgentOutcome`, nonblank text and no everyday tools/results; persist route/stage metadata; optional client submission identity and ownership-checked persisted response replay; preserve deterministic greeting replay; reconcile final task/approval status |
| `backend/app/agent/everyday_chat.py` | Route scoped dataset questions, ambiguous cleaning/normalization operations and exact cleaning confirmations to data path; retain programming/general questions on Everyday Chat |
| `backend/app/main.py` | Use existing shared object-storage selector for HTTP operations, matching desktop initialization |
| `frontend/src/api.js` | Send optional request ID on ordinary chat |
| `frontend/src/ConversationWorkspace.jsx` | Immediate ref-based submission guard; retain request ID across transport retries; clear identity after acknowledged response |
| `backend/tests/test_agent_api.py` | Replay/mismatch/ownership tests |
| `backend/tests/test_everyday_chat.py` | Scoped data and cleaning-confirmation routing regressions |
| `backend/tests/test_request_terminal_validation.py` | New terminal validation, failed/cancelled result and approval/clarification tests |
| `frontend/src/ConversationWorkspace.test.jsx` | Preserve exact payload assertion, adding required UUID assertion |
| `docker-compose.yml` | Migration init dependency; required PostgreSQL checkpointing; backend HTTP healthcheck |

New documentation and probes reside in this directory: `probe_runtime.py`,
`verify_authenticated_runtime.py`, `verify_http_approval.py`, this report,
verification report, database decision, architecture, defect register, roadmap,
and command reference. Runtime evidence is in `runtime_verification/`.

## Request graph behavior

`validate_request → select_request_route → everyday_chat | specialist_graph →
validate_final_response → complete_request | fail_request | await_clarification |
await_approval → END`. Invalid admission goes directly to failure. The data node
delegates to the existing runtime and specialist graph. The final gate does not
replace provenance, engine-result or visualization validation.

State now carries admitted workflow/conversation/owner/message/dataset/file
identifiers and stage/clarification/approval markers. The request graph remains
ephemeral and still carries the existing in-process outcome object. It is **not**
a serializable durable request graph. The wait nodes are terminal states, not
new interrupt/resume implementations. Planning, tool selection and safe scheduler
retries remain in existing runtime/specialist infrastructure. No retry loop was
added around potentially non-idempotent engines.

The API's final metadata reflects persisted task failures and cleaning approval
waits rather than reporting the graph's earlier success as final completion.
Cleaning approval itself remains the existing backend plan fingerprint,
conversation/source ownership, expiry and confirmation mechanism.

## Submission safety

An optional `request_id` derives a stable workflow primary key from owner,
conversation and submission ID. Admission happens under the existing conversation
row lock. A fingerprint binds the ID to message and dashboard context. Reusing
the ID with different content returns 409; an unfinished admission returns 409;
a persisted response replays its original message IDs without invoking models or
tools. Database primary-key uniqueness also prevents a second admitted execution.
Clients that omit the field retain legacy behavior. Existing authorization runs
before replay. No migration or new authoritative result store was introduced.

Frontend retry identity lives in a ref; it does not survive page refresh. Crash
recovery of an admitted request with no assistant response still requires the
existing workflow recovery path. This is not a claim of global exactly-once
semantics for all application operations.

## Database/deployment decision

Durable acceptance requires PostgreSQL for workflow records and checkpoints.
SQLite is not silently substituted. A fresh disposable PostgreSQL database was
migrated successfully, and three real-saver subprocess tests passed. The engine
and specialist callbacks in those tests are fixtures; real dataset application
restart recovery is still unverified. The current configured database was not
reachable/authenticated; the disposable fixture did not alter it.

Compose configuration and the image's migration command validate, but the full
Compose stack was not started. An isolated cached backend container and a native
frontend were started. There is still no frontend Compose service.

## Streaming and remaining implementation

Normal chat remains buffered. The diagnostic stream event contract rejects text
content. Safe user-visible streaming needs a separately constrained content event,
normal-conversation admission/settlement/finalization, provider cancellation and
frontend disconnect handling. No text allowlist or reasoning exposure was added.

Central planning/tool loop extraction, durable request checkpoints, same-workflow
clarification/approval resume, rejection handling, refresh recovery and normal-chat
cancellation remain unfinished. Model assignments, training data and acceptance
registers were not changed. Passing this bounded implementation does not complete
Draft 1 or packaging/clean-machine/backup acceptance.
