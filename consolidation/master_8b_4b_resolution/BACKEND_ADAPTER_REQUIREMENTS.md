# Backend Adapter Requirements

## 8B adapter

1. Parse `insightos.orchestration.v1` as a proposed interchange envelope.
2. Map `intent` to runtime `intent`.
3. Convert `ordered_steps` to bounded `plan` strings only if the model output is a plan, not a completed execution claim.
4. Convert `clarification.needed/questions` to `decision=clarify` plus `clarification_questions`.
5. Convert `user_response` to runtime `response`.
6. Convert `routing_handoff` to `handoff_request` only when target is the supported `data_intelligence` handoff.
7. Require explicit `tool_calls` with registered tool names and schema-valid arguments. Never infer missing arguments.
8. Reject or quarantine `execution_state.completed_actions` unless backend execution evidence is supplied.
9. Preserve conversation history separately; do not encode history in the adapter's output schema.
10. Run `SlimOrchestratorTurn` validation after translation.

## 4B adapter/result-normalization layer

1. Keep the 4B role separate from the 8B runtime turn contract.
2. Supply deterministic result context, source scope, and evidence references.
3. Use an Analytics Explanation contract with `status`, `summary`, `claim_references`, `unsupported_claims`, and `limitations`.
4. Validate every numeric claim against the supplied deterministic result.
5. Reject unsupported skewness, lift, p-value, row count, and source claim unless present in supplied evidence.
6. Preserve the existing free-form Markdown target only if a separate renderer/validator is used.
7. Do not reuse `AnalyticsDecision` as the explanation contract; it currently approves exact engine tools, not analytical narrative.

## Shared validation

- Validate dataset/file/source scope.
- Validate evidence reference identity.
- Reject stale or changed source fingerprints.
- Reject a model's claim of completed execution without a trusted task/result reference.
- Preserve error code and retryability.
- Keep the adapter read-only in the audit phase; no code changes are authorized yet.

## Required tests after approval

- 8B schema translation tests for every distinct field mapping.
- 8B tool argument validation tests.
- 8B execution-evidence tests.
- 4B claim grounding tests.
- 4B lift/skewness rejection tests.
- Cross-model handoff and source-scope tests.
- Held-out regression tests.
