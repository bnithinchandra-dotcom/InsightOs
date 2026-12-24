# Independent 8B Validation Report

## Method

The validator independently parses every assistant turn and checks:

- Proposed JSON field set and required strings.
- Ordered-step object, ID, specialist, action, and dependency consistency.
- Routing state/destination and no-handoff validity.
- Clarification needed/questions consistency.
- Execution status and clarification/status consistency.
- Backend execution evidence requirements.
- Tool name/argument availability.
- Handoff target/first-step consistency.
- Refusal semantics.
- Current `SlimOrchestratorTurn` Pydantic validation.

The validator does not treat an empty error field as success.

## Independent counts

| Metric | Count |
|---|---:|
| Assistant turns revalidated | 2175 |
| Actual specialist routing | 1575 |
| No-plan cases | 450 |
| Clarification pending | 585 |
| Actual out-of-scope refusals | 120 |
| Boundary clarification | 30 |
| Other clarification | 435 |
| Normal routing | 1575 |
| Queued without handoff | 15 |
| Invalid routing | 0 |
| Invalid execution states | 0 |
| Missing execution evidence | 2160 |
| Invalid tool proposals | 1575 |
| Structural errors | 0 |
| Runtime contract mismatches | 2175 |

The issue CSV contains every failed check with record ID and assistant-turn index.

## Executed test evidence

- Current backend contract tests: **167 passed**, 43 subtests passed, 2 Pydantic deprecation warnings.
- Command: `python -m pytest backend/tests/test_slim_orchestrator.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_agent_runtime.py backend/tests/test_agent_orchestrator.py -q`

## Refusal correction

The previous correction pass classified every `boundary_and_refusal_handling` record as refusal. This pass uses execution status and response semantics:

- 120 actual out-of-scope refusals.
- 30 boundary-related clarifications.
- 435 other clarifications.
- 1,455 normal routes.
- 15 queued without handoff.

The 30 boundary clarification cases are not actual refusals.

## State overlap

The counts above overlap by design:

- Clarification pending includes 585 turns.
- Actual specialist routing includes 1,575 turns.
- No-plan includes 450 turns.
- Refusal and clarification are separate semantic indicators.
- The workflow-state classification is mutually exclusive, but the independent indicators remain overlapping.

## 4B readiness from prior verified evidence

- 300 lift examples remain incorrect.
- 150 Pearson skewness values match after displayed rounding; metric terminology remains ambiguous.
- 45 source fixtures remain missing.
- 4B overall readiness remains BLOCKED.
