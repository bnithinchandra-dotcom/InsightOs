"""PostgreSQL API persistence tests with model fixtures, not live inference proof."""
import hashlib
import os
import json
import queue
import threading
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.auth import Principal, current_user
from app.agent import api
from app.agent.checkpointer import initialize_postgres_checkpoint_saver
from app.agent.contracts import AgentOutcome, UsageMetadata
from app.agent.request_admission import invocation_lock
from app.models import Conversation, ConversationMessage, User, WorkflowExecution, WorkflowTask
from tests.postgres_test_identity import require_disposable_database


@pytest.mark.parametrize("database", ["insightos", "insightos_verification", "insightos_test_wrong"])
def test_disposable_guard_rejects_other_database_before_connecting(database, monkeypatch):
    from tests import postgres_test_identity

    nonce = "a" * 32
    monkeypatch.setenv("INSIGHTOS_TEST_POSTGRES_NONCE", nonce)
    connect = Mock(side_effect=AssertionError("A protected target must not be opened."))
    monkeypatch.setattr(postgres_test_identity.psycopg, "connect", connect)
    with pytest.raises(RuntimeError, match="disposable"):
        require_disposable_database(f"postgresql://test_{nonce}:unused@127.0.0.1:55438/{database}")
    connect.assert_not_called()


@pytest.fixture
def postgres_api(monkeypatch):
    dsn = os.getenv("INSIGHTOS_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("Set INSIGHTOS_TEST_POSTGRES_DSN for PostgreSQL request persistence tests.")
    require_disposable_database(dsn)
    engine = create_engine(dsn.replace("postgresql://", "postgresql+psycopg://", 1))
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions() as session:
        user, other = User(email=uuid4().hex + "@example.invalid"), User(email=uuid4().hex + "@example.invalid")
        session.add_all([user, other])
        session.flush()
        conversation = Conversation(owner_user_id=user.id, title="Test request graph", history_class="normal")
        session.add(conversation)
        session.commit()
        owner_id, other_id, conversation_id = user.id, other.id, conversation.id
    saver = initialize_postgres_checkpoint_saver(dsn, required=True)
    monkeypatch.setattr(api, "SessionLocal", sessions)
    monkeypatch.setattr(api, "get_initialized_postgres_checkpoint_saver", lambda: saver)
    monkeypatch.setenv("EVERYDAY_CHAT_ENABLED", "true")
    call = Mock(return_value=AgentOutcome("completed", "Persisted PostgreSQL answer.", (), (), (), UsageMetadata()))
    monkeypatch.setattr("app.agent.everyday_chat.execute_everyday_chat", call)
    previous = main.app.dependency_overrides.get(current_user)
    main.app.dependency_overrides[current_user] = lambda: Principal(owner_id)
    try:
        # Lifespan is intentionally managed by the existing shared test saver.
        client = TestClient(main.app)
        yield client, sessions, owner_id, other_id, conversation_id, call
        client.close()
    finally:
        if previous is None:
            main.app.dependency_overrides.pop(current_user, None)
        else:
            main.app.dependency_overrides[current_user] = previous
        engine.dispose()


def test_postgres_replay_recovery_fingerprint_and_ownership(postgres_api):
    client, sessions, owner, other, conversation, calls = postgres_api
    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    payload = {"content": "Explain Python recursion", "request_id": "postgres_replay_test"}
    first = client.post(endpoint, json=payload)
    assert first.status_code == 200, first.text
    replay = client.post(endpoint, json=payload)
    assert replay.status_code == 200, replay.text
    assert first.json() == replay.json()
    assert calls.call_count == 1
    assert client.post(endpoint, json={**payload, "content": "Different question"}).status_code == 409
    workflow = first.json()["workflow_id"]
    recovered = client.post(f"/api/v1/chat/workflows/{workflow}/recover")
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["assistant_message"]["id"] == first.json()["assistant_message"]["id"]
    assert calls.call_count == 1
    with sessions() as session:
        stored = session.get(WorkflowExecution, workflow)
        assert stored.source_scope["submissions"]
        assert stored.source_scope["user_message_id"] == first.json()["user_message"]["id"]
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 2
    main.app.dependency_overrides[current_user] = lambda: Principal(other)
    assert client.post(endpoint, json=payload).status_code == 404
    assert client.post(f"/api/v1/chat/workflows/{workflow}/recover").status_code == 404


def test_postgres_lost_response_after_commit_replays_same_message(postgres_api, monkeypatch):
    from app.agent import request_admission as admission

    client, sessions, _, _, conversation, calls = postgres_api
    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    payload = {"content": "Explain Python recursion", "request_id": "lost_committed_response"}
    finish = admission._finish
    committed = []

    def lose_response(*args, **kwargs):
        committed.append(finish(*args, **kwargs))
        raise RuntimeError("Injected loss after assistant transaction committed")

    with monkeypatch.context() as patcher:
        patcher.setattr(admission, "_finish", lose_response)
        with pytest.raises(RuntimeError, match="Injected loss"):
            client.post(endpoint, json=payload)

    replay = client.post(endpoint, json=payload)
    assert replay.status_code == 200
    assert replay.json()["assistant_message"]["id"] == committed[0]["assistant_message"]["id"]
    assert replay.json()["workflow_id"] == committed[0]["workflow_id"]
    assert calls.call_count == 1
    with sessions() as session:
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 2
        workflow = session.get(WorkflowExecution, replay.json()["workflow_id"])
        workflow.source_scope = {**workflow.source_scope,
                                 "workflow_deadline_utc": "2000-01-01T00:00:00+00:00"}
        session.commit()
    recovered = client.post(f"/api/v1/chat/workflows/{replay.json()['workflow_id']}/recover")
    assert recovered.status_code == 200
    assert recovered.json()["assistant_message"] == replay.json()["assistant_message"]
    assert calls.call_count == 1


@pytest.mark.parametrize("fault", ["storage_error", "connection_loss"])
def test_postgres_final_storage_failure_recovers_without_regeneration(postgres_api, fault):
    from sqlalchemy import event, text
    from sqlalchemy.exc import OperationalError

    client, sessions, _, _, conversation, calls = postgres_api
    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    payload = {"content": "Explain Python recursion", "request_id": "final_storage_failure"}
    injected = []

    def interrupt_commit(session):
        if any(isinstance(row, ConversationMessage) and row.role == "assistant"
               for row in session.identity_map.values()):
            injected.append(True)
            if fault == "storage_error":
                raise OperationalError(None, None, OSError("injected commit failure"))
            # The fixture verifies the disposable database identity before opening sessions.
            pid = session.scalar(text("SELECT pg_backend_pid()"))
            with sessions.kw["bind"].connect() as fault_connection:
                assert fault_connection.scalar(
                    text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid}
                )

    event.listen(sessions.class_, "before_commit", interrupt_commit)
    try:
        response = client.post(endpoint, json=payload)
    finally:
        event.remove(sessions.class_, "before_commit", interrupt_commit)
    assert injected == [True]
    assert response.status_code == 503
    assert "same request ID" in response.json()["detail"]
    assert calls.call_count == 1
    with sessions() as session:
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 1
    recovered = client.post(endpoint, json=payload)
    assert recovered.status_code == 200
    assert recovered.json()["assistant_message"]["content"] == "Persisted PostgreSQL answer."
    assert calls.call_count == 1
    with sessions() as session:
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 2


