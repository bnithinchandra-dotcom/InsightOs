# Everyday Chat Request Orchestration Design

## Status

Implemented for buffered chat dispatch. Normal authenticated chat streaming
and cancellation remain unimplemented; this is not a full acceptance design.

## Existing request lifecycle

The authenticated conversation endpoint in `backend/app/agent/api.py` owns
conversation and dataset authorization, ready-file selection, user-message
admission, workflow creation, history loading, assistant-message persistence,
and final workflow status. It also has deterministic preprocessing and
dashboard paths. Analytics requests enter `execute_agent_request` in
`backend/app/agent/runtime.py`; that runtime invokes the existing specialist
LangGraph and deterministic tool scheduler.

The prior request graph was only a scaffold around `SpecialistGraphState`.
It did not handle everyday chat and the live API did not invoke it.

## Design

`RequestOrchestrationState` is a small request-level state, separate from the
data-oriented `SpecialistGraphState`. The graph validates the non-empty user
request, calls the existing deterministic `is_everyday_chat_request`
classifier, and dispatches to exactly one execution callback:

- `everyday_chat`: calls `execute_everyday_chat`, which continues to use the
  independent `qwen3:1.7b` role and no data tools.
- `data_intelligence`: preserves the existing ready-file cleaning, dashboard,
  tool scheduling, request runtime, and specialist LangGraph path.

Pending clarifications, dashboard context, and conversation history continue
to inform the deterministic decision. Dataset presence is not itself a route
signal. The API's authentication, ownership checks, request admission,
conversation persistence, and completion transaction remain outside the
ephemeral routing graph.

The request router is not checkpointed. Conversation and workflow records
remain in the existing database, and analytics specialist execution continues
to use the existing PostgreSQL checkpointer when configured/required. The
request graph is not a restart-recovery mechanism.

## Streaming boundary

`AssistantStreamEventEmitter` and `frontend/src/assistantStream.js` currently
reject or suppress assistant text deltas. The normal conversation API is
buffered JSON; the streaming endpoint is restricted to diagnostic test
conversations and includes separate reservation/finalization behavior.

Do not enable `text_delta` by merely adding it to the event allowlist. A safe
implementation needs a separately gated user-visible text payload for the
tool-free Everyday Chat route, plus authenticated normal-conversation
admission, provider cancellation, account-budget reservation and settlement,
exactly-once assistant persistence, supersession handling, and frontend
refresh/cancellation behavior. Analytics output and specialist reasoning must
not be streamed through that route.

## Verification requirements

- Unit tests prove everyday and data branches are mutually exclusive.
- API tests prove persisted history, ownership, authorization, workflow
  status, and specialist execution contracts remain intact.
- A configured PostgreSQL environment is needed to verify restart recovery.
- A real authenticated browser session is needed to verify normal chat
  streaming, cancellation, and history refresh.
- Compose/Ollama verification is needed before claiming deployment acceptance.
