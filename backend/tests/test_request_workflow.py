import json
from types import SimpleNamespace
from threading import Event
from unittest.mock import Mock

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.contracts import AgentOutcome, UsageMetadata
from app.agent.request_workflow import (
    RequestWorkflowState, RequestWorkflowServices, build_durable_request_graph, validate_request_state,
)
from app.agent.tools import ToolRegistry


def state(**updates):
    return RequestWorkflowState(workflow_id="a" * 32, owner_id=1, conversation_id=1,
        user_message_id=1, dataset_id=1, file_id=1, **updates).model_dump(mode="json")


def test_request_state_roundtrips_stage_timing_metadata():
    value = state(runtime_timing_ms={
        "validate_request_ms": 1.25,
        "orchestrator_plan_ms": 77155.0,
    })
    restored = validate_request_state(value)
    assert restored["runtime_timing_ms"]["validate_request_ms"] == 1.25
    assert restored["runtime_timing_ms"]["orchestrator_plan_ms"] == 77155.0


class Services(RequestWorkflowServices):
    def __init__(self, turns=(), objective="What is driving the change?"):
        self.records = {}
        self.context = {"workflow_id": "a" * 32, "owner_user_id": 1, "dataset_id": 1, "file_id": 1}
        self.owner = SimpleNamespace(id=1)
        self.registry = ToolRegistry()
        self.text = objective
        self.telemetry = []
        self.reject_plan = Mock()
        responses = [SimpleNamespace(response=SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(
                {"decision": turn["decision"], "tool": turn["tool_calls"][0] if turn["tool_calls"] else None, "questions": turn["clarification_questions"]}
                if objective.startswith("Run univariate EDA") else turn), tool_calls=()), finish_reason="stop", telemetry=None,
        )) for turn in turns]
        self._router = SimpleNamespace(complete=Mock(side_effect=responses), model_for=lambda role: "qwen3:8b")

    def authorize(self, value):
        validate_request_state(value)
        if value["owner_id"] != self.owner.id:
            raise PermissionError("Wrong owner")

    def record(self, key, value):
        self.records.setdefault(key, json.loads(json.dumps(value)))
        return key

    def artifact(self, reference):
        return self.records[reference]

    def objective(self, value):
        return self.text


def clarify_turn():
    return dict(decision="clarify", response="Which measure and time period?",
        clarification_questions=["Which measure and time period?"])


def test_state_roundtrip_contains_only_json_references():
    original = state(plan_reference="request:plan:0", result_references=["engine:123"])
    assert validate_request_state(json.loads(json.dumps(original))) == original
    assert "outcome" not in original


@pytest.mark.parametrize("field,value", [("owner_id", True), ("owner_id", -1), ("version", 2),
    ("version", True), ("stage", "invented"), ("specialist_thread", "b" * 32 + ":specialist:0"),
    ("workflow_id", "bad"), ("planning_round", 7), ("outcome", object())])
def test_invalid_restored_state_fails_closed(field, value):
    with pytest.raises((ValueError, TypeError)):
        validate_request_state({**state(), field: value})


def test_durable_graph_requires_a_checkpointer():
    with pytest.raises(ValueError, match="PostgreSQL"):
        build_durable_request_graph(services=Services(), checkpointer=None)


def test_legacy_callback_adapter_cannot_checkpoint_python_outcomes():
    from app.agent.langgraph_orchestrator import build_request_orchestration_graph
    with pytest.raises(ValueError, match="serializable"):
        build_request_orchestration_graph(checkpointer=InMemorySaver())


def test_clarification_interrupt_rebuild_and_resume_same_thread(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "true")
    services = Services([clarify_turn(), clarify_turn()])
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        result = graph.invoke(state(), config)
    assert result["__interrupt__"][0].value["kind"] == "clarification"
    assert graph.get_state(config).next == ("await_clarification",)
    restored = validate_request_state(graph.get_state(config).values)
    assert restored["stage"] == "waiting_for_clarification"
    rebuilt = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        resumed = rebuilt.invoke(Command(resume={"message_id": 3}), config)
    assert resumed["workflow_id"] == result["workflow_id"]
    assert resumed["clarification_message_ids"] == [3]
    assert resumed["planning_round"] == 1
    assert services.router.complete.call_count == 2


