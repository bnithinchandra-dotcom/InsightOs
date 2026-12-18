# Draft 1 Everyday Chat Integration Report

**Status: Dedicated Everyday Chat and request-level buffered LangGraph
dispatch are integrated; final acceptance is not complete.**

Qwen3 1.7B is connected to the existing authenticated conversation lifecycle.
The existing analytics graph and specialist roles remain in place. The normal
chat UI still uses the buffered JSON API, and the full Compose/browser and
ready-dataset acceptance paths were not verified in this environment.

The current request-graph implementation and its additional verification are
recorded in [REQUEST_ORCHESTRATION_DESIGN.md](./REQUEST_ORCHESTRATION_DESIGN.md)
and
[REQUEST_ORCHESTRATION_IMPLEMENTATION_REPORT.md](./REQUEST_ORCHESTRATION_IMPLEMENTATION_REPORT.md).

## 1. Existing architecture discovered

- `backend/app/agent/config.py` owns Ollama and task-budget settings.
- `backend/app/agent/providers.py` implements the shared Ollama HTTP client,
  buffered generation, and an existing asynchronous Ollama stream reader.
- `backend/app/agent/model_router.py` enforces role-to-model selection,
  registry eligibility, request budgets, serialization, and lifecycle leases.
- `backend/app/agent/model_registry.py` is the static model/role capability
  allowlist.
- `backend/app/agent/api.py` owns the authenticated chat request lifecycle:
  conversation ownership checks, ready-file resolution, message/history
  persistence, workflow creation/finalization, and dispatch to cleaning,
  dashboard, or `execute_agent_request`.
- `backend/app/agent/runtime.py` executes the existing orchestrator and
  LangGraph/tool workflow. Analytics requests still enter this route.
- `backend/app/agent/model_lifecycle.py` serializes model transitions and
  releases a resident model when switching to another model. The coordinator
  is shared per Ollama endpoint.
- `frontend/src/ConversationWorkspace.jsx` calls the existing chat API and
  reloads persisted history. `frontend/src/api.js` retains the JSON response
  contract. The `/stream-test` API route is isolated from normal conversations.

The existing role environment variables and assignments were not changed.
Qwen3 1.7B is allowed only for the new `everyday_chat` role; it is not eligible
for orchestrator or specialist dispatch.

## 2. Files inspected

- Backend: `config.py`, `providers.py`, `model_router.py`, `model_registry.py`,
  `model_lifecycle.py`, `runtime.py`, `langgraph_orchestrator.py`, `api.py`,
  `contracts.py`, and the related provider, routing, lifecycle, runtime,
  streaming, registry, and API tests.
- Frontend: `ConversationWorkspace.jsx`, `api.js`, `assistantStream.js`, and
  `ConversationWorkspace.test.jsx`.
- Configuration and project evidence: `.env`, `.env.example`,
  `docker-compose.yml`, `README.md`, and
  `consolidation/draft_1/phase_1_audit/DRAFT_1_COMPLETION_ROADMAP.md`.

## 3. Files created and modified for this integration

- Added `backend/app/agent/everyday_chat.py` for deterministic intent routing
  and the dedicated no-tools chat execution.
- Added `backend/tests/test_everyday_chat.py`.
- Updated `backend/app/agent/config.py`, `providers.py`, `model_registry.py`,
  `model_router.py`, and `api.py`.
- Updated `backend/tests/test_model_registry.py` and
  `backend/tests/test_agent_api.py`.
- Added independent Everyday Chat settings to `.env.example` and to the
  existing ignored local `.env`; the specialist settings were left intact.
- Updated the Assistant configuration section of `README.md`.
- No frontend source changes were needed to route buffered chat through the
  existing interface; its current behavior is described under limitations.

The worktree contained other pre-existing edits. They were preserved.

## 4. Provider integration details

`EverydayChatProvider` reuses `OllamaProvider` rather than duplicating its
transport. It advertises the provider's existing stream implementation and
receives separate settings:

