import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.agent.slim_orchestrator import SlimOrchestratorTurn
from app.agent.tools import TOOL_DEFINITIONS
from validator import ToolDefinition, validate_proposed_turn, validate_runtime_turn

TOOLS = {d.name: ToolDefinition(d.name, d.arguments_model) for d in TOOL_DEFINITIONS}


def envelope():
    return {
        "schema_version": "insightos.orchestration.v1", "intent": "inspect",
        "objective": "Inspect file", "ordered_steps": [{"step_id": 1, "specialist": "deterministic_backend", "action": "Inspect file", "depends_on": []}],
        "clarification": {"needed": False, "questions": []},
        "routing_handoff": {"handoff_state": "routing_proposed", "target_specialist": "deterministic_backend"},
        "execution_state": {"status": "planned", "completed_actions": [], "pending_actions": ["inspect"]},
        "user_response": "I will inspect the file.",
        "tool_calls": [{"name": "get_profile", "arguments": {"dataset_id": 1, "file_id": 2}}],
    }


def check(data, **kwargs):
    return validate_proposed_turn(data, tool_definitions=TOOLS, **kwargs)


def codes(data, **kwargs):
    return {i.error_code for i in check(data, **kwargs)[0]}


def test_valid_proposed_tool_envelope():
    assert check(envelope())[0] == []


@pytest.mark.parametrize("call,code", [
    ({"name": "unknown", "arguments": {}}, "unknown_registered_tool"),
    ({"name": "get_profile"}, "missing_tool_arguments"),
    ({"name": "get_profile", "arguments": {"dataset_id": "1", "file_id": 2}}, "invalid_tool_arguments"),
])
def test_invalid_tool(call, code):
    data = envelope(); data["tool_calls"] = [call]
    assert code in codes(data)


def clarification():
    data = envelope()
    data["tool_calls"] = []; data["ordered_steps"] = []
    data["routing_handoff"] = {"handoff_state": "not_applicable", "target_specialist": None}
    data["execution_state"] = {"status": "awaiting_clarification", "completed_actions": [], "pending_actions": []}
    data["clarification"] = {"needed": True, "questions": ["Which file should I inspect?"]}
    return data


def test_no_handoff_clarification():
    assert check(clarification())[0] == []
    assert check(clarification())[1]["workflow_state_class"] == "clarification_pending"


def test_clarification_requires_questions():
    data = clarification(); data["clarification"]["questions"] = []
    assert "clarification_questions_missing" in codes(data)


def test_invalid_specialist_destination():
    data = envelope(); data["routing_handoff"]["target_specialist"] = "unknown"
    assert "invalid_routing" in codes(data)


def test_multistep_dependency_cycle():
    data = envelope()
    data["ordered_steps"] = [
        {"step_id": i, "specialist": "deterministic_backend", "action": str(i), "depends_on": [i % 3 + 1]}
        for i in (1, 2, 3)
    ]
    assert "dependency_cycle" in codes(data)


def test_completed_action_requires_trusted_evidence():
    data = envelope(); data["execution_state"]["completed_actions"] = ["profiled"]
    assert "missing_backend_execution_evidence" in codes(data)
    data["backend_evidence"] = {"source": "backend", "actions": {"profiled": {"status": "completed", "result_id": "r1"}}}
    assert "missing_backend_execution_evidence" in codes(data)
    data.pop("backend_evidence")
    evidence = {"source": "backend", "actions": {"profiled": {"status": "completed", "result_id": "r1"}}}
    assert check(data, trusted_backend_evidence=evidence)[0] == []


def test_runtime_contract_is_independent():
    turn = {"decision": "clarify", "intent": "inspect", "plan": [], "tool_calls": [], "handoff_request": None, "response": "Which file?", "clarification_questions": ["Which file?"]}
    assert validate_runtime_turn(turn, SlimOrchestratorTurn) == []
    assert "field_set_mismatch" in codes(turn)
    assert validate_runtime_turn(envelope(), SlimOrchestratorTurn)


def test_queued_and_refusal_classification():
    data = clarification(); data["clarification"] = {"needed": False, "questions": []}
    data["execution_state"]["status"] = "queued"
    assert check(data)[1]["workflow_state_class"] == "queued_without_handoff"
    data["execution_state"]["status"] = "refused_out_of_scope"
    data["clarification"] = {"needed": True, "questions": ["What is the scope?"]}
    data["user_response"] = "I cannot do that."
    assert check(data)[1]["workflow_state_class"] == "actual_refusal"
