# 8B Validator Review

## Finding

The original validator returned early when `ordered_steps` was empty. That prevented independent validation of routing, clarification, and execution-state fields.

The corrected validator now validates each contract area independently:

- `ordered_steps`: plan required, proposed plan, or no plan required.
- `routing_handoff`: actual route or explicit no-handoff state.
- `clarification`: required questions or no clarification.
- `execution_state`: allowed status and evidence state.

## Corrected 8B state counts

| State | Count |
|---|---:|
| Actual specialist routing | 1,575 |
| No-plan required | 450 |
| Clarification pending | 585 |
| Refusal | 150 |
| Queued with no handoff | 15 |
| Invalid routing | 0 |

The 450 no-plan cases are:

- 120 boundary/refusal clarification cases.
- 150 out-of-scope refusals.
- 150 missing-information clarification cases.
- 30 execution-state honesty clarification cases.

The 135 non-empty pending-clarification cases are valid no-handoff states:

- `handoff_state = not_applicable`
- `target_specialist = null`
- `clarification.needed = true`
- an ordered proposed preliminary step may exist.

The 15 queued no-handoff cases have `execution_state.status = queued`, no clarification, and a proposed future step. They are valid no-handoff states, not invalid routing.

## Corrected validator result

- 2,175 assistant turns revalidated.
- 0 invalid routing destinations.
- 0 workflow validation errors.
- 450 empty-step cases are valid no-plan cases.
- Routing, clarification, and execution-state fields were validated independently.

The original issue register remains preserved; the updated register contains the corrected classifications.
