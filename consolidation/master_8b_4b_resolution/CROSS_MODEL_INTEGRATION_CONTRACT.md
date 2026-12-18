# Cross-Model Integration Contract

## Responsibility boundaries

### 8B Orchestrator

- Understand intent.
- Produce a bounded plan.
- Propose registered tools and exact arguments.
- Request specialist handoff only when supported.
- Ask for clarification when required.
- Communicate only backend-verified execution status.

### 4B Analytics Specialist

- Interpret deterministic backend results.
- Explain supplied aggregates/statistics.
- Cite evidence references.
- Identify missing or unsupported evidence.
- Never calculate values from raw source data unless the backend supplies a deterministic result.
- Never claim causal effect from correlation alone.

## Shared canonical context

```json
{
  "workflow_id": "32-character identifier",
  "conversation_id": 123,
  "dataset_id": 456,
  "file_id": 789,
  "source_fingerprint": "64-character SHA-256",
  "objective": "user objective",
  "evidence_references": [],
  "execution_status": "planned|succeeded|failed|blocked"
}
```

## Orchestrator-to-backend request

```json
{
  "decision": "continue",
  "intent": "short intent",
  "plan": ["future work"],
  "tool_calls": [
    {"name": "run_eda_analysis", "arguments": {}}
  ],
  "handoff_request": null,
  "response": "",
  "clarification_questions": []
}
```

The backend must validate `name` against the registered tool list and `arguments` against the tool schema. The model must not be allowed to invent tool names or arguments.

## Backend execution result

```json
{
  "status": "succeeded",
  "data": {},
  "warnings": [],
  "references": [],
  "limitations": [],
  "error_code": null,
  "retryable": null,
  "task_reference": "durable task reference"
}
```

## Analytics input

```json
{
  "objective": "interpret the supplied deterministic result",
  "deterministic_result": {},
  "evidence_references": [],
  "allowed_claims": [],
  "source_scope": {
    "dataset_id": 456,
    "file_id": 789,
    "source_fingerprint": "64-character SHA-256"
  }
}
```

## Analytics output

```json
{
  "status": "completed|blocked|unsupported",
  "summary": "grounded explanation",
  "claim_references": [],
  "unsupported_claims": [],
  "limitations": []
}
```

The backend must reject numerical claims not present in the supplied deterministic result.

## Failure and missing-evidence handling

- `planned` means no execution evidence.
- `succeeded` requires a trusted backend result.
- `failed` requires `error_code` and safe user-facing explanation.
- `blocked` requires missing evidence or unsupported scope.
- The 8B model must not turn a failed or blocked result into success.

## Translation boundary

The backend adapter may translate the 8B proposed interchange envelope to the current runtime contract. It must not fabricate tool arguments or execution evidence. The 4B free-form target should be adapted through a separate result-normalization layer, not forced into the 8B schema.
