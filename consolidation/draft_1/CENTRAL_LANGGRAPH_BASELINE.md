# Central workflow baseline — 2026-12-17

Inspected current working tree before implementation; existing modified and untracked
files are retained. No training artifacts are in this change's scope.

Fresh command: `.\.venv\Scripts\python.exe -m pytest backend/tests/test_langgraph_milestone1.py backend/tests/test_everyday_chat.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_langgraph_postgres_integration.py -q --tb=short`

Result: **69 passed, 4 skipped**, 26.61 seconds. This independently verifies only
that focused baseline, not the previous report's complete 232-test claim.

HTTP admission in `agent/api.py:send_conversation_message` authenticates, checks
conversation/project/dataset ownership, locks the conversation, resolves ready
files and pending clarifications, persists a user message and new workflow, and
claims a processing lease. The request graph validates and classifies before
calling one of two callbacks. Everyday Chat uses the 1.7B role, bounded history,
no tools, account budget and model lifecycle services. The data callback runs
cleaning/dashboard shortcuts or `runtime.execute_agent_request`.

The runtime runs deterministic shortcuts and the 8B planning loop, authorized
registered tools through `_workflow_tool_scheduler`, and specialist graphs.
The specialist graph controls input/source validation, data-intelligence handoff,
4B analytics decisions, execution permission, deterministic engines, claim and
evidence validation, 4B interpretation and 0.6B presentation validation. Scheduler
tasks persist execution identity and results. Models do not establish execution.
API finalization persists the assistant, workflow result and conversation lease.

PostgreSQL saver initialization is pooled and production-required. Specialist
graphs use workflow IDs as checkpoint thread IDs. Recovery checks ownership and
source identity. The request dispatcher itself is ephemeral. SQLite desktop
defaults cannot support the PostgreSQL saver. No custom SQLite saver is proposed.

Confirmed gaps: default-success callback handling in the request graph; planning
and tool loop remain inside a callback rather than central nodes; clarification
creates a linked new workflow; normal submissions use a server-generated key
rather than a client retry identity; normal chat streams/cancellation are absent.
Frontend buffers JSON and guards stale conversation responses, but has no normal
chat stream lifecycle. Diagnostic streaming is isolated and cannot establish
normal-chat acceptance. Existing finalization reconciles task failures with status.

Infrastructure probes: Docker Compose has no running services (authorized
`docker compose ps --format json` returned empty output); local ports 5432 and
11434 respond. This is connectivity only, not database authentication or model
availability. Compose defines PostgreSQL, Redis, MinIO, backend and worker, with
persistent volumes and health dependencies, but no frontend service.

Next bounded implementation: explicit request identity/stage and final outcome
validation, terminal failure/wait/completion transitions, and API trace evidence.
Do not represent these as complete central orchestration or durable recovery.
