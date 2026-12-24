import json
from contextlib import nullcontext
from types import SimpleNamespace
from threading import Event
from unittest.mock import Mock

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.contracts import AgentOutcome, ProviderError, UsageMetadata
from app.agent.request_workflow import (
    RequestWorkflowState, RequestWorkflowServices, EnginePlanningDecision, build_durable_request_graph,
    validate_request_state, _compact_planning_evidence, _unnecessary_project_clarification,
    _redundant_proceed_confirmation, _replan_context,
)
from app.agent.slim_orchestrator import SlimOrchestratorTurn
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


def test_replan_compacts_verified_eda_evidence_and_preserves_objective(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    objective = "Continue from the verified result and choose another analysis only if evidence requires it."
    tool_result = {
        "tool": "get_eda_result",
        "status": "succeeded",
        "summary": "Retrieved verified EDA result.",
        "data": {
            "id": 5,
            "dataset_id": 1,
            "file_id": 1,
            "table_index": 0,
            "analysis_type": "univariate",
            "status": "Completed",
            "result": {
                "source": {"dataset_id": 1, "file_id": 1, "table_index": 0, "artifact_sha256": "a" * 64},
                "algorithm_version": "univariate-1",
                "status": "completed",
                "analysis_type": "univariate",
                "requested_columns": ["net_amount", "segment"],
                "analyzed_columns": ["net_amount", "segment"],
                "rows_analyzed": 200,
                "exact": True,
                "configuration": {"percentiles": [25.0, 50.0, 75.0]},
                "configuration_sha256": "b" * 64,
                "columns": [
                    {
                        "name": "net_amount",
                        "data_type": "number",
                        "status": "completed",
                        "total_rows": 200,
                        "non_null_count": 200,
                        "null_count": 0,
                        "null_percentage": 0.0,
                        "statistics": {
                            "mean": 42.5,
                            "median": 40.0,
                            "minimum": 1.0,
                            "maximum": 180.0,
                            "range": 179.0,
                            "percentiles_linear": {"25.0": 20.0, "50.0": 40.0, "75.0": 65.0},
                            "box_plot": {"iqr_linear": 45.0, "outlier_count": 6},
                            "histogram": {"bins": [{"start": index, "count": index} for index in range(500)]},
                        },
                    },
                    {
                        "name": "segment",
                        "data_type": "string",
                        "status": "completed",
                        "total_rows": 200,
                        "non_null_count": 200,
                        "null_count": 0,
                        "null_percentage": 0.0,
                        "statistics": {
                            "distinct_value_count": 8,
                            "distinct_count_exact": True,
                            "frequencies": [
                                {"value": f"segment-{index}", "count": 2, "percentage_of_non_null": 1.0}
                                for index in range(100)
                            ],
                            "frequencies_truncated": True,
                        },
                    },
                ],
                "pair_results": [{
                    "left_column": "units",
                    "right_column": "net_amount",
                    "statistics": {
                        "pair_type": "numeric_numeric",
                        "valid_observations": 200,
                        "pearson_correlation": 0.25,
                    },
                }],
                "anomaly_summary": {"anomaly_count": 6, "threshold": 2.0},
                "dataset_overview": {
                    "duplicate_row_count": 0,
                    "group_means": [{
                        "category": "segment",
                        "measure": "net_amount",
                        "groups": [{"value": "segment-a", "count": 25, "mean": 44.5}],
                    }],
                },
                "warnings": [],
                "failure": None,
                "provenance": {"verification": {"status": "verified", "checks": [{"name": "source", "status": "verified"}]}},
            },
        },
    }
    original_tool_result = json.dumps(tool_result, sort_keys=True)
    services = Services([_summary_clarify_turn(1)], objective=objective)
    services.tool_results = lambda _: [tool_result]
    initial = state(result_references=["eda-result"])
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    graph.invoke(initial, {"configurable": {"thread_id": "a" * 32}})

    request = services.router.complete.call_args.args[1]
    prompt = request.messages[0].content
    evidence_marker = "Planning context: "
    evidence_text = prompt.split(evidence_marker, 1)[1]
    context = json.loads(evidence_text)
    evidence = context["evidence_index"][0]
    compact_result = evidence["observation"]
    assert request.messages[-1].content == objective
    assert len(evidence_text) < 8000
    assert len(evidence_text) < len(json.dumps(tool_result, separators=(",", ":"))) / 2
    assert (evidence["analysis_id"], evidence["dataset_id"], evidence["file_id"]) == (5, 1, 1)
    assert context["completed_actions"] == [{
        "operation": "eda-result", "tool": "get_eda_result", "status": "succeeded",
    }]
    assert compact_result["rows_analyzed"] == 200
    assert evidence["verification"] == "verified"
    assert {"label": "net_amount", "statistic": "mean", "value": 42.5} in compact_result["findings"]
    assert compact_result["pair_results"][0]["statistics"]["pearson_correlation"] == 0.25
    assert compact_result["dataset_overview"]["group_means"][0]["groups"][0]["mean"] == 44.5
    assert "histogram" not in evidence_text
    assert "segment-99" not in evidence_text
    assert json.dumps(tool_result, sort_keys=True) == original_tool_result

    detailed = json.loads(original_tool_result)
    from app.agent import tools
    from app.agent.contracts import ToolResult
    saved = ToolResult("succeeded", "Saved analysis", detailed["data"])
    monkeypatch.setattr(tools, "_call_api_tool", lambda *args, **kwargs: saved)
    detail = tools._get_eda(
        {"dataset_id": 1, "file_id": 1, "analysis_id": 5, "detail_column": "segment"},
        owner=services.owner,
    )
    assert detail.status == "succeeded"
    assert "detail_column" not in saved.data
    detailed["data"] = detail.data
    next_context = _replan_context(
        state(result_references=["eda-result", "segment-detail"]), [tool_result, detailed], (), None,
    )
    previous, newest = next_context["evidence_index"]
    assert "observation" not in previous
    assert newest["operation"] == "segment-detail"
    assert [item["name"] for item in newest["observation"]["column_details"]] == ["segment"]
    detailed["data"]["result"]["provenance"]["verification"]["status"] = "unavailable"
    unverified = _replan_context(state(result_references=["unverified"]), [detailed], (), None)
    assert unverified["evidence_index"] == []

    wrong_scope_result = json.loads(original_tool_result)
    wrong_scope_result["data"]["result"]["source"]["file_id"] = 2
    with pytest.raises(ValueError, match="does not match the admitted source"):
        _compact_planning_evidence([wrong_scope_result])


def test_oversized_original_objective_fails_before_model_call(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    objective = "Retrieve analysis 5. Keep this exact constraint. " + "é" * 6000
    services = Services(objective=objective)
    services.fail = Mock(wraps=services.fail)
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    result = graph.invoke(state(), {"configurable": {"thread_id": "a" * 32}})
    assert result["error_code"] == "agent_context_too_large"
    services.router.complete.assert_not_called()


def test_replan_rejects_completed_retrieval_before_dispatch(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    args = {"dataset_id": 1, "file_id": 1, "analysis_id": 5}
    services = Services([{
        "decision": "continue", "intent": "Retrieve analysis", "plan": [],
        "tool_calls": [{"name": "get_eda_result", "arguments": args}],
        "handoff_request": None, "response": "I will retrieve it.", "clarification_questions": [],
    }], objective="Use saved evidence to decide what else needs investigating.")
    services.tool_results = lambda _: [{
        "tool": "get_eda_result", "status": "succeeded", "data": {
            "dataset_id": 1, "file_id": 1, "id": 5,
        },
    }]
    services.completed_operation = Mock(return_value=True)
    services.scheduler = Mock()
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    result = graph.invoke(state(result_references=["previous"]), {"configurable": {"thread_id": "a" * 32}})
    assert result["execution_status"] == "failed"
    assert services.completed_operation.call_args.args[1:] == ("get_eda_result", args)
    services.scheduler.assert_not_called()


def test_summary_planner_timeout_does_not_fall_back_to_execution(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    services = Services(objective="Summarize this dataset.")
    services.tool_results = lambda _: [{
        "tool": "list_files", "status": "succeeded", "data": [{
            "dataset_id": 1, "id": 1, "status": "Ready",
            "tables": [{"table_index": 0, "schema": [{"name": "amount"}]}],
        }],
    }]
    services.router.complete.side_effect = ProviderError("provider_timeout", "Controlled timeout.")
    services.scheduler = Mock()
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    result = graph.invoke(state(result_references=["metadata"]), {"configurable": {"thread_id": "a" * 32}})
    assert result["error_code"] == "provider_timeout"
    assert result["execution_status"] == "failed"
    services.scheduler.assert_not_called()


def test_eda_compaction_leaves_unrelated_tool_results_unchanged():
    unrelated = {
        "tool": "list_files",
        "status": "succeeded",
        "data": [{"dataset_id": 1, "id": 1, "status": "Ready"}],
    }

    compacted = _compact_planning_evidence([unrelated])

    assert compacted[0] is unrelated


def test_planning_timeout_preserves_verified_eda_evidence_without_replay(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    tool_result = {
        "tool": "get_eda_result",
        "status": "succeeded",
        "data": {
            "id": 5,
            "dataset_id": 1,
            "file_id": 1,
            "result": {
                "source": {"dataset_id": 1, "file_id": 1, "table_index": 0},
                "status": "completed",
                "rows_analyzed": 5,
                "columns": [{
                    "name": "amount",
                    "statistics": {"mean": 12.5},
                }],
                "pair_results": [],
                "provenance": {"verification": {"status": "verified"}},
            },
        },
    }
    original_tool_result = json.dumps(tool_result, sort_keys=True)
    services = Services(
        [_summary_clarify_turn(1)],
        objective="Continue from the stored result and decide whether more analysis is needed.",
    )
    services.tool_results = lambda _: [tool_result]
    services.router.complete.side_effect = ProviderError(
        "provider_timeout",
        "Controlled planner timeout.",
    )
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "b" * 32}}

    failed = graph.invoke(state(result_references=["eda-result"]), config)
    replayed = graph.invoke(None, config)

    assert failed["execution_status"] == "failed"
    assert failed["error_code"] == "provider_timeout"
    assert failed["result_references"] == ["eda-result"]
    assert replayed["execution_status"] == "failed"
    assert replayed["result_references"] == ["eda-result"]
    assert services.router.complete.call_count == 1
    assert json.dumps(tool_result, sort_keys=True) == original_tool_result


def test_unverified_eda_evidence_is_not_compacted():
    tool_result = {
        "tool": "get_eda_result",
        "status": "succeeded",
        "data": {"result": {"provenance": {"verification": {"status": "unverified"}}}},
    }

    assert _compact_planning_evidence([tool_result]) == [tool_result]


def test_durable_history_includes_only_admitted_clarification_sequence():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Base
    from app.models import Conversation, ConversationMessage, User, WorkflowExecution

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    workflow_id = "a" * 32
    with sessions.begin() as session:
        session.add(User(id=1, email="owner@example.test"))
        session.add(Conversation(id=1, title="Test", owner_user_id=1, status="Active"))
        session.add(Conversation(id=2, title="Other", owner_user_id=1, status="Active"))
        session.add(ConversationMessage(id=99, conversation_id=2, sequence=1,
            role="user", content="Other conversation", metadata_json=None))
        messages = [
            (1, "user", "Earlier dataset result", None),
            (2, "assistant", "Verified earlier result", {"request_orchestration": {"workflow_id": "b" * 32}}),
            (3, "user", "Summarize this dataset", None),
            (4, "assistant", "Which columns?", {"request_orchestration": {"workflow_id": workflow_id}}),
            (5, "user", "All columns", None),
            (6, "assistant", "Which format?", {"request_orchestration": {"workflow_id": workflow_id}}),
            (7, "user", "Bullet points", None),
            (8, "user", "Unrelated later message", None),
        ]
        for sequence, role, content, metadata in messages:
            session.add(ConversationMessage(id=sequence, conversation_id=1, sequence=sequence,
                role=role, content=content, metadata_json=metadata))
        session.add(WorkflowExecution(id=workflow_id, owner_user_id=1, conversation_id=1,
            idempotency_key="test", objective="Summarize this dataset", status="blocked",
            source_scope={"submissions": {
                "first": {"user_message_id": 3, "assistant_sequence": 4},
                "second": {"user_message_id": 5, "assistant_sequence": 6, "continuation": {"message_id": 5}},
                "third": {"user_message_id": 7, "continuation": {"message_id": 7}},
            }}))
    services = RequestWorkflowServices(session_factory=sessions, context={"workflow_id": workflow_id},
        owner=SimpleNamespace(id=1), scheduler=None, checkpointer=None)
    checkpoint = RequestWorkflowState(workflow_id=workflow_id, owner_id=1,
        conversation_id=1, user_message_id=3, clarification_message_ids=[5, 7]).model_dump()
    history = services.recent_history(checkpoint)
    assert [item["content"] for item in history] == [item[2] for item in messages[:7]]
    assert services.objective(checkpoint) == "Summarize this dataset\nUser clarification: All columns\nUser clarification: Bullet points"
    assert services.recent_history(checkpoint) == history  # replay reconstructs the same context


class Services(RequestWorkflowServices):
    def __init__(self, turns=(), objective="What is driving the change?"):
        self.records = {}
        self.context = {"workflow_id": "a" * 32, "owner_user_id": 1, "dataset_id": 1, "file_id": 1}
        self.owner = SimpleNamespace(id=1)
        self.registry = ToolRegistry()
        self.text = objective
        self.telemetry = []
        self.reject_plan = Mock()
        queued = list(turns)
        def complete(role, request):
            turn = queued.pop(0)
            if request.response_format == EnginePlanningDecision.model_json_schema():
                turn = {"decision": turn["decision"],
                    "tool": turn["tool_calls"][0] if turn.get("tool_calls") else None,
                    "questions": turn["clarification_questions"]}
            return SimpleNamespace(response=SimpleNamespace(
                message=SimpleNamespace(content=json.dumps(turn), tool_calls=()),
                finish_reason="stop", telemetry=None))
        self._router = SimpleNamespace(complete=Mock(side_effect=complete), model_for=lambda role: "qwen3:8b")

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

    def tool_results(self, value):
        return []

    def completed_operation(self, value, name, arguments):
        return False


@pytest.mark.parametrize("mode", ["verified", "unauthorized", "missing", "non_numeric"])
def test_dataset_question_requires_owned_source_and_returns_exact_evidence(monkeypatch, mode):
    import pyarrow as pa
    from fastapi import HTTPException
    from app import main

    question = "How many rows and columns are in this dataset? What is the total Quantity?"
    services = Services(objective=question)
    services.sessions = lambda: nullcontext(SimpleNamespace(get=lambda *_: None))
    services.recent_history = lambda _: []
    initial = state()
    if mode == "missing":
        initial.update(dataset_id=None, file_id=None)
    table = pa.table({"Quantity": ["2", "4"] if mode == "non_numeric" else [2, 4]})
    def load(_session, sources, owner, _cleanup):
        assert [(source.dataset_id, source.file_id, source.table_index) for source in sources] == [(1, 1, 0)]
        assert owner.id == 1
        if mode == "unauthorized":
            raise HTTPException(status_code=404)
        return (SimpleNamespace(table=table, dataset_id=1, file_id=1, table_index=0,
                                checksum="a" * 64, artifact_sha256="b" * 64),)
    monkeypatch.setattr(main, "_load_multi_dataset_sources", load)
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    result = graph.invoke(initial, {"configurable": {"thread_id": "a" * 32}})
    outcome = services.outcome(result["response_reference"])
    services.router.complete.assert_not_called()
    if mode == "verified":
        evidence, = outcome.structured_results
        assert evidence["data"]["measurements"] == {"Rows": 2, "Columns": 1, "Total Quantity": "6"}
        assert evidence["data"]["normalized_artifact_sha256"] == "b" * 64
    else:
        assert outcome.status == "failed"
        assert not outcome.structured_results
        assert outcome.error_code == {
            "unauthorized": "dataset_source_unavailable",
            "missing": "dataset_source_required",
            "non_numeric": "dataset_measurement_unavailable",
        }[mode], outcome.assistant_text


@pytest.mark.parametrize("objective,ready,expected", [
    ("Summarize this dataset.", True, True),
    ("Give me the key points from this data.", True, True),
    ("Summarize this dataset.\nUser clarification: Use bullet points.", True, True),
    ("Summarize the dataset schema.", True, False),
    ("Summarize this dataset.", False, False),
])
def test_summary_eda_offer_requires_verified_ready_file(objective, ready, expected):
    services = Services(objective=objective)
    initial = state(result_references=["files"])
    assert not any(s["function"]["name"] == "run_eda_analysis" for s in
                   services.registry.provider_schemas(context=services.request_context(initial)))
    services.tool_results = lambda _: [{
        "tool": "list_files", "status": "succeeded",
        "data": [{"dataset_id": 1, "id": 1, "status": "Ready" if ready else "Failed",
                  "tables": [{"schema": [{"name": "amount"}]}]}],
    }]
    context = services.request_context(initial)
    assert any(s["function"]["name"] == "run_eda_analysis" for s in
               services.registry.provider_schemas(context=context)) is expected


@pytest.mark.parametrize("objective,proposal,expected_columns", [
    ("summarize Dataset1 in bullet points", "clarify", ["sales", "region", "cost"]),
    ("summarize Dataset1 in bullet points", "wrong_scope", ["sales", "region", "cost"]),
    ("What can you tell me about this data?", "valid", ["sales", "region", "cost"]),
    ("everything releted to sales", "valid", ["sales"]),
    ("everything related to sales", "wrong_scope", ["sales"]),
    ("summarize Dataset1 in bullet points\nUser clarification: everything related to sales",
     "wrong_scope", ["sales"]),
])
def test_summary_retrieves_metadata_then_validates_eda(monkeypatch, objective, proposal, expected_columns):
    from app.agent.contracts import ToolResult

    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    proposed = (
        _summary_clarify_turn(1) if proposal == "clarify"
        else {"table_index": 0, "columns": ["sales"],
              **({"dataset_id": 3} if proposal == "wrong_scope" else {})}
    )
    services = Services([proposed], objective=objective)
    services.recent_history = lambda _: [{"role": "user", "content": "summarize Dataset1 in bullet points"}]
    result = ToolResult(status="succeeded", summary="Found attached file", data=[
        {"id": 1, "dataset_id": 1, "status": "Ready",
         "tables": [{"table_index": 0, "schema": [{"name": name} for name in ("sales", "region", "cost")]}]},
    ])
    services.scheduler = Mock(return_value=("", result, "List files", "files"))
    services.tool_results = lambda _: [{"tool": "list_files", "status": "succeeded", "data": result.data}]
    services.specialist = Mock(side_effect=RuntimeError("stop before specialist execution"))
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    with pytest.raises(RuntimeError, match="stop before specialist execution"):
        graph.invoke(state(), {"configurable": {"thread_id": "a" * 32}})
    assert services.scheduler.call_args.args[:2] == ("list_files", {"dataset_id": 1})
    validation = services.records["request:validated_plan:1"]
    assert validation["turn"]["tool_calls"][0]["name"] == "run_eda_analysis"
    assert validation["turn"]["tool_calls"][0]["arguments"]["selected_columns"] == expected_columns
    assert validation["turn"]["tool_calls"][0]["arguments"]["dataset_id"] == 1
    assert services.router.complete.call_count == 1
    assert "verified_metadata" in services.router.complete.call_args.args[1].messages[0].content

def clarify_turn():
    return dict(decision="clarify", response="Which measure and time period?",
        clarification_questions=["Which measure and time period?"])


@pytest.mark.parametrize("exhausted", [False, True])
def test_truncated_planner_repairs_once_without_dispatch(exhausted, monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    services = Services([clarify_turn(), clarify_turn()])
    complete = services.router.complete.side_effect
    calls = []

    def inject(role, request):
        calls.append(request)
        result = complete(role, request)
        if len(calls) == 1 or exhausted:
            result.response.finish_reason = "length"
        return result

    services.router.complete.side_effect = inject
    graph = build_durable_request_graph(services=services, checkpointer=InMemorySaver())
    result = graph.invoke(state(), {"configurable": {"thread_id": "a" * 32}})
    assert len(calls) == 2
    assert calls[0].messages[-1] == calls[1].messages[-1]
    assert "truncated" in calls[1].messages[0].content
    assert result["result_references"] == []
    assert result["stage"] == ("failed" if exhausted else "waiting_for_clarification")


def test_proceed_confirmation_is_repaired_but_essential_scope_question_is_preserved():
    def turn(question):
        return SlimOrchestratorTurn(decision="clarify", intent="Analyze the request",
            plan=[], tool_calls=[], handoff_request=None, response=question,
            clarification_questions=[question])
    assert _redundant_proceed_confirmation(turn("Do you want me to proceed with the summary?"))
    assert not _redundant_proceed_confirmation(turn("Which measure and period should be analyzed?"))


def test_compact_planning_decision_rejects_mixed_action_and_clarification():
    tool = {"name": "list_files", "arguments": {"dataset_id": 31}}
    with pytest.raises(ValueError):
        EnginePlanningDecision.model_validate({"decision": "clarify", "tool": tool,
            "questions": ["Which file?"]})
    with pytest.raises(ValueError):
        EnginePlanningDecision.model_validate({"decision": "continue", "tool": tool,
            "questions": ["Which file?"]})
    assert EnginePlanningDecision.model_validate({"decision": "continue", "tool": tool,
        "questions": []}).decision == "continue"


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


def test_response_only_contract_preserves_available_scope_without_project_requirement(monkeypatch):
    from app.agent.slim_orchestrator import PlainChatTurn

    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    services = Services(
        [{
            "decision": "clarify",
            "response": "Which file should I use?",
            "clarification_questions": ["Which file should I use?"],
        }],
        objective="Run an analysis on my dataset",
    )
    services.context.update(project_id=None, dataset_id=31, file_id=None)
    services.registry.provider_schemas = Mock(return_value=[])
    initial = RequestWorkflowState(
        workflow_id="a" * 32,
        owner_id=1,
        conversation_id=1,
        user_message_id=1,
        dataset_id=31,
    ).model_dump(mode="json")
    result = build_durable_request_graph(
        services=services, checkpointer=InMemorySaver()
    ).invoke(initial, {"configurable": {"thread_id": "a" * 32}})

    request = services.router.complete.call_args.args[1]
    prompt = request.messages[0].content
    assert request.response_format == PlainChatTurn.model_json_schema()
    assert "Never ask which project a dataset belongs to" in prompt
    assert '"dataset_id":31' in prompt
    assert '"file_id":null' in prompt
    assert result["__interrupt__"][0].value["kind"] == "clarification"


def test_planning_context_preserves_existing_project_association(monkeypatch):
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    services = Services(
        [_summary_clarify_turn(31)],
        objective="Run an analysis on the sales dataset.",
    )
    services.context.update(project_id=9, dataset_id=31, file_id=31)
    initial = state()
    initial.update(dataset_id=31, file_id=31)
    result = build_durable_request_graph(
        services=services, checkpointer=InMemorySaver()
    ).invoke(initial, {"configurable": {"thread_id": "a" * 32}})

    prompt = services.router.complete.call_args.args[1].messages[0].content
    assert '"project_id":9' in prompt
    assert '"dataset_id":31' in prompt
    assert '"file_id":31' in prompt
    assert result["__interrupt__"][0].value["kind"] == "clarification"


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


@pytest.mark.parametrize(
    "objective,should_repair",
    [
        ("Summarize the attached dataset.", True),
        ("Summarize the attached dataset. It doesn't belong to any project.", True),
        ("Create a report for the project.", False),
    ],
)
def test_project_clarification_guard_respects_attached_scope_and_user_intent(
    objective, should_repair
):
    turn = SlimOrchestratorTurn.model_validate({
        "decision": "clarify",
        "intent": "Clarify project association.",
        "plan": [],
        "tool_calls": [],
        "handoff_request": None,
        "response": "Which project does the dataset belong to?",
        "clarification_questions": ["Which project does the dataset belong to?"],
    })
    assert _unnecessary_project_clarification(
        turn, objective, dataset_id=31
    ) is should_repair


def test_project_clarification_is_repaired_when_dataset_has_no_ready_file():
    turn = SlimOrchestratorTurn.model_validate({
        "decision": "clarify",
        "intent": "Clarify project association.",
        "plan": [],
        "tool_calls": [],
        "handoff_request": None,
        "response": "Which project does the dataset belong to?",
        "clarification_questions": ["Which project does the dataset belong to?"],
    })
    assert _unnecessary_project_clarification(
        turn, "Summarize the attached dataset.", dataset_id=31
    )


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


def _summary_clarify_turn(file_id):
    return dict(
        decision="clarify",
        intent="Clarify dataset summary scope.",
        plan=[],
        tool_calls=[],
        handoff_request=None,
        response="Which aspects of the dataset should I summarize?",
        clarification_questions=["Which aspects of the dataset should I summarize?"],
    )


@pytest.mark.parametrize(
    "objective,dataset_id,file_id,history,expected_category",
    [
        ("summarize the sales dataset", 31, 31, [], "data_intelligence"),
        (
            "yes summarize",
            31,
            31,
            [
                {"role": "user", "content": "summarize the sales dataset", "metadata": None},
                {
                    "role": "assistant",
                    "content": "Which project does the sales dataset belong to?",
                    "metadata": {
                        "request_orchestration": {"route": "data_intelligence", "stage": "waiting_for_clarification"},
                        "structured_results": [{"type": "pending_clarification", "status": "pending"}],
                    },
                },
            ],
            "data_intelligence",
        ),
        (
            "yes summarize",
            31,
            31,
            [
                {"role": "user", "content": "summarize the sales dataset", "metadata": None},
                {
                    "role": "assistant",
                    "content": "The workflow could not safely continue.",
                    "metadata": {
                        "execution_status": "failed",
                        "request_orchestration": {"route": "data_intelligence", "stage": "failed"},
                    },
                },
            ],
            "data_intelligence",
        ),
        ("summarize the sales dataset", None, None, [], "data_intelligence"),
        ("yes summarize", 31, None, [], "data_intelligence"),
        ("How do businesses make sales?", None, None, [], "everyday_chat"),
    ],
)
def test_classify_routes_dataset_summary_and_followups_correctly(
    monkeypatch, objective, dataset_id, file_id, history, expected_category
):
    from app.agent.workflow_deadline import active_deadline
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "true")
    monkeypatch.setattr(
        "app.agent.everyday_chat.execute_everyday_chat",
        lambda **kwargs: AgentOutcome("completed", "Everyday reply.", (), (), (), UsageMetadata()),
    )
    services = Services([_summary_clarify_turn(file_id)], objective=objective)
    if dataset_id is not None and file_id is not None:
        from app.agent.contracts import ToolResult
        services.scheduler = Mock(return_value=("", ToolResult(status="failed", summary="Metadata unavailable."), "", None))
    services.recent_history = lambda value, limit=12: history
    services.context.update(dataset_id=dataset_id, file_id=file_id)
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        initial = state()
        initial.update(dataset_id=dataset_id, file_id=file_id)
        result = graph.invoke(initial, config)
    assert result["category"] == expected_category
    if expected_category == "data_intelligence":
        if dataset_id is None:
            assert services.router.complete.call_count == 1
            assert result["__interrupt__"][0].value["kind"] == "clarification"
        else:
            services.router.complete.assert_not_called()
            assert result["execution_status"] == "failed"
            assert "__interrupt__" not in result
    else:
        assert services.router.complete.call_count == 0
        assert result["execution_status"] == "completed"


def test_replayed_dataset_summary_request_preserves_data_intelligence_route(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "true")
    history = [
        {"role": "user", "content": "summarize the sales dataset", "metadata": None},
        {
            "role": "assistant",
            "content": "The workflow could not safely continue.",
            "metadata": {
                "execution_status": "failed",
                "request_orchestration": {"route": "data_intelligence", "stage": "failed"},
            },
        },
    ]
    services = Services([_summary_clarify_turn(31)], objective="yes summarize")
    from app.agent.contracts import ToolResult
    services.scheduler = Mock(return_value=("", ToolResult(status="failed", summary="Metadata unavailable."), "", None))
    services.recent_history = lambda value, limit=12: history
    services.context.update(dataset_id=31, file_id=31)
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "a" * 32}}
    graph = build_durable_request_graph(services=services, checkpointer=saver)
    with active_deadline(60):
        initial = state()
        initial.update(dataset_id=31, file_id=31)
        first = graph.invoke(initial, config)
        replayed = graph.invoke(None, config)
    assert first["category"] == "data_intelligence"
    assert replayed["category"] == "data_intelligence"
    services.router.complete.assert_not_called()
    assert services.scheduler.call_count == 1


def test_unnecessary_project_question_is_repaired_and_attached_scope_executes(monkeypatch):
    from app.agent.workflow_deadline import active_deadline
    from app.agent import langgraph_orchestrator as specialist_module
    from tests.test_langgraph_orchestrator import (
        FakeRegistry,
        FakeScheduler,
        _mock_specialists,
        ARGUMENTS,
        DATASET_ID,
        FILE_ID,
    )

    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "false")
    clarification = "It doesn't belong to any project. I just want bullet points from the dataset."
    project_question = {
        "decision": "clarify",
        "intent": "Clarify project association.",
        "plan": [],
        "tool_calls": [],
        "handoff_request": None,
        "response": "Which project does the dataset belong to?",
        "clarification_questions": ["Which project does the dataset belong to?"],
    }
    execute_eda = {
        "decision": "continue",
        "intent": "Summarize the attached dataset.",
        "plan": ["Run the registered deterministic EDA operation."],
        "tool_calls": [{"name": "run_eda_analysis", "arguments": ARGUMENTS}],
        "handoff_request": None,
        "response": "I will analyze the attached dataset.",
        "clarification_questions": [],
    }
    _mock_specialists(monkeypatch)
    monkeypatch.setattr(
        specialist_module,
        "validate_claim_envelope",
        lambda *args, **kwargs: ("verified", [], True),
    )

    class Registry(FakeRegistry):
        def provider_schemas(self, **kwargs):
            return (
                {"type": "function", "function": {"name": "run_eda_analysis", "parameters": {"type": "object"}}},
                {"type": "function", "function": {"name": "run_quality_analysis", "parameters": {"type": "object"}}},
            )

        def is_engine_operation(self, name):
            return name in {"run_eda_analysis", "run_quality_analysis"}

        def validate_proposal(self, name, arguments, **kwargs):
            assert name == "run_eda_analysis" and arguments == ARGUMENTS
            return arguments

    services = Services(
        [project_question, execute_eda],
        objective="Run EDA on the sales dataset.\nUser clarification: " + clarification,
    )
    services.registry = Registry()
    services.scheduler = FakeScheduler()
    services.checkpointer = InMemorySaver()
    services.reconcile_execution = Mock()
    services.context.update(project_id=None, dataset_id=DATASET_ID, file_id=FILE_ID)
    graph = build_durable_request_graph(services=services, checkpointer=services.checkpointer)
    initial = state()
    initial.update(dataset_id=DATASET_ID, file_id=FILE_ID)
    with active_deadline(60):
        result = graph.invoke(initial, {"configurable": {"thread_id": "a" * 32}, "recursion_limit": 40})

    first_request = services.router.complete.call_args_list[0].args[1]
    second_request = services.router.complete.call_args_list[1].args[1]
    assert "A project association is optional" in first_request.messages[0].content
    assert '"project_id":null' in first_request.messages[0].content
    assert f'"dataset_id":{DATASET_ID}' in first_request.messages[0].content
    assert f'"file_id":{FILE_ID}' in first_request.messages[0].content
    assert "A project association is optional" in second_request.messages[0].content
    assert clarification in first_request.messages[-1].content
    assert result["execution_status"] == "completed", services.records
    assert services.registry.engine_calls == 1
    assert result["result_references"][0].startswith("engine:")
    assert result["result_references"][0] in services.scheduler.tasks
    replayed = graph.invoke(None, {"configurable": {"thread_id": "a" * 32}, "recursion_limit": 40})
    assert replayed["execution_status"] == "completed"
    assert services.registry.engine_calls == 1
