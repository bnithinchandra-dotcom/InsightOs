import copy
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
spec = importlib.util.spec_from_file_location("validator12", ROOT / "consolidation/remediation_phase_1_2/validator_repairs/validator.py")
v = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = v
spec.loader.exec_module(v)
from app.agent.tools import TOOL_DEFINITIONS
from app.agent.slim_orchestrator import SlimOrchestratorTurn

TOOLS = {d.name: v.ToolDefinition(d.name, d.arguments_model) for d in TOOL_DEFINITIONS}


def envelope():
    return {"schema_version": "insightos.orchestration.v1", "intent": "inspect", "objective": "Inspect file", "ordered_steps": [{"step_id": 1, "specialist": "deterministic_backend", "action": "Inspect file", "depends_on": []}], "clarification": {"needed": False, "questions": []}, "routing_handoff": {"handoff_state": "routing_proposed", "target_specialist": "deterministic_backend"}, "execution_state": {"status": "planned", "completed_actions": [], "pending_actions": ["inspect"]}, "user_response": "I will inspect the file.", "tool_calls": [{"name": "get_profile", "arguments": {"dataset_id": 1, "file_id": 2}}]}


def evaluate(data, **kwargs):
    issues, state = v.validate_proposed_turn(data, tool_definitions=TOOLS, **kwargs)
    return {i.error_code for i in issues}, state


@pytest.mark.parametrize("value,code", [
    (None, "output_not_object"), ([], "output_not_object"),
    ({"routing_handoff": {"handoff_state": [], "target_specialist": {}}}, "invalid_routing"),
    ({"ordered_steps": [{"step_id": 1, "specialist": [], "action": "a", "depends_on": []}]}, "specialist_invalid"),
    ({"execution_state": {"status": [], "completed_actions": [], "pending_actions": []}}, "execution_status_invalid"),
    ({"tool_calls": [{"name": "missing", "arguments": {}}]}, "unknown_registered_tool"),
    ({"tool_calls": [{"name": "get_profile", "arguments": {"dataset_id": "1", "file_id": 2}}]}, "invalid_tool_arguments"),
])
def test_malformed_values_return_issues(value, code):
    data = value if not isinstance(value, dict) else {**envelope(), **value}
    assert code in evaluate(data)[0]


def test_valid_tool_proposal_and_separate_runtime():
    assert evaluate(envelope())[0] == set()
    assert v.validate_runtime_turn(envelope(), SlimOrchestratorTurn)
    runtime = {"decision": "clarify", "intent": "inspect", "plan": [], "tool_calls": [], "handoff_request": None, "response": "Which file?", "clarification_questions": ["Which file?"]}
    assert not v.validate_runtime_turn(runtime, SlimOrchestratorTurn)


@pytest.mark.parametrize("steps,code", [
    ([{"step_id": 1, "specialist": "deterministic_backend", "action": "a", "depends_on": []}, {"step_id": 1, "specialist": "deterministic_backend", "action": "b", "depends_on": []}], "step_id_invalid"),
    ([{"step_id": 1, "specialist": "deterministic_backend", "action": "a", "depends_on": [2]}], "unknown_dependency"),
    ([{"step_id": i, "specialist": "deterministic_backend", "action": str(i), "depends_on": [i % 3 + 1]} for i in (1, 2, 3)], "dependency_cycle"),
    ([], "tool_without_step"),
])
def test_steps(steps, code):
    data = envelope(); data["ordered_steps"] = steps
    assert code in evaluate(data)[0]


def test_queued_needs_pending_actions():
    data = envelope(); data["tool_calls"] = []; data["routing_handoff"] = {"handoff_state": "not_applicable", "target_specialist": None}
    data["execution_state"] = {"status": "queued", "completed_actions": [], "pending_actions": []}
    assert "queued_actions_missing" in evaluate(data)[0]


def test_refusal_without_clarification():
    data = envelope(); data["tool_calls"] = []; data["ordered_steps"] = []
    data["routing_handoff"] = {"handoff_state": "not_applicable", "target_specialist": None}
    data["execution_state"] = {"status": "refused_out_of_scope", "completed_actions": [], "pending_actions": []}
    data["user_response"] = "I cannot do that."
    codes, state = evaluate(data)
    assert codes == set()
    assert state["workflow_state_class"] == "actual_refusal"


def test_clarification_without_questions():
    data = envelope(); data["clarification"] = {"needed": True, "questions": []}
    assert "clarification_questions_missing" in evaluate(data)[0]


def test_contradictory_planned_and_routed_states():
    data = envelope(); data["routing_handoff"]["handoff_state"] = "handoff_confirmed"
    assert "planned_handoff_contradiction" in evaluate(data)[0]
    data["routing_handoff"] = {"handoff_state": "not_applicable", "target_specialist": None}
    data["execution_state"]["status"] = "routed_to_specialist"
    assert "routed_status_without_route" in evaluate(data)[0]


def test_out_of_band_evidence_only():
    data = envelope(); data["execution_state"]["completed_actions"] = ["profiled"]
    assert "missing_backend_execution_evidence" in evaluate(data)[0]
    data["backend_evidence"] = {"source": "backend", "actions": {"profiled": {"status": "completed", "result_id": "r1"}}}
    assert "missing_backend_execution_evidence" in evaluate(data)[0]
    assert "field_set_mismatch" in evaluate(data)[0]
    data.pop("backend_evidence")
    evidence = {"source": "backend", "actions": {"profiled": {"status": "completed", "result_id": "r1"}}}
    assert evaluate(data, trusted_backend_evidence=evidence)[0] == set()
