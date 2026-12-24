# Phase 3 Stage C1 stream lifecycle

## Lifecycle

The future authenticated stream lifecycle is:

```text
Authentication
  -> Conversation ownership and project/dataset ownership
  -> Processing lease check
  -> User-message and workflow creation
  -> Status: request_accepted
  -> Model and inference queue acquisition
  -> Status/progress: waiting_for_inference
  -> Status/progress: model_execution_started
  -> Tool and specialist stages
  -> Validation started
  -> Response and evidence validation
  -> Database persistence transaction
  -> Completed event
```

## Stage responsibilities

### Authentication

`current_user()` validates the signed cookie, session expiry, account header, user
state, and CSRF header for mutating requests. A stream connection must use the same
authentication dependency and must not accept a weaker credential mechanism.

### Conversation ownership

The conversation ID must match the authenticated owner. Project and dataset access
must retain existing authorization checks. Foreign IDs must return a 404 or other
non-streaming public error before event subscription.

### Processing lease

The existing conversation processing token and status prevent concurrent response
generation. A future stream must emit a public conflict event or return HTTP 409
if a lease already exists.

### Provider execution

Only public progress events may describe queue, model execution, tools, and validation.
Provider chunks, hidden thinking, tool arguments, raw JSON, and analytical drafts stay
internal.

### Validation

The runtime must finish response validation and bounded repair before any
`text_delta` or `completed` event is authorized. Analytical and tool workflows must
remain withheld until evidence and response validation succeed.

### Persistence

The existing API commits the assistant message, workflow state, provenance, and
conversation state. `completed` is emitted only after that transaction commits.

## Terminal invariant

Exactly one terminal event may occur:

- `completed`
- `error`
- `cancelled`

No stream reconnect may replay or duplicate a persisted assistant message.

## Disconnect and supersession behavior

| Situation | Required behavior |
|---|---|
| Client disconnect before persistence | Record disconnection; do not emit completion; underlying execution may continue or cancel only if backend confirms cancellation |
| Client disconnect after persistence | Execution is complete; persisted response remains visible on conversation reload |
| Provider completes but validation fails | Emit public validation/provider error; no completed event |
| Persistence fails | Emit persistence error; no completed event |
| Superseding request | Cancel or supersede old workflow according to the processing lease; emit cancelled only if backend marks it cancelled |
| Reconnect | Resume from persisted state or require a new conversation read; do not replay provider chunks |

