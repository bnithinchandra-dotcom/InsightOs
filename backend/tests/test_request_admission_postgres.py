"""PostgreSQL API persistence tests with model fixtures, not live inference proof."""
import hashlib
import os
import json
import queue
import threading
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


@pytest.fixture
def postgres_api(monkeypatch):
    dsn = os.getenv("INSIGHTOS_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("Set INSIGHTOS_TEST_POSTGRES_DSN for PostgreSQL request persistence tests.")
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


def test_central_dashboard_preserves_quota_save_and_replay(postgres_api, monkeypatch):
    from app.models import Project, Dataset, Dashboard, DashboardGeneration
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
        record = session.get(Conversation, conversation)
        record.project_id, record.dataset_id = project.id, dataset.id
        session.commit()
    def dashboard(*args, **kwargs):
        return AgentOutcome("completed", "The fixture dashboard was created.", (),
            ({"tool": "automatic_dashboard", "status": "succeeded", "summary": "Fixture dashboard",
              "data": {"summary": "Fixture only, not analytics evidence.", "charts": [], "dashboard_id": kwargs["dashboard_id"]}},), (), UsageMetadata())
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