- `EVERYDAY_CHAT_ENABLED=true`
- `EVERYDAY_CHAT_PROVIDER=ollama`
- `EVERYDAY_CHAT_MODEL=qwen3:1.7b`
- `EVERYDAY_CHAT_TIMEOUT_SECONDS=90`
- `EVERYDAY_CHAT_MAX_OUTPUT_TOKENS=1024`
- `EVERYDAY_CHAT_CONTEXT_TOKENS=8192`
- `EVERYDAY_CHAT_KEEP_ALIVE_SECONDS=180`

The Ollama URL is inherited from `OLLAMA_BASE_URL`; no machine-specific URL or
credential was added. The Qwen3 request explicitly disables thinking. Chat
requests have no tools and are bounded by the dedicated context/output/timeout
settings. An unavailable model returns its provider error; the chat path does
not retry on a specialist model.

The model remains marked `candidate` in the static registry until the
application's approved validation process changes that status.

## 5. Routing implementation

`api.py` makes one deterministic decision inside the existing persisted chat
lifecycle. When Everyday Chat is enabled, ordinary conversation, knowledge,
programming, CSE, study, and application questions call `execute_everyday_chat`
before dataset cleaning, automatic dashboard generation, or LangGraph. Dataset
presence alone is not a routing signal.

Explicit dataset operations, ambiguous dataset actions, pending workflow
clarifications, dashboard-context requests, and follow-ups tied to prior
structured tool evidence remain on the existing workflow route. Ready-file
checks, authorization, backend execution validation, tool provenance, and
LangGraph handoffs remain unchanged.

The everyday response uses the existing conversation owner, persisted history,
workflow ID, and message response shape. A provider failure is persisted as a
clear failed response instead of triggering specialist fallback.

## 6. Frontend changes

The existing interface required no API contract change: it sends messages to
the same endpoint and receives the same persisted user/assistant turn response.
Conversation refresh/history behavior therefore remains on the existing path.

**Streaming is not wired through the normal chat UI/API.** The UI's
`sendConversationMessage` request remains buffered JSON. Streaming was
verified only against the dedicated provider implementation, not through the
authenticated frontend chat flow. Frontend cancellation is likewise not
connected to this new route.

## 7. Resource-management decisions

The everyday model has an independent 180-second Ollama keep-alive by default.
The existing per-endpoint lifecycle coordinator serializes inference, keeps
consecutive requests on the same loaded model, and unloads the prior model
before a model switch. Existing specialist keep-alive and routing settings
were not modified.

Live observation during verification: the machine reported 15.7 GiB total
physical memory; Ollama reported the resident Qwen3 1.7B model at 1.9 GB,
running on CPU with a 4096-token context. System free memory snapshots were
2.88–3.25 GiB. This is an observed residency snapshot, not a measured peak
resource result. No specialist model was loaded to measure switching because
the available free memory did not establish that doing so was safe.

## 8. Tests executed and exact results

- Focused backend command:
  `.\.venv\Scripts\python.exe -m pytest backend\tests\test_everyday_chat.py backend\tests\test_model_registry.py backend\tests\test_agent_model_router.py backend\tests\test_agent_api.py -q`
  — **103 passed**, 26 subtests passed, 329 warnings.
- Runtime/validation regression command:
  `.\.venv\Scripts\python.exe -m pytest backend\tests\test_hardening.py backend\tests\test_agent_streaming_foundation.py backend\tests\test_agent_runtime.py backend\tests\test_langgraph_orchestrator.py -q`
  — **136 passed**, 33 subtests passed, 1 skipped.
- Existing chat workspace frontend:
  `Push-Location frontend; npm test -- src/ConversationWorkspace.test.jsx`
  — **21 passed**.
- Frontend production build:
  `Push-Location frontend; npm run build`
  — **passed** with Vite 8.3.4.
- Python byte-compilation and scoped `git diff --check` — **passed**.
- A broader pre-existing stream/lifecycle regression run reported **40 failed,
  182 passed, 1 skipped**, and 70 passing subtests. The failures were in
  `test_agent_streaming_integration.py` and one
  `test_agent_model_lifecycle.py` case. This checkout already had edits to
  related API/provider/router files before this task; no clean baseline run
  was available, so failure attribution is unverified. These failures have
  not been hidden or fixed as unrelated scope.