def test_clarification_without_admitted_file_uses_response_only_contract(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    from app.agent.slim_orchestrator import PlainChatTurn
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    services = Services([clarify_turn(), {
        "decision": "clarify", "response": "Which dataset contains revenue?",
        "clarification_questions": ["Which dataset contains revenue?"],
    }])
    services.registry.provider_schemas = Mock(return_value=[])
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    initial = RequestWorkflowState(workflow_id="a" * 32, owner_id=1,
        conversation_id=1, user_message_id=1).model_dump(mode="json")
    with active_deadline(60):
        first = graph.invoke(initial, config)
    assert first["__interrupt__"][0].value["kind"] == "clarification"
    services.text = "What is driving the change?\nUser clarification: Revenue from January to February."
    with active_deadline(60):
        second = graph.invoke(Command(resume={"message_id": 3}), config)
    assert second["__interrupt__"][0].value["kind"] == "clarification"
    assert second["planning_round"] == 1
    assert services.router.complete.call_count == 2
    request = services.router.complete.call_args.args[1]
    assert request.response_format == PlainChatTurn.model_json_schema()
    assert "No registered tool" in request.messages[0].content


def test_unrelated_no_file_resource_discovery_keeps_registered_contract(monkeypatch):
    from app.agent.slim_orchestrator import SlimOrchestratorTurn
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    turn = dict(decision="answer", intent="List projects", plan=[], tool_calls=[],
        handoff_request=None, response="No projects are attached.", clarification_questions=[])
    services = Services([turn], objective="List my projects")
    services.registry.provider_schemas = Mock(return_value=[{
        "type": "function", "function": {"name": "list_projects", "parameters": {"type": "object"}},
    }])
    initial = RequestWorkflowState(workflow_id="a" * 32, owner_id=1,
        conversation_id=1, user_message_id=1).model_dump(mode="json")
    build_durable_request_graph(services=services, checkpointer=InMemorySaver()).invoke(
        initial, {"configurable": {"thread_id": "a" * 32}})
    request = services.router.complete.call_args.args[1]
    assert request.response_format == SlimOrchestratorTurn.model_json_schema()


def test_expired_clarification_resume_does_not_call_provider(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "true")
    services = Services([clarify_turn(), clarify_turn()])
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        graph.invoke(state(), config)
    with active_deadline(0):
        result = graph.invoke(Command(resume={"message_id": 3}), config)
    assert result["execution_status"] == "failed"
    assert result["error_code"] == "workflow_deadline_exceeded"
    assert services.router.complete.call_count == 1


def test_disconnect_before_clarification_resume_stops_new_provider_stage(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    services = Services([clarify_turn(), clarify_turn()])
    services.disconnected = Event()
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        graph.invoke(state(), config)
    services.disconnected.set()
    with active_deadline(60):
        result = graph.invoke(Command(resume={"message_id": 3}), config)
    assert result["error_code"] == "client_disconnected"
    assert services.router.complete.call_count == 1


def test_unregistered_planning_action_never_executes(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    turn = dict(decision="continue", intent="Analyze data", plan=["Run action"],
        tool_calls=[{"name": "arbitrary_python", "arguments": {}}], handoff_request=None,
        response="I will check the data.", clarification_questions=[])
    services = Services([turn], objective="Analyze my dataset")
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    result = graph.invoke(state(), {"configurable": {"thread_id": "a" * 32}})
    assert result["execution_status"] == "failed"
    assert result["result_references"] == []


@pytest.mark.parametrize("decision,expected,calls", [("approve", "completed", 1), ("reject", "cancelled", 0)])
def test_cleaning_approval_interrupt_and_rejection(monkeypatch, decision, expected, calls):
    from app.agent.workflow_deadline import active_deadline
    plan = {"id": 17, "plan_fingerprint": "b" * 64, "status": "Requested", "cleaned_file_id": None}
    preview = AgentOutcome("completed", "Review cleaning plan.", (),
        ({"tool": "cleaning_plan", "status": "succeeded", "data": plan},), (), UsageMetadata())
    monkeypatch.setattr("app.agent.data_cleaning.clean_chat_dataset", lambda *args, **kwargs: preview)
    execute = Mock(return_value={"execution_id": 17, "cleaned_file_id": 2})
    monkeypatch.setattr("app.main.confirm_cleaning_plan", execute)
    services = Services(objective="Clean this dataset and remove duplicate rows")
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        paused = graph.invoke(state(), config)
    assert paused["__interrupt__"][0].value["kind"] == "approval"
    execute.assert_not_called()
    with active_deadline(60):
        result = build_durable_request_graph(services=services, checkpointer=saver).invoke(
            Command(resume={"decision": decision, "plan_fingerprint": "b" * 64}), config)
    assert result["execution_status"] == expected
    assert execute.call_count == calls
    assert result["workflow_id"] == paused["workflow_id"]


def test_expired_approval_resume_does_not_execute_cleaning(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    plan = {"id": 17, "plan_fingerprint": "b" * 64, "status": "Requested", "cleaned_file_id": None}
    preview = AgentOutcome("completed", "Review cleaning plan.", (),
        ({"tool": "cleaning_plan", "status": "succeeded", "data": plan},), (), UsageMetadata())
    monkeypatch.setattr("app.agent.data_cleaning.clean_chat_dataset", lambda *args, **kwargs: preview)
    execute = Mock(return_value={"execution_id": 17, "cleaned_file_id": 2})
    monkeypatch.setattr("app.main.confirm_cleaning_plan", execute)
    services = Services(objective="Clean this dataset and remove duplicate rows")
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        graph.invoke(state(), config)
    with active_deadline(0):
        result = graph.invoke(Command(resume={"decision": "approve", "plan_fingerprint": "b" * 64}), config)
    assert result["execution_status"] == "failed"
    assert result["error_code"] == "workflow_deadline_exceeded"
    execute.assert_not_called()


def test_central_graph_advances_existing_specialist_boundaries_without_engine_replay(monkeypatch):
    from tests.test_langgraph_orchestrator import (
        FakeRegistry, FakeScheduler, _mock_specialists, ARGUMENTS, DATASET_ID, FILE_ID,
    )
    from app.agent import langgraph_orchestrator as specialist_module
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    _mock_specialists(monkeypatch)
    monkeypatch.setattr(specialist_module, "validate_claim_envelope", lambda *args, **kwargs: ("verified", [], True))
    class Registry(FakeRegistry):
        def provider_schemas(self, **kwargs):
            return ({"type": "function", "function": {"name": "run_eda_analysis", "parameters": {"type": "object"}}},)
        def validate_proposal(self, name, arguments, **kwargs):
            assert name == "run_eda_analysis" and arguments == ARGUMENTS
            return arguments
    turn = dict(decision="continue", intent="Run requested univariate EDA", plan=["Execute EDA"],
        tool_calls=[{"name": "run_eda_analysis", "arguments": ARGUMENTS}], handoff_request=None,
        response="I will analyze the selected data.", clarification_questions=[])
    services = Services([turn], objective="Run univariate EDA on the amount column of the dataset.")
    services.registry = Registry()
    services.scheduler = FakeScheduler()
    services.checkpointer = InMemorySaver()
    services.reconcile_execution = Mock()
    services.context.update(dataset_id=DATASET_ID, file_id=FILE_ID)
    initial = state()
    initial.update(dataset_id=DATASET_ID, file_id=FILE_ID)
    config = {"configurable": {"thread_id": "a" * 32}, "recursion_limit": 40}
    graph = build_durable_request_graph(services=services, checkpointer=services.checkpointer)
    result = graph.invoke(initial, config)
    assert result["error_code"] is None, services.records
    assert result["response_reference"] is not None
    assert services.registry.engine_calls == 1
    assert result["result_references"][0].startswith("engine:")
    assert graph.get_state(config).next == ()
    graph.invoke(None, config)
    assert services.registry.engine_calls == 1


def test_engine_finishing_after_deadline_cannot_complete_or_replay(monkeypatch):
    from app.agent import workflow_deadline as budget
    from app.agent import langgraph_orchestrator as specialist_module
    from tests.test_langgraph_orchestrator import (
        FakeRegistry, FakeScheduler, _mock_specialists, ARGUMENTS, DATASET_ID, FILE_ID,
    )
    clock = [100.0]
    monkeypatch.setattr(budget, "monotonic", lambda: clock[0])
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    _mock_specialists(monkeypatch)
    monkeypatch.setattr(specialist_module, "validate_claim_envelope", lambda *args, **kwargs: ("verified", [], True))
    class Registry(FakeRegistry):
        def provider_schemas(self, **kwargs):
            return ({"type": "function", "function": {"name": "run_eda_analysis", "parameters": {"type": "object"}}},)
        def validate_proposal(self, name, arguments, **kwargs):
            return arguments
        def execute(self, name, arguments, *, context=None):
            result = super().execute(name, arguments, context=context)
            clock[0] += 6
            return result
    turn = dict(decision="continue", intent="Run requested univariate EDA", plan=["Execute EDA"],
        tool_calls=[{"name": "run_eda_analysis", "arguments": ARGUMENTS}], handoff_request=None,
        response="I will analyze the selected data.", clarification_questions=[])
    services = Services([turn], objective="Run univariate EDA on the amount column of the dataset.")
    services.registry = Registry()
    services.scheduler = FakeScheduler()
    services.checkpointer = InMemorySaver()
    services.reconcile_execution = Mock()
    services.context.update(dataset_id=DATASET_ID, file_id=FILE_ID)
    initial = state()
    initial.update(dataset_id=DATASET_ID, file_id=FILE_ID)
    config = {"configurable": {"thread_id": "a" * 32}, "recursion_limit": 40}
    graph = build_durable_request_graph(services=services, checkpointer=services.checkpointer)
    with budget.active_deadline(5):
        result = graph.invoke(initial, config)
    assert result["execution_status"] == "failed"
    assert result["error_code"] == "workflow_deadline_exceeded"
    assert services.registry.engine_calls == 1
    graph.invoke(None, config)
    assert services.registry.engine_calls == 1


@pytest.mark.parametrize("invalid", ["0" * 64, "expired"])
def test_invalid_or_expired_approval_cannot_complete(monkeypatch, invalid):
    from fastapi import HTTPException
    plan = {"id": 17, "plan_fingerprint": "b" * 64, "status": "Requested"}
    preview = AgentOutcome("completed", "Review plan.", (),
        ({"tool": "cleaning_plan", "status": "succeeded", "data": plan},), (), UsageMetadata())
    monkeypatch.setattr("app.agent.data_cleaning.clean_chat_dataset", lambda *args, **kwargs: preview)
    execute = Mock(side_effect=HTTPException(409, "The cleaning plan expired."))
    monkeypatch.setattr("app.main.confirm_cleaning_plan", execute)
    services = Services(objective="Clean this dataset and remove duplicate rows")
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    graph.invoke(state(), config)
    result = graph.invoke(Command(resume={"decision": "approve", "plan_fingerprint": invalid if invalid != "expired" else "b" * 64}), config)
    assert result["execution_status"] == "failed"
    assert execute.call_count == (1 if invalid == "expired" else 0)


def test_backend_cleaning_clarification_resumes_into_approval_in_same_workflow(monkeypatch):
    missing = AgentOutcome("blocked", "Name the transformations to preview.", (), (), (), UsageMetadata(), "cleaning_clarification_required")
    preview = AgentOutcome("completed", "Review plan.", (),
        ({"tool": "cleaning_plan", "status": "succeeded", "data": {"id": 17, "status": "Requested", "plan_fingerprint": "b" * 64}},), (), UsageMetadata())
    monkeypatch.setattr("app.agent.data_cleaning.clean_chat_dataset", Mock(side_effect=[missing, preview]))
    services = Services([clarify_turn()], objective="Clean this dataset")
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    first = graph.invoke(state(), config)
    assert first["__interrupt__"][0].value["kind"] == "clarification"
    second = graph.invoke(Command(resume={"message_id": 3}), config)
    assert second["workflow_id"] == first["workflow_id"]
    assert second["__interrupt__"][0].value["kind"] == "approval"
    assert second["clarification_message_ids"] == [3]
