# 8B Contract Migration Requirements

## Dataset field mapping

| Dataset field | Required runtime transformation or training example |
|---|---|
| `schema_version` | Remove; runtime contract has no schema_version field. |
| `intent` | Map to runtime `intent`. |
| `objective` | Use as source for `plan` and exact tool arguments; new examples required. |
| `ordered_steps` | Convert to bounded `plan` strings and exact `tool_calls`; no tool name/args exist today. |
| `ordered_steps.step_id` | Preserve order only; runtime has no step_id field. |
| `ordered_steps.specialist` | Map to `handoff_request` or registered tool call; exact mapping is unresolved. |
| `ordered_steps.action` | Use as plan text and tool argument source; exact args require new examples. |
| `ordered_steps.depends_on` | Runtime has no dependency field; backend workflow graph must own dependencies. |
| `clarification.needed` | Map to `decision=clarify`. |
| `clarification.questions` | Map to `clarification_questions`. |
| `routing_handoff.handoff_state` | Map to `decision=continue`/handoff request or null. |
| `routing_handoff.target_specialist` | Map to `handoff_request.agent` or null; current runtime only supports data_intelligence handoff. |
| `execution_state.status` | Remove from model target; backend owns execution status. |
| `execution_state.completed_actions` | Remove from model target; backend supplies trusted evidence. |
| `execution_state.pending_actions` | Convert to plan/tool proposals only when backend can execute. |
| `user_response` | Map to runtime `response`. |

## New training examples required

- Exact registered tool names.
- Exact schema-valid arguments.
- Runtime decision values.
- Direct handoff request fields.
- Clarification decisions.
- Backend-owned execution status.
- Failure/retry examples.
- Multi-turn follow-up examples.

## Runtime changes required

No runtime changes are required for Option B's direct contract. The backend adapter is only needed for compatibility with existing interchange-envelope consumers.