## 9. Real Ollama/API verification evidence

`ollama list` resolved `qwen3:1.7b` (local tag, 1.4 GB on disk). An authenticated
FastAPI `TestClient` request used the real local Ollama daemon at
`http://127.0.0.1:11434` with the existing conversation endpoint and SQLite
test persistence:

| Request | API result | End-to-end | Model load | Generation | Output rate |
|---|---:|---:|---:|---:|---:|
| Cold: “In one short sentence, what is a prime number?” | 200, completed | 4769.3 ms | 3318.9 ms | 4639.3 ms request telemetry | 28.35 tokens/s, 24 output tokens |
| Warm follow-up: “Can you give a simple example?” | 200, completed | 1402.5 ms | 4.8 ms | 1385.7 ms request telemetry | 27.63 tokens/s, 29 output tokens |

Both turns used model `qwen3:1.7b`; the second request retained the first turn
in history. These measurements came from a local authenticated FastAPI test
client, not a running Compose deployment or browser session.

The real provider stream was also exercised directly: 19 output tokens,
204.2 ms to first content, 850.5 ms total. Closing a second stream after its
first content chunk completed in 204.2 ms without a close error. This verifies
the provider transport, not an API-to-browser stream.

No cold-start/warm timing was invented for streaming, no peak resource
measurement was taken, and model-switching overhead was not measured.

## 10. Known limitations and unresolved defects

- Final acceptance is **not complete**: normal chat streaming and cancellation
  are not connected end-to-end to the frontend.
- The full Docker Compose stack was not running. The actual configured
  `host.docker.internal` endpoint was not tested from inside the backend
  container; real API measurements used the local host endpoint.
- No real dataset-dependent request was run through the live 8B/4B/0.6B
  workflow. Deterministic API tests verify that data requests remain on the
  existing LangGraph entry point.
- Specialist interpretation/visualization invocation and model-switching
  performance were not live-measured.
- The 40 failures from the broader existing stream/lifecycle suite require a
  clean-baseline investigation before release.
- Resource peak and real-browser history refresh/cancellation behavior remain
  unverified.

## 11. Commands to start and verify

With the Everyday Chat variables above present in `.env` and Ollama running:

```powershell
ollama list
docker compose up --build -d
curl.exe http://127.0.0.1:8000/health
Push-Location frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`, authenticate, and send a general question twice
to exercise the warm multi-turn path. Upload a dataset and send a general
question to confirm it stays on Everyday Chat; then request a dataset operation
to use the existing analytics workflow. The live browser/Compose sequence was
not executed during this task.

Focused automated verification:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_everyday_chat.py backend\tests\test_model_registry.py backend\tests\test_agent_model_router.py backend\tests\test_agent_api.py -q
Push-Location frontend
npm test -- src/ConversationWorkspace.test.jsx
npm run build
```

## Addendum: request-level LangGraph dispatch

The request graph is no longer an unused analytics-only scaffold. Its typed
request state now validates and deterministically routes buffered chat to
either Everyday Chat or the existing data-execution callback. The authenticated
API invokes this graph after its existing ownership checks, history load, and
persisted user/workflow admission. The data callback preserves deterministic
cleaning/dashboard handling and the existing runtime/specialist graph.

The request graph itself is ephemeral; it does not replace conversation or
workflow persistence and is not evidence of request restart recovery. The
existing specialist graph remains responsible for analytics checkpointing.

The affected backend suites now report **232 passed, 4 skipped, 75 subtests
passed**. The stream/lifecycle suites report **69 passed, 55 subtests
passed**. The earlier 40-failure report in section 8 is historical and has
been superseded for those focused suites. Stream/lifecycle cleanup required a
production lifecycle fix for failed generations plus test fixture updates for
explicit keep-alive semantics.

Normal authenticated chat still does not stream visible tokens: the current
event emitter prohibits text deltas and the frontend uses buffered JSON. No
new real Ollama or browser run followed graph integration. Compose, live
dataset/specialist, PostgreSQL recovery, and performance acceptance remain
unverified; do not treat the feature as fully accepted.