def test_postgres_same_request_retry_recovers_missing_assistant(postgres_api):
    client, sessions, _owner, _other, conversation, calls = postgres_api
    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    payload = {"content": "Explain Python recursion", "request_id": "postgres_missing_assistant"}
    first = client.post(endpoint, json=payload)
    assert first.status_code == 200, first.text
    workflow_id = first.json()["workflow_id"]
    key = hashlib.sha256(payload["request_id"].encode()).hexdigest()

    with sessions() as session:
        workflow = session.get(WorkflowExecution, workflow_id)
        scope = dict(workflow.source_scope)
        submission = dict(scope["submissions"][key])
        assistant = session.query(ConversationMessage).filter_by(
            conversation_id=conversation,
            sequence=submission["assistant_sequence"],
            role="assistant",
        ).one()
        session.delete(assistant)
        submission.pop("assistant_sequence")
        scope["submissions"][key] = submission
        scope["active_submission"] = key
        workflow.source_scope = scope
        workflow.status = "running"
        session.commit()

    responses = queue.Queue()

    def retry():
        try:
            responses.put(("response", client.post(endpoint, json=payload)))
        except BaseException as error:
            responses.put(("error", error))

    thread = threading.Thread(target=retry, daemon=True)
    thread.start()
    thread.join(timeout=30)
    assert not thread.is_alive(), "Missing-assistant retry exceeded the 30-second bound."
    kind, value = responses.get_nowait()
    if kind == "error":
        raise value
    recovered = value
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["workflow_id"] == workflow_id
    assert recovered.json()["assistant_message"]["id"] != first.json()["assistant_message"]["id"]
    assert recovered.json()["assistant_message"]["content"] == first.json()["assistant_message"]["content"]
    replay = client.post(endpoint, json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json()["assistant_message"]["id"] == recovered.json()["assistant_message"]["id"]
    assert calls.call_count == 1


def test_postgres_database_lock_excludes_concurrent_admission(postgres_api):
    client, sessions, owner, other, conversation, calls = postgres_api
    with invocation_lock(sessions, owner, conversation):
        blocked = client.post(f"/api/v1/chat/conversations/{conversation}/messages",
            json={"content": "Explain Python recursion", "request_id": "concurrent_submission"})
    assert blocked.status_code == 409
    calls.assert_not_called()
    with sessions() as session:
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 0


def test_final_checkpoint_wins_over_stale_workflow_flag(postgres_api):
    client, sessions, owner, other, conversation, calls = postgres_api
    response = client.post(f"/api/v1/chat/conversations/{conversation}/messages",
        json={"content": "Explain Python recursion", "request_id": "checkpoint_finalization"})
    assert response.status_code == 200, response.text
    first = response.json()
    with sessions() as session:
        workflow = session.get(WorkflowExecution, first["workflow_id"])
        workflow.status = "running"
        session.commit()
    resumed = client.post(f"/api/v1/chat/workflows/{first['workflow_id']}/recover")
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["assistant_message"]["id"] == first["assistant_message"]["id"]
    assert calls.call_count == 1


def test_uncertain_engine_reservation_is_not_reexecuted(postgres_api):
    from app.agent.request_workflow import RequestWorkflowServices, ExecutionReconciliationRequired
    client, sessions, owner, other, conversation, calls = postgres_api
    with sessions() as session:
        workflow = WorkflowExecution(id=uuid4().hex, owner_user_id=owner, conversation_id=conversation,
            idempotency_key=uuid4().hex, objective="Analysis", status="running")
        session.add(workflow)
        session.flush()
        session.add(WorkflowTask(id=uuid4().hex, workflow_id=workflow.id, task_key="engine:uncertain",
            sequence=1, agent="deterministic_bi_engine", task_type="run_eda_analysis", status="running",
            idempotency_key=uuid4().hex, idempotent=False, retry_count=0, max_retries=0, timeout_seconds=60))
        session.commit()
        workflow_id = workflow.id
    services = RequestWorkflowServices(session_factory=sessions, context={"workflow_id": workflow_id},
        owner=Principal(owner), scheduler=lambda *args, **kwargs: pytest.fail("Engine must not dispatch"), checkpointer=None)
    with pytest.raises(ExecutionReconciliationRequired):
        services.reconcile_execution({"workflow_id": workflow_id})
    with sessions() as session:
        task = session.query(WorkflowTask).filter_by(workflow_id=workflow_id).one()
        assert task.status == "blocked"
        assert task.error_code == "outcome_uncertain"


@pytest.mark.parametrize("mode", ["unsafe", "safe", "committed"])
def test_worker_process_loss_preserves_execution_identity(postgres_api, tmp_path, mode):
    from app.workflow_execution import persist_workflow_task, recover_persisted_workflow, run_persisted_workflow

    _, sessions, owner, _, conversation, _ = postgres_api
    workflow_id = uuid4().hex
    with sessions() as session:
        workflow = WorkflowExecution(id=workflow_id, owner_user_id=owner, conversation_id=conversation,
            idempotency_key=workflow_id, objective="Controlled process interruption", status="running")
        session.add(workflow)
        session.flush()
        task = persist_workflow_task(session, workflow, {
            "task_id": "engine", "agent": "deterministic_bi_engine", "operation": "test_engine",
            "depends_on": [], "input_references": [], "output_references": [],
            "idempotent": mode == "safe", "max_retries": int(mode == "safe"),
        })
        session.commit()
        task_id, execution_key = task.id, task.idempotency_key
    marker = tmp_path / "worker-entered"
    child = """
import os, sys, time
from pathlib import Path
from tests.postgres_test_identity import require_disposable_database
require_disposable_database(os.environ['INSIGHTOS_TEST_POSTGRES_DSN'])
from app.database import SessionLocal
from app.workflow_execution import run_persisted_workflow
workflow_id, mode, marker = sys.argv[1:]
def execute(task):
    if mode != 'committed':
        Path(marker).touch()
        time.sleep(120)
    return {'value': 42}
with SessionLocal() as session:
    run_persisted_workflow(session, workflow_id, {'test_engine': execute})
    session.commit()
Path(marker).touch()
time.sleep(120)
"""
    backend = Path(__file__).resolve().parents[1]
    process = subprocess.Popen([sys.executable, "-c", child, workflow_id, mode, str(marker)], cwd=backend)
    try:
        deadline = time.monotonic() + 30
        while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(.05)
        assert marker.exists(), "Child must reach the controlled engine boundary"
        with sessions() as session:
            assert session.get(WorkflowTask, task_id).status == ("completed" if mode == "committed" else "running")
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)

    replacement = Mock(return_value={"value": 42})
    with sessions() as session:
        _, report = recover_persisted_workflow(
            session, workflow_id, {"test_engine": replacement}, lambda *_: True,
            stale_before=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        run_persisted_workflow(session, workflow_id, {"test_engine": replacement})
        session.commit()
        [task] = session.query(WorkflowTask).filter_by(workflow_id=workflow_id).all()
        assert (task.id, task.idempotency_key) == (task_id, execution_key)
        assert task.status == ("blocked" if mode == "unsafe" else "completed")
        assert report[{"unsafe": "not_replayed", "safe": "recovered", "committed": "reused"}[mode]] == ["engine"]
        if mode != "unsafe":
            assert task.result_summary == {"value": 42}
    assert replacement.call_count == int(mode == "safe")


@pytest.mark.parametrize("scenario", [
    "finish", "investigate", "anomaly", "limited", "repeat", "failed_followup",
    "presentation_timeout", "review_timeout",
])
def test_dataset_overview_persists_engine_evidence_and_replays(
    postgres_api, monkeypatch, tmp_path, scenario, record_property,
):
    from io import BytesIO

    import pyarrow as pa
    import pyarrow.parquet as pq

    from app.agent import langgraph_orchestrator as specialists
    from app.agent.contracts import ModelResponse, ProviderError, ProviderMessage
    from app.agent.evidence_review import EvidenceReview
    from app.agent.model_router import RoutedCompletion
    from app.agent.request_workflow import RequestWorkflowServices
    from app.agent.specialist_agents import AnalyticsDecision, DataIntelligenceResult
    from app.models import Dataset, EDAAnalysis, Project
    from app.storage import FilesystemObjectStore

    client, sessions, owner, _, conversation, everyday = postgres_api
    monkeypatch.setattr(main, "SessionLocal", sessions)
    storage = FilesystemObjectStore(tmp_path / "overview-objects")
    monkeypatch.setattr(main, "get_storage_client", lambda: storage)
    with sessions.begin() as session:
        project = Project(name="Overview fixture", user_id=owner)
        session.add(project)
        session.flush()
        dataset = Dataset(name="Dataset1", project_id=project.id, status="Ready")
        session.add(dataset)
        session.flush()
        record = session.get(Conversation, conversation)
        record.project_id, record.dataset_id = project.id, dataset.id
        dataset_id = dataset.id

    sales, regions = (
        ([10, 11, 12, 12, 13, 14, 15, 16, 1000], ["West"] * 2 + ["East"] * 6 + ["West"])
        if scenario == "anomaly" else ([10, 20, 10], ["West", "East", "West"])
    )
    content = BytesIO()
    pq.write_table(pa.table({"Sales": sales, "Region": regions}), content)
    uploaded = client.post(f"/api/v1/datasets/{dataset_id}/files", headers={"X-InsightOS-Request": "1"},
        files={"file": ("Dataset1.parquet", content.getvalue(), "application/vnd.apache.parquet")})
    assert uploaded.status_code == 201, uploaded.text
    file_id = uploaded.json()["file"]["id"]
    normalized = client.post(f"/api/v1/datasets/{dataset_id}/files/{file_id}/normalize",
        headers={"X-InsightOS-Request": "1"})
    assert normalized.status_code == 200, normalized.text

    if scenario == "failed_followup":
        original = main.analyze_dataset_file_eda

        def fail_second(*args, **kwargs):
            if kwargs["request"]["analysis_type"] == "bivariate":
                from fastapi import HTTPException
                raise HTTPException(409, {"code": "row_limit", "message": "Controlled EDA row limit."})
            return original(*args, **kwargs)

        monkeypatch.setattr(main, "analyze_dataset_file_eda", fail_second)

    def complete(role, request):
        if request.response_format == EvidenceReview.model_json_schema():
            assert role == "orchestrator"
            if scenario == "review_timeout":
                raise ProviderError("provider_timeout", "Controlled evidence-review timeout.")
            review_input = json.loads(request.messages[-1].content)
            observed = review_input["observations"][-1]
            assert observed["evidence"]["task"].startswith("engine:")
            assert observed["call"]["arguments"]["file_id"] == file_id
            if len(review_input["observations"]) == 1 and scenario == "anomaly":
                assert observed["evidence"]["outlier_columns"] == [{"column": "Sales", "outliers": 1}]
                body = {"decision": "investigate", "assessment": "unexpected",
                    "reason": "Check whether the extreme sale is flagged by the anomaly screen.",
                    "tool": {"name": "run_eda_analysis", "arguments": {"dataset_id": dataset_id,
                        "file_id": file_id, "table_index": 0, "analysis_type": "anomaly_detection",
                        "selected_columns": ["Sales"]}}}
            elif len(review_input["observations"]) == 1 and scenario in {"investigate", "repeat", "failed_followup"}:
                call = observed["call"] if scenario == "repeat" else {
                    "name": "run_eda_analysis",
                    "arguments": {"dataset_id": dataset_id, "file_id": file_id, "table_index": 0,
                                  "analysis_type": "bivariate", "selected_columns": ["Sales", "Region"]},
                }
                body = {"decision": "investigate", "assessment": "unexpected",
                        "reason": "Check whether sales differ by region.", "tool": call}
            elif observed["evidence"]["status"] == "failed":
                body = {"decision": "limited", "assessment": "failed",
                        "reason": "The regional comparison could not run.", "tool": None}
            elif scenario == "limited":
                body = {"decision": "limited", "assessment": "insufficient",
                        "reason": "The verified figures cannot establish the cause of the difference.", "tool": None}
            else:
                body = {"decision": "finish", "assessment": "sufficient",
                        "reason": "The observations answer the overview request.", "tool": None}
        elif role == "orchestrator":
            if request.messages[-1].content == "Compare regional performance":
                prompt = request.messages[0].content
                call = {"name": "list_files", "arguments": {"dataset_id": dataset_id}}
                if "\nPlanning context: " in prompt:
                    context = json.loads(prompt.split("\nPlanning context: ", 1)[1])
                    assert context["completed_actions"][0]["tool"] == "list_files"
                    assert context["evidence_index"][0]["file_metadata"][0]["id"] == file_id
                    call = {"name": "run_eda_analysis", "arguments": {
                        "dataset_id": dataset_id, "file_id": file_id, "analysis_type": "bivariate",
                        "table_index": 0, "selected_columns": ["Sales", "Region"],
                    }}
                body = {"decision": "continue", "tool": call, "questions": []}
            else:
                body = {"decision": "clarify", "tool": None, "questions": ["Which metric?"]}
        elif role == "analytics_modelling":
            findings = json.loads(request.messages[1].content)["context"]["findings"]
            body = {"contract_version": 1, "finding_ids": [
                item["id"] for item in findings if item["statistic"] == "mean"
            ][:8]}
        else:
            assert role == "insights_visualization"
            if scenario == "presentation_timeout":
                raise ProviderError("provider_timeout", "Controlled presentation timeout.")
            body = {"contract_version": 1, "status": "completed"}
            presented = json.loads(request.messages[1].content)["context"]["engine_result"]["data"]
            if "result" in presented:
                body["summary"] = "Verified comparisons are available."
            else:
                body["lead_column_ids"] = [0]
        return RoutedCompletion(role, router.model_for(role), ModelResponse(
            ProviderMessage(role="assistant", content=json.dumps(body)), "stop"))

    router = SimpleNamespace(complete=Mock(side_effect=complete), model_for=lambda role: {
        "orchestrator": "qwen3:8b", "analytics_modelling": "qwen3:4b-instruct",
        "insights_visualization": "qwen3:0.6b",
    }[role])
    monkeypatch.setattr(RequestWorkflowServices, "router", property(lambda self: router))
    monkeypatch.setattr(specialists, "run_data_intelligence", lambda router, **kwargs: (
        DataIntelligenceResult(contract_version=1, status="completed", observed_fields=["Sales", "Region"],
            summary="Verified inspection fields.", recommended_operation="run_eda_analysis",
            evidence_references=kwargs["evidence_references"]), "qwen3:4b-instruct"))
    monkeypatch.setattr(specialists, "run_analytics_decision", lambda router, **kwargs: (
        AnalyticsDecision(contract_version=1, status="approved", summary="Execute the validated overview.",
            tool_name=kwargs["tool_name"], arguments=kwargs["arguments"],
            evidence_references=kwargs["preparation"].handoff_context.evidence_references), "qwen3:4b-instruct"))

    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    payload = {"content": "summarize Dataset1 in bullet points", "request_id": "verified_dataset_overview"}
    first = client.post(endpoint, json=payload)
    assert first.status_code == 200, first.text
    body = first.json()
    expected_status = (
        "partial" if scenario in {"limited", "repeat", "failed_followup", "presentation_timeout", "review_timeout"} else
        "completed"
    )
    assert body["execution_status"] == expected_status, body
    assert ("9 rows analyzed" if scenario == "anomaly" else "3 rows analyzed") in body["assistant_message"]["content"]
    assert "Exact duplicate rows: 1" in body["assistant_message"]["content"]
    if scenario == "review_timeout":
        assert "Some parts of the objective remain unresolved." in body["assistant_message"]["content"]
    if scenario == "presentation_timeout":
        assert "Presentation could not be completed" in body["assistant_message"]["content"]
    if scenario in {"investigate", "anomaly"}:
        assert "Further investigation" in body["assistant_message"]["content"]
    if scenario == "investigate":
        assert "Sales by Region = East" in body["assistant_message"]["content"]
    model_call_count = router.complete.call_count
    assert client.post(endpoint, json=payload).json() == body
    if scenario == "review_timeout":
        assert router.complete.call_count == model_call_count
    else:
        everyday.assert_not_called()
    roles = [call.args[0] for call in router.complete.call_args_list]
    expected_roles = ["orchestrator", "analytics_modelling", "orchestrator"] + (
        ["analytics_modelling", "orchestrator"] if scenario in {"investigate", "anomaly"} else
        ["orchestrator"] if scenario == "failed_followup" else []
    ) + ["insights_visualization"]
    assert roles == expected_roles
    with sessions() as session:
        analyses = session.query(EDAAnalysis).filter_by(dataset_id=dataset_id, file_id=file_id).all()
        assert len(analyses) == (2 if scenario in {"investigate", "anomaly"} else 1)
        if scenario == "anomaly":
            assert next(row for row in analyses if row.analysis_type == "anomaly_detection").result[
                "anomaly_summary"]["anomaly_count"] == 1
        analysis = next(row for row in analyses if row.analysis_type == "univariate")
        assert analysis.result["dataset_overview"]["duplicate_row_count"] == 1
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 2
        tasks = session.query(WorkflowTask).filter_by(workflow_id=body["workflow_id"], task_type="run_eda_analysis").all()
        assert sorted(task.status for task in tasks) == (
            ["completed", "failed"] if scenario == "failed_followup" else
            ["completed", "completed"] if scenario in {"investigate", "anomaly"} else ["completed"]
        )
        reviews = session.query(WorkflowTask).filter(
            WorkflowTask.workflow_id == body["workflow_id"], WorkflowTask.task_key.like("request:review:%"),
        ).order_by(WorkflowTask.task_key).all()
        if scenario != "review_timeout":
            assert len(reviews) == (2 if scenario in {"investigate", "anomaly", "failed_followup"} else 1)
            assert bool(reviews[0].result_summary["data"]["validated_action"]) == (
                scenario in {"investigate", "anomaly", "failed_followup"}
            )
        else:
            workflow = session.get(WorkflowExecution, body["workflow_id"])
            assert workflow.status == "partial"
            assert len(reviews) == 1
            assert reviews[0].result_summary["data"]["error_code"] == "provider_timeout"
            assert reviews[0].result_summary["data"]["validated_action"] is None
        record_property("review_trace", json.dumps({
            "scenario": scenario, "objective": payload["content"], "workflow_id": body["workflow_id"],
            "assistant_message_id": body["assistant_message"]["id"], "status": body["execution_status"],
            "engine_tasks": [{"id": str(task.id), "key": task.task_key, "status": task.status} for task in tasks],
            "review_tasks": [{"key": task.task_key, **task.result_summary["data"]} for task in reviews],
        }))
    if scenario == "finish":
        prior = client.post(endpoint, json={"content": "Explain the previous result", "request_id": "previous_overview"})
        assert prior.status_code == 200 and prior.json()["execution_status"] == "completed", prior.text
        assert prior.json()["structured_results"][0]["data"]["id"] == analysis.id
        assert prior.json()["workflow_id"] != body["workflow_id"]
        changed = client.post(endpoint, json={"content": "Compare regional performance", "request_id": "compare_regions"})
        assert changed.status_code == 200 and changed.json()["execution_status"] == "completed", changed.text
        assert changed.json()["structured_results"][0]["data"]["analysis_type"] == "bivariate"
        with sessions() as session:
            assert session.query(EDAAnalysis).filter_by(dataset_id=dataset_id, file_id=file_id).count() == 2
    if scenario == "review_timeout":
        independent = client.post(endpoint, json={
            "content": "Explain Python recursion",
            "request_id": "after_orchestrator_review_timeout",
        })
        assert independent.status_code == 200, independent.text
        assert independent.json()["execution_status"] == "completed"
        assert independent.json()["workflow_id"] != body["workflow_id"]
        assert router.complete.call_count == model_call_count
        everyday.assert_called_once()
        with sessions() as session:
            failed = session.get(WorkflowExecution, body["workflow_id"])
            assert failed.status == "partial"
            assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 4
            assert session.query(EDAAnalysis).filter_by(dataset_id=dataset_id, file_id=file_id).count() == 1


def test_central_dashboard_preserves_quota_save_and_replay(postgres_api, monkeypatch):
    from app.models import Project, Dataset, DatasetFile, Dashboard, DashboardGeneration
    from app.agent import dashboard_quota
    client, sessions, owner, other, conversation, calls = postgres_api
    monkeypatch.setattr(dashboard_quota, "SessionLocal", sessions)
    with sessions() as session:
        project = Project(name="Dashboard graph fixture", user_id=owner)
        session.add(project)
        session.flush()
        dataset = Dataset(name="Dashboard fixture", project_id=project.id, status="Ready")
        session.add(dataset)
        session.flush()
        session.add(DatasetFile(dataset_id=dataset.id, filename="fixture.csv", storage_key="fixture",
                                file_size_bytes=10, status="Ready", normalization_status="Ready"))
        record = session.get(Conversation, conversation)
        record.project_id, record.dataset_id = project.id, dataset.id
        session.commit()
    def dashboard(*args, **kwargs):
        return AgentOutcome("completed", "The fixture dashboard was created.", (),
            ({"tool": "automatic_dashboard", "status": "succeeded", "summary": "Fixture dashboard",
              "data": {"summary": "Fixture only, not analytics evidence.", "charts": [],
                       "visualization_planning": {"status": "validated"},
                       "dashboard_id": kwargs["dashboard_id"]}},), (), UsageMetadata())
    generate = Mock(side_effect=dashboard)
    monkeypatch.setattr("app.agent.automatic_dashboard.automatic_chat_dashboard", generate)
    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    payload = {"content": "Generate a dashboard for this dataset", "request_id": "dashboard_replay"}
    first = client.post(endpoint, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["execution_status"] == "completed"
    second = client.post(endpoint, json=payload)
    assert first.json() == second.json()
    workflow = first.json()["workflow_id"]
    recovered = client.post(f"/api/v1/chat/workflows/{workflow}/recover")
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["assistant_message"]["id"] == first.json()["assistant_message"]["id"]
    assert generate.call_count == 1
    calls.assert_not_called()
    with sessions() as session:
        assert session.get(Dashboard, workflow).owner_user_id == owner
        assert session.get(DashboardGeneration, workflow).status == "succeeded"
        assert session.query(Dashboard).filter_by(id=workflow).count() == 1
    progress = client.get(f"/api/v1/chat/conversations/{conversation}/requests/dashboard_replay/status")
    assert progress.json()["dashboard_id"] == workflow
    assert progress.json()["stage"] == "completed"
    change = {"content": "Use a different chart.", "request_id": "dashboard_revision",
              "dashboard_revision": {"dashboard_id": workflow, "expected_revision": 1}}
    modified = client.post(endpoint, json=change)
    assert modified.status_code == 200, modified.text
    result = modified.json()["structured_results"][0]["data"]
    assert (result["dashboard_id"], result["dashboard_revision"]) == (workflow, 2)
    assert client.post(endpoint, json=change).json() == modified.json()
    stale = client.post(endpoint, json={**change, "request_id": "dashboard_stale"})
    assert stale.status_code == 409
    assert stale.json()["detail"]["current_revision"] == 2
    with sessions() as session:
        assert session.get(Dashboard, workflow).definition["conversation_binding"]["revision"] == 2
        assert session.query(Dashboard).filter_by(owner_user_id=owner).count() == 1


def test_admitted_clarification_survives_failure_before_command_consumption(postgres_api, monkeypatch):
    from app.agent import request_admission as admission
    from app.agent.request_workflow import RequestWorkflowServices
    client, sessions, owner, other, conversation, calls = postgres_api
    monkeypatch.setattr("app.agent.everyday_chat.is_everyday_chat_request", lambda *args, **kwargs: False)
    reply = json.dumps({"decision": "clarify", "response": "Which measure and time period?", "clarification_questions": ["Which measure and time period?"]})
    complete = Mock(return_value=SimpleNamespace(response=SimpleNamespace(
        message=SimpleNamespace(content=reply, tool_calls=()), finish_reason="stop", telemetry=None)))
    router = SimpleNamespace(complete=complete, model_for=lambda role: "qwen3:8b")
    monkeypatch.setattr(RequestWorkflowServices, "router", property(lambda self: router))
    endpoint = f"/api/v1/chat/conversations/{conversation}/messages"
    original = client.post(endpoint, json={"content": "What is driving the change?", "request_id": "clarification_original"})
    assert original.status_code == 200, original.text
    workflow_id = original.json()["workflow_id"]
    assert original.json()["assistant_message"]["metadata"]["request_orchestration"]["stage"] == "waiting_for_clarification"
    invoke = admission._invoke
    def fail_before_resume(*args, **kwargs):
        if kwargs.get("continuation") is not None:
            raise RuntimeError("Injected process boundary before Command")
        return invoke(*args, **kwargs)
    monkeypatch.setattr(admission, "_invoke", fail_before_resume)
    with pytest.raises(RuntimeError, match="Injected process boundary"):
        client.post(endpoint, json={"content": "What is driving the change?", "request_id": "clarification_answer",
            "resume_workflow_id": workflow_id})
    monkeypatch.setattr(admission, "_invoke", invoke)
    recovered = client.post(f"/api/v1/chat/workflows/{workflow_id}/recover")
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["workflow_id"] == workflow_id
    assert recovered.json()["user_message"]["sequence"] == 3
    assert complete.call_count == 2
    again = client.post(f"/api/v1/chat/workflows/{workflow_id}/recover")
    assert again.status_code == 200, again.text
    assert again.json()["assistant_message"]["id"] == recovered.json()["assistant_message"]["id"]
    assert complete.call_count == 2
    with sessions() as session:
        assert session.query(WorkflowExecution).filter_by(conversation_id=conversation).count() == 1
        assert session.query(ConversationMessage).filter_by(conversation_id=conversation).count() == 4

def test_selected_source_is_immutable_across_switch_and_replay(postgres_api, monkeypatch):
    from app.agent import request_admission
    from app.agent.langgraph_orchestrator import workflow_checkpoint_config
    from app.models import Dataset, DatasetFile, Project

    client, sessions, owner, other, conversation_id, _ = postgres_api
    with sessions.begin() as session:
        project = Project(name="Source selection fixture", user_id=owner)
        session.add(project)
        session.flush()
        dataset = Dataset(name="Source selection fixture", project_id=project.id, status="Ready")
        session.add(dataset)
        session.flush()
        files = [
            DatasetFile(
                dataset_id=dataset.id, filename=f"{index}.csv", storage_key=f"source-{index}",
                file_size_bytes=8, status="Ready", normalization_status="Ready",
            )
            for index in range(2)
        ]
        session.add_all(files)
        session.flush()
        conversation = session.get(Conversation, conversation_id)
        conversation.project_id, conversation.dataset_id = project.id, dataset.id
        original, alternate = (file.id for file in files)
        sibling = Conversation(owner_user_id=owner, project_id=project.id, dataset_id=dataset.id, title="Sibling")
        session.add(sibling)
        session.flush()
        sibling_id = sibling.id

    endpoint = f"/api/v1/chat/conversations/{conversation_id}"
    assert client.get(endpoint + "/source").json()["status"] == "unselected"
    original_selection = client.put(endpoint + "/source", json={"file_id": original, "expected_version": 1})
    assert original_selection.status_code == 200, original_selection.text
    version = original_selection.json()["selected_file_version"]
    original_payload = {"content": "Hello", "request_id": "selected_original",
                        "file_id": original, "source_version": version}

    invoke = request_admission._invoke
    switched = False

    def switch_after_admission(*args, **kwargs):
        nonlocal switched
        if not switched:
            switched = True
            response = client.put(endpoint + "/source", json={"file_id": alternate, "expected_version": version})
            assert response.status_code == 200, response.text
        return invoke(*args, **kwargs)

    monkeypatch.setattr(request_admission, "_invoke", switch_after_admission)
    first = client.post(endpoint + "/messages", json=original_payload)
    assert first.status_code == 200, first.text
    workflow_id = first.json()["workflow_id"]
    replay = client.post(endpoint + "/messages", json=original_payload)
    assert replay.status_code == 200, replay.text
    assert replay.json()["assistant_message"]["id"] == first.json()["assistant_message"]["id"]
    assert client.post(endpoint + "/messages", json={**original_payload, "request_id": "stale_source"}).status_code == 409
    assert client.put(endpoint + "/source", json={"file_id": original, "expected_version": version}).status_code == 409
    restored = client.get(endpoint).json()
    assert (restored["selected_file_id"], restored["selected_file_version"]) == (alternate, version + 1)
    assert client.get(f"/api/v1/chat/conversations/{sibling_id}/source").json()["status"] == "unselected"

    second = client.post(endpoint + "/messages", json={**original_payload, "request_id": "selected_alternate",
                                                       "file_id": alternate, "source_version": version + 1})
    assert second.status_code == 200, second.text
    assert second.json()["workflow_id"] != workflow_id
    for execution_id, expected in ((workflow_id, original), (second.json()["workflow_id"], alternate)):
        with sessions() as session:
            assert session.get(WorkflowExecution, execution_id).source_scope["file_id"] == expected
        checkpoint = api.get_initialized_postgres_checkpoint_saver().get_tuple(workflow_checkpoint_config(execution_id))
        assert checkpoint.checkpoint["channel_values"]["file_id"] == expected

    main.app.dependency_overrides[current_user] = lambda: Principal(other)
    assert client.get(endpoint + "/source").status_code == 404
    assert client.put(endpoint + "/source", json={"file_id": original}).status_code == 404


def test_selected_source_migration_preserves_existing_rows_and_rolls_back(postgres_api):
    from importlib import import_module

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    migration = import_module("app.migrations.versions.a8b3c2d1e4f5_add_conversation_selected_file")
    _, sessions, *_ = postgres_api
    schema = f"migration_{uuid4().hex}"
    engine = sessions.kw["bind"]
    with engine.connect() as connection, connection.begin() as transaction:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        connection.execute(text("CREATE TABLE dataset_files (id integer PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE conversations (id integer PRIMARY KEY, title text NOT NULL)"))
        connection.execute(text("INSERT INTO dataset_files VALUES (42)"))
        connection.execute(text("INSERT INTO conversations VALUES (87, 'Existing conversation')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            assert connection.execute(text(
                "SELECT title, selected_file_id, selected_file_version FROM conversations"
            )).one() == ("Existing conversation", None, 1)
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(text("UPDATE conversations SET selected_file_id = 999 WHERE id = 87"))
            with connection.begin_nested() as update:
                connection.execute(text("UPDATE conversations SET selected_file_id = 42 WHERE id = 87"))
                update.rollback()
            assert connection.scalar(text("SELECT selected_file_id FROM conversations")) is None
            connection.execute(text("UPDATE conversations SET selected_file_id = 42 WHERE id = 87"))
            connection.execute(text("DELETE FROM dataset_files WHERE id = 42"))
            assert connection.scalar(text("SELECT selected_file_id FROM conversations")) is None
            migration.downgrade()
            assert connection.execute(text("SELECT * FROM conversations")).one() == (87, "Existing conversation")
        transaction.rollback()
