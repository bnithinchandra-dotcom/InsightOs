# Central request orchestration — implementation report

This report supersedes the dispatcher limitations documented in
`CENTRAL_LANGGRAPH_IMPLEMENTATION_REPORT.md`; that report is retained as history.
Runtime acceptance is recorded separately in `DURABLE_WORKFLOW_RECOVERY_REPORT.md`
and `END_TO_END_RECOVERY_EVIDENCE.md`.

Status: **implemented; real controlled-boundary recovery scenarios passed**.
Broader matrix: 407 passed, 1 skipped, 90 subtests. Last controller/compatibility
checks: 39 passed. Frontend: 22 passed. These are separate runs, not additive totals.

## Implementation

The supported PostgreSQL normal-conversation endpoint now supplies durable
services to the existing `build_request_orchestration_graph` entry point. It no
longer invokes `execute_agent_request` as a monolithic data callback. Direct
legacy callback callers and the unsupported-for-durability SQLite development
adapter remain compatible; they are not evidence of request durability.
The legacy callback adapter explicitly refuses a checkpointer; Python outcomes
cannot accidentally become durable request channels through that entry point.

Files added:

- `backend/app/agent/request_workflow.py`: strict serializable request schema,
  resources rebuilt from database records, central planning/action/evidence/
  specialist nodes, true interrupts, bounded planning repair, result rendering.
- `backend/app/agent/request_admission.py`: owned admission, persistent submission
  ledger, dedicated PostgreSQL advisory lock, continuation admission, restore,
  recovery and idempotent assistant finalization.
- `backend/tests/test_request_workflow.py`: serialization, invalid restore,
  clarification/approval interrupts, rejection/fingerprint/expiry, specialist
  stage progression and completed engine non-reexecution fixtures.
- `backend/tests/test_request_admission_postgres.py`: actual PostgreSQL/saver with
  fixture model responses; admission/replay/fingerprint/ownership/concurrency,
  stale workflow flags and uncertain engine reservations.
- `consolidation/draft_1/verify_durable_recovery.py`: timestamped real HTTP/model/
  engine restart scenarios in the disposable verification deployment.
- `consolidation/draft_1/summarize_durable_evidence.py`: read-only authoritative
  execution/checkpoint summary. Reports, architecture, defect register, roadmap
  and command reference are updated alongside these probes.

Files incrementally changed:

- `backend/app/agent/langgraph_orchestrator.py`: existing factory accepts durable
  services; specialist graph supports static execution/evidence/interpretation/
  presentation boundaries. Existing specialist logic and validations are reused.
- `backend/app/agent/api.py`: supported PostgreSQL chat uses durable admission;
  recovery recognizes request-graph workflows; optional workflow/approval resume
  fields use strict Pydantic validation.
- `frontend/src/ConversationWorkspace.jsx`: persist the pending submission ID in
  session storage so refreshing and resending the same content reuses admission.
  No streaming or new cancellation interface was introduced.
- `backend/app/workflow_execution.py` and its tests: completed scheduler batches
  remain running for central requests until graph finalization. Legacy workflow
  completion semantics are retained.
- `backend/app/agent/everyday_chat.py` and its tests: distinguish duplicate-removal
  dataset operations from programming explanations about duplicate removal.
- `backend/app/agent/automatic_dashboard.py`: small extraction of the existing
  presentation adapter and an internal deferred-presentation seam, so the graph
  can separate deterministic computation, presentation and save.
- `frontend/src/ConversationWorkspace.test.jsx`: transport failure/remount retry
  identity test; existing assertions retained.

All other pre-existing code/training/model changes in the dirty working tree were
left in place. No model, training dataset, engine or tool registry was replaced.
One historical raw probe receipt was overwritten by an early rerun; the evidence
report documents that loss and the separate timestamped acceptance receipts.

## Nodes and control

`validate_request → classify_request` selects isolated `everyday_chat`, existing
deterministic cleaning preview, or `orchestrator_plan`.

The data route uses `orchestrator_plan → validate_plan → prepare_specialist →
dispatch_tool → validate_evidence → analytics_handoff → presentation_handoff →
validate_final_response`. Public read-tool results can return to planning using
persisted evidence references. Planning has at most six rounds, one registered
action per round, and one contract-only repair per planning decision. An invalid
or unregistered proposal cannot reach execution.

The existing specialist graph is paused before deterministic execution, claim
validation, interpretation and presentation. Central nodes deliberately advance
those boundaries and inspect the resulting persisted state. They do not wrap an
entire runtime call or implement a second scheduler/analytics engine. The existing
source fingerprint, exact analytics decision, claim, provenance and visualization
checks remain in force.

Automatic dashboards retain explicit `reserve_dashboard → generate_dashboard →
present_dashboard → save_dashboard` stages. Deterministic report construction is
separated from the existing 0.6B adapter, with source revalidation. Quota settlement
and dashboard persistence commit before success prose is exposed. Replay reuses
the saved dashboard and quota slot. This preservation path passed real HTTP checks.

`await_clarification` and `await_approval` now call LangGraph `interrupt`. Their
checkpointed thread resumes with `Command(resume=...)` under the original workflow
ID. Approval still uses the existing cleaning plan ID/fingerprint, ownership,
expiry, normalized source and confirmation APIs. Rejection marks the owned waiting
plan Failed with `approval_rejected` and ends without executing it. Confirmation
reentry reconciles an already Completed plan to the same cleaned file.

## State and persistence

`RequestWorkflowState` is a strict Pydantic contract materialized as JSON-valued
graph channels. It includes version, workflow/conversation/owner/admitted message
IDs, dataset/file IDs, route, stage, plan/error/approval/final-response references,
tool result references, specialist thread reference, clarification message IDs,
planning round/repair count, resume count, execution status and error code.

The roundtrip validator rejects unknown fields, Python objects, non-finite JSON,
invalid IDs/counters and encoded state larger than 16 KiB. Restore validates again
and rechecks workflow, original user message, owner, conversation, dataset, file,
project and dataset access. Resources, providers, clients, sessions, model secrets
and `AgentOutcome` objects are never request checkpoint channels.

Plans and bounded final response artifacts use the existing `WorkflowTask` identity
helper and JSON result column, committed atomically. Artifacts are records, not
fabricated executable tools. Existing engine and specialist executions continue
using the registered scheduler. The central state stores their stable keys,
not their complete authoritative records or dataset rows.

Request thread ID is the workflow ID. Existing specialist state uses a stable
`<workflow>:specialist:<planning-round>` thread in the same PostgreSQL saver.
Central state references that thread; there is no second checkpoint store.

## Planning and model isolation

8B planning returns the existing structured contracts; the public registry and
runtime turn policy validate proposals before execution. The previous 361.811 s
ambiguity failure was investigated: full tool/prompt/schema context and analytical
budgets were inappropriate for a missing-scope question. The new path bounds
planning provider attempts, caps its timeout at 90 seconds, narrows offered tools
for explicit engine requests, uses a compact typed engine decision envelope that
is expanded into the existing Slim contract, and uses the
existing compact clarification contract (128 output tokens/4096 context tokens)
for the established ambiguous-driver policy. This does not raise timeouts or
accept contradictory decisions. One bounded repair is graph-controlled.

1.7B still executes ordinary chat with bounded history and no tools; provider
failures do not fall back to another model. 4B and 0.6B are called through the
existing evidence-checked specialist stages. Candidate validation labels in the
registry were not promoted based on fixture tests.
