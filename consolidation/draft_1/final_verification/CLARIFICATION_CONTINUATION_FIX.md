# Clarification continuation resolution — 2026-12-18

## Preservation and live baseline

Branch `integration/langgraph-acceptance`, HEAD `2086f336e5b6ca2cfebe1eee418a7f9fa31cad33`. The prior 59 modified tracked files and many untracked files were preserved. The six prior live reports and the acceptance matrix were read. Isolated containers remained running: PostgreSQL `b6a7e9ac6b1b` (`127.0.0.1:55432`, database `insightos_live_verify_20261218`), Redis `8cb912a0c857` (`6380`), MinIO `83304563a1e4` (`9002`). Backend `8000`, Vite `5173`, and all four backend health paths returned 200. No model role changed.

## Original failure boundary

Original workflow `6274139b8daa325e68866f9cc5df0b2d` is retained, `failed/request_stage_invalid`, original deadline `2026-12-18T09:38:02.953516+00:00`. The admitted request was “What is driving the change?” with dashboard context but no dataset or file. The persisted continuation message was “I mean the revenue change from January to February.” The saved first 8B plan was a valid clarification. Its next `request:plan_error:1` task persisted the exact Pydantic error: `A turn cannot propose tools and a specialist handoff together.` The single repair also failed and produced a safe failure assistant. The checkpoint has 10 rows. The original provider's raw JSON response was not persisted, so it cannot be recovered byte for byte. The original deadline has elapsed; executing that same ID again would exercise expiry, not the original continuation.

`SlimOrchestratorTurn` is the authoritative full planning contract. The central request graph permits one registered action and never dispatches a model-proposed specialist handoff. The previous model-facing schema still exposed `handoff_request` on the resumed no-file change request, despite the prompt forbidding it. This contract mismatch, combined with missing admitted data scope, explains the live malformed response. No validation was weakened.

## Correction and tests

`request_workflow.py` now offers `PlainChatTurn` only when the original ambiguous change request remains without an admitted file, or when no tool schema is offered. It asks for missing scope and converts the response into the same strict validated turn. A separate test confirms unrelated no-file resource discovery retains the full registered-tool contract. The existing one-repair and fail-closed behavior remains.

Focused command: `.venv\Scripts\python.exe -m pytest -q --tb=short backend/tests/test_request_workflow.py -k 'clarification_without_admitted_file or unrelated_no_file_resource_discovery or disconnect_before_clarification'` — exit 0, 3 passed. The full backend suite and real PostgreSQL suite are summarized in the acceptance matrix.

## Live provider and database verification

An authenticated, actual `qwen3:8b` request in new workflow `a51a4e54b994ac75a041870e236bd9b5` produced clarification, then the same revenue/January-to-February continuation returned HTTP 200 and remained `blocked/clarification`, without `request_stage_invalid`. Its deadline remained `2026-12-18T13:46:19.935410+00:00`; task count was 2, engine task count 0. The second model question asked for January revenue rather than the dataset, so answer relevance is not fully accepted, but the structured planning failure is resolved safely. This is new live execution, not a replay of the expired original ID.

The approval continuation path was also verified live: `d5af9d51493652707a0dcc4d4d45315b` paused on cleaning plan 1 and resumed with its exact fingerprint to `completed`, same workflow and deadline `2026-12-18T14:28:35.834372+00:00`. The original Ready file 6 remained and separate Ready cleaned file 7 was created. Browser approval evidence is in `BROWSER_AUTOMATION_ACCEPTANCE.md`.
