# Phase 3 Stage C1 security and cancellation

## Transport decision

Fetch streaming is preferred for this application because it can use existing cookie
authentication, mutating-request verification headers, CORS rules, and `AbortSignal`.
EventSource does not provide the same request-header control and is weaker for mutating
conversation operations.

The future route must remain opt-in and must not replace `POST
/api/v1/chat/conversations/{conversation_id}/messages`.

## Authentication and isolation

A future stream endpoint must:

- Require `AuthenticatedUser`
- Validate the signed session cookie
- Reject expired or disabled accounts
- Require CSRF verification for mutating stream setup
- Match `X-InsightOS-Account`
- Verify conversation ownership
- Verify project and dataset ownership
- Return no event until authentication and ownership succeed
- Bind event data to the conversation and workflow IDs
- Reject cross-account event injection

## Event security

The public event payload allowlist excludes:

- `content`
- `text`
- `thinking`
- `raw`
- `tool_arguments`
- `tool_result`
- `model_json`
- `draft`
- `analytics`

Events are bounded in size and sequence. Payload replay, duplicate sequence numbers,
and foreign-conversation events must be rejected.

## Cancellation semantics

Three states must remain distinct:

1. **Client disconnect**: network consumption stopped; provider work may continue.
2. **Explicit user cancellation**: backend must receive and attempt a cancellation
   operation tied to the processing token.
3. **Actual underlying cancellation**: provider, tool, graph, lifecycle, and account
   resources are confirmed canceled or released.

Frontend `AbortController` termination must not be described as backend Ollama
cancellation unless the server confirms the stop.

## Resource cleanup

On success or failure:

- Release the account generation context
- Release the model lifecycle lease
- Release the process-wide inference lock
- Complete or cancel scheduled tool work
- Clear the conversation processing state
- Preserve or invalidate workflow state consistently
- Prevent duplicate assistant persistence

No model lease may be released while the underlying generation still uses it.

