# Shared deadline verification

The implementation changes `request_admission.py`, `request_workflow.py`, `model_router.py`, and new `workflow_deadline.py`. Tests use deterministic clocks and model/engine doubles. They are not live Ollama or live PostgreSQL evidence.

| Scenario | Test | Result |
|---|---|---|
| Provider finishes in budget | `test_provider_finishes_within_shared_deadline` | passed |
| Provider returns after budget | `test_provider_finishing_after_shared_deadline_cannot_report_success` | passed; `workflow_deadline_exceeded` |
| Expired budget before provider dispatch | `test_expired_budget_rejects_operation_before_provider_dispatch` | passed; no provider call |
| Engine returns after budget | `test_engine_finishing_after_deadline_cannot_complete_or_replay` | passed; failed graph result; one engine call on replay |
| Persisted resume/recovery deadline | `test_persisted_deadline_is_stable_on_resume_and_recovery`, `test_expired_persisted_deadline_does_not_reset`, `test_expired_recovery_does_not_invoke_graph` | passed |
| Clarification resume before/after expiry | `test_clarification_interrupt_rebuild_and_resume_same_thread`, `test_expired_clarification_resume_does_not_call_provider` | passed |
| Approval resume before/after expiry | `test_cleaning_approval_interrupt_and_rejection`, `test_expired_approval_resume_does_not_execute_cleaning` | passed |
| Late final persistence | `test_expiry_before_final_persistence_replaces_success` | passed; persisted response changed to failure |

Focused command: `.\\.venv\\Scripts\\python.exe -m pytest -q --tb=short backend/tests/test_shared_workflow_deadline.py backend/tests/test_request_workflow.py backend/tests/test_agent_model_router.py backend/tests/test_agent_streaming_integration.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_workflow_execution.py backend/tests/test_timeout_hardening.py` with `PYTHONPATH=backend`; 172 passed, 1 skipped, exit 0. Final full-suite totals are in `FINAL_REGRESSION_RECONCILIATION.md`.

The default backend suite reports 1403 passed and 12 skipped. The focused stream tests cover cancellation and timeout behavior in the separate streaming API route. PostgreSQL request admission integration tests are skipped without `INSIGHTOS_TEST_POSTGRES_DSN`; this run therefore does not prove production checkpoint recovery or response commits against PostgreSQL.

The tests show deadline accounting and fail-closed responses in deterministic paths. They do not prove cancellation of an already-running synchronous engine, immediate cancellation on HTTP disconnect, live PostgreSQL restart recovery, or atomic exclusion of a deadline crossing between the final database clock check and commit. These remain verification limitations and Draft 1 acceptance blockers.
