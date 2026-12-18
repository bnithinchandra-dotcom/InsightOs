# Everyday Chat Request Orchestration Implementation Report

## Status

The request-level LangGraph now controls buffered Everyday Chat versus the
existing data-intelligence execution path. The authenticated frontend still
uses the buffered chat API. Normal-chat streaming/cancellation, browser
acceptance, and complete runtime acceptance are not complete.

## Changes

- Replaced the request-graph alias to `SpecialistGraphState` with a dedicated
  `RequestOrchestrationState` and deterministic validation/routing/execution
  nodes in `backend/app/agent/langgraph_orchestrator.py`.
- Routed the authenticated conversation endpoint through that graph in
  `backend/app/agent/api.py`. The everyday branch calls
  `execute_everyday_chat`; the data branch retains the existing cleanup,
  dashboard, tool-scheduler, runtime, and specialist graph flow.
- Kept the request router ephemeral. Existing SQL conversation/workflow
  persistence and the specialist graph's PostgreSQL checkpointing remain the
  durability mechanisms.
- Fixed model lifecycle cleanup so a failed or cancelled generation attempts
  acknowledged model release even when successful requests use keep-alive.
  Successful generation retention remains configurable.
- Updated stream test doubles to accept the current `release_after` keyword,
  and set zero keep-alive explicitly in the test that asserts immediate model
  unloading.
- Added graph tests covering everyday/data branch exclusivity.

## Automated verification

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_agent_streaming_integration.py backend\tests\test_agent_model_lifecycle.py backend\tests\test_agent_runtime.py backend\tests\test_langgraph_orchestrator.py backend\tests\test_langgraph_milestone1.py backend\tests\test_langgraph_postgres_integration.py backend\tests\test_agent_api.py backend\tests\test_everyday_chat.py -q --tb=short
```

Result: **232 passed, 4 skipped, 75 subtests passed**. The output included
600 existing deprecation warnings. The four skipped tests include unavailable
PostgreSQL integration cases; they do not prove configured-database recovery.

Python byte-compilation passed for the changed backend modules and tests.
`git diff --check` passed for task files. A repository-wide diff check still
reports trailing whitespace in unrelated pre-existing changes in
`backend/app/agent/slim_orchestrator.py` and
`backend/tests/test_slim_orchestrator.py`; those files were not edited here.

The two remaining failures from the earlier stream/lifecycle rerun are
resolved: **69 passed, 55 subtests passed** in the stream and lifecycle suites.
The lifecycle
regression was caused by skipping failure cleanup when `release_after=False`;
the success-path fixture mismatch was corrected by explicitly selecting
zero-second retention for its immediate-unload assertion.

## Runtime and frontend evidence

No new real Ollama/API or browser run was performed after request-graph
integration. The earlier real Ollama timings in
`INTEGRATION_REPORT.md` predate this change and are not evidence that the new
graph-dispatched path was exercised against the live provider.

The existing normal chat frontend still submits buffered JSON. Streaming is
available only in the isolated test conversation route, and the shared stream
contract intentionally disallows text payloads. No user-visible streaming or
normal-chat cancellation claim is made.

No Compose/browser run, real dataset specialist workflow, peak resource
measurement, model-switch timing, or PostgreSQL restart-recovery test was
performed. These remain acceptance blockers.

## Start and verify

The existing local startup instructions and Everyday Chat configuration are
in `INTEGRATION_REPORT.md`. Focused regression verification is the pytest
command above. Use an actual configured PostgreSQL deployment and authenticated
browser before declaring restart recovery or full-stack acceptance.
