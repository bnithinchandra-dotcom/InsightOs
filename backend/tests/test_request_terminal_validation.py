from types import SimpleNamespace

import pytest

from app.agent.langgraph_orchestrator import build_request_orchestration_graph


def invoke(outcome, **options):
    return build_request_orchestration_graph(
        data_intelligence_executor=lambda state: outcome, **options,
    ).invoke({"user_request": "Analyze the dataset", "workflow_id": "a" * 32})


@pytest.mark.parametrize("outcome", [None, object(), SimpleNamespace(status="invented")])
def test_invalid_executor_outcome_cannot_complete(outcome):
    state = invoke(outcome)
    assert state["execution_status"] == "failed"
    assert state["error_code"] == "request_outcome_invalid"
    assert state["workflow_stage"] == "failed"


@pytest.mark.parametrize("status", ["failed", "provider_unavailable", "blocked", "cancelled"])
def test_failure_terminal_stage_never_becomes_completed(status):
    state = invoke(SimpleNamespace(status=status, error_code="test_failure"))
    assert state["execution_status"] == status
    assert state["workflow_stage"] == status
    assert state["error_code"] == "test_failure"


def test_application_validator_rejects_completed_but_invalid_response():
    state = invoke(SimpleNamespace(status="completed"), outcome_validator=lambda state: False)
    assert state["execution_status"] == "failed"
    assert state["workflow_stage"] == "failed"


def test_pending_clarification_cannot_be_a_completed_request():
    state = invoke(SimpleNamespace(status="completed", structured_results=(
        {"type": "pending_clarification", "status": "pending"},
    )))
    assert state["execution_status"] == "blocked"
    assert state["workflow_stage"] == "waiting_for_clarification"
    assert state["clarification_status"] == "pending"
    assert state["workflow_id"] == "a" * 32


def test_empty_request_has_failure_terminal_stage_and_never_calls_executor():
    calls = []
    state = build_request_orchestration_graph(
        data_intelligence_executor=lambda state: calls.append(state),
    ).invoke({"user_request": " "})
    assert state["workflow_stage"] == "blocked"
    assert calls == []


def test_cleaning_preview_waits_for_approval_instead_of_completing_execution():
    state = invoke(SimpleNamespace(status="completed", structured_results=(
        {"tool": "cleaning_plan", "status": "succeeded", "data": {"status": "Requested"}},
    )))
    assert state["execution_status"] == "blocked"
    assert state["workflow_stage"] == "waiting_for_approval"
    assert state["approval_status"] == "pending"
