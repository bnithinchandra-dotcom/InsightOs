# 8B Execution Evidence Review

## Independent result

- 2,160 assistant turns have completed-action claims.
- 15 blocked missing-data turns have no completed-action claim.
- 0 assistant turns contain a tool-result relationship.
- 2,160 turns with completed-action claims fail the backend execution-evidence requirement.
- The 15 blocked missing-data turns have no completed execution evidence to validate.
- 1,575 actual specialist-routing turns have no registered tool name or exact arguments.

The dataset is a proposed interchange/planning schema. It is not evidence that backend execution occurred.

## Evidence boundary

The backend, not the model, owns execution:

- Tool name and arguments must be schema-valid.
- Tool execution must return a trusted result/reference.
- Completed actions must be derived from backend evidence.
- A model may propose work, but it may not claim completion.

The current 8B dataset's `execution_state.completed_actions` is scenario context. It cannot prove backend execution.

## Recommendation

Keep execution-state ownership in the backend. Direct runtime-contract training should emit tool proposals only; execution status should be generated after backend execution.
