"""Deterministic request budget tests; these do not exercise a live provider."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent import workflow_deadline as budget
from app.agent.contracts import AgentOutcome, ModelRequest, ModelResponse, ProviderError, ProviderMessage, UsageMetadata
from app.agent.model_router import AgentModelRouter
from app.agent import request_admission as admission
from app.agent.request_admission import _deadline, REQUEST_WORKFLOW_DEADLINE_SECONDS
from tests.test_agent_model_router import _settings


def _request():
    return ModelRequest(model="qwen3:8b", messages=(ProviderMessage(role="user", content="test"),),
        tools=(), max_output_tokens=32)


def test_provider_finishes_within_shared_deadline(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(budget, "monotonic", lambda: clock[0])
    provider = Mock()
    def complete(request):
        assert 0 < request.timeout_seconds <= 5
        clock[0] += 3
        return ModelResponse(message=ProviderMessage(role="assistant", content="done"), finish_reason="stop")
    provider.complete.side_effect = complete
    router = AgentModelRouter(settings=_settings(), provider=provider)
    with budget.active_deadline(5):
        assert router.complete("orchestrator", _request()).response.message.content == "done"


def test_provider_finishing_after_shared_deadline_cannot_report_success(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(budget, "monotonic", lambda: clock[0])
    provider = Mock()
    def complete(request):
        clock[0] += 6
        return ModelResponse(message=ProviderMessage(role="assistant", content="late"), finish_reason="stop")
    provider.complete.side_effect = complete
    router = AgentModelRouter(settings=_settings(), provider=provider)
    with budget.active_deadline(5), pytest.raises(ProviderError) as error:
        router.complete("orchestrator", _request())
    assert error.value.code == "workflow_deadline_exceeded"


def test_expired_budget_rejects_operation_before_provider_dispatch(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(budget, "monotonic", lambda: clock[0])
    provider = Mock()
    router = AgentModelRouter(settings=_settings(), provider=provider)
    with budget.active_deadline(5):
        clock[0] = 105.0
        with pytest.raises(ProviderError) as error:
            router.complete("orchestrator", _request())
    assert error.value.code == "workflow_deadline_exceeded"
    provider.complete.assert_not_called()


def test_persisted_deadline_is_stable_on_resume_and_recovery():
    started = datetime(2026, 12, 18, 0, 0, 0)
    workflow = SimpleNamespace(started_at=started, source_scope={})
    session = SimpleNamespace(commit=Mock())
    first = _deadline(session, workflow)
    assert first == started.replace(tzinfo=timezone.utc) + timedelta(seconds=REQUEST_WORKFLOW_DEADLINE_SECONDS)
    assert _deadline(session, workflow) == first
    assert session.commit.call_count == 1


def test_expired_persisted_deadline_does_not_reset():
    workflow = SimpleNamespace(started_at=datetime(2026, 12, 18, 0, 0, 0),
        source_scope={"workflow_deadline_utc": "2026-12-18T00:20:00+00:00"})
    session = SimpleNamespace(commit=Mock())
    assert _deadline(session, workflow) < datetime(2026, 12, 18, 1, 0, tzinfo=timezone.utc)
    session.commit.assert_not_called()


def test_expired_recovery_does_not_invoke_graph(monkeypatch):
    deadline = datetime(2026, 12, 18, 0, 20, tzinfo=timezone.utc)
    workflow = SimpleNamespace(source_scope={"workflow_deadline_utc": deadline.isoformat()})
    session = SimpleNamespace(get=lambda *_: workflow)
    class Sessions:
        def __call__(self):
            class Context:
                def __enter__(self): return session
                def __exit__(self, *_): return False
            return Context()
    finish = Mock(return_value="expired")
    monkeypatch.setattr(admission, "_db_now", lambda _: deadline + timedelta(seconds=1))
    monkeypatch.setattr(admission, "_finish", finish)
    monkeypatch.setattr(admission, "_services", Mock(side_effect=AssertionError("graph must not start")))
    assert admission._invoke(Sessions(), SimpleNamespace(id=1), "a" * 32, "key", None) == "expired"
    assert finish.call_args.args[-1]["error_code"] == "workflow_deadline_exceeded"


def test_expiry_before_final_persistence_replaces_success(monkeypatch):
    deadline = datetime(2026, 12, 18, 0, 20, tzinfo=timezone.utc)
    workflow = SimpleNamespace(id="a" * 32, conversation_id=1, source_scope={
        "workflow_deadline_utc": deadline.isoformat(),
        "submissions": {"key": {"user_message_id": 1}},
    }, status="running", error_code=None, final_response=None)
    conversation = SimpleNamespace(id=1, status="Processing", processing_token="key")
    user = SimpleNamespace(id=1)
    added = []
    class Query:
        def __init__(self, model): self.model = model
        def filter_by(self, **_): return self
        def with_for_update(self): return self
        def one(self): return workflow
        def one_or_none(self):
            return workflow if self.model is admission.WorkflowExecution else None
        def scalar(self): return 0
    class Session:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def query(self, model): return Query(model)
        def get(self, model, _): return user if model is admission.ConversationMessage else workflow
        def add(self, value): added.append(value)
        def flush(self): pass
        def commit(self): pass
    session = Session()
    monkeypatch.setattr(admission, "_db_now", lambda _: deadline + timedelta(seconds=1))
    monkeypatch.setattr(admission, "_owned", lambda *_: conversation)
    monkeypatch.setattr(admission, "_response", lambda *args: (workflow.status, workflow.final_response))
    services = SimpleNamespace(outcome=lambda _: AgentOutcome("completed", "Late success", (), (), (), UsageMetadata()))
    result = admission._finish(lambda: session, SimpleNamespace(id=1), workflow.id, "key", services,
        {"stage": "completed", "execution_status": "completed", "response_reference": "stored", "category": "data_intelligence"})
    assert result[0] == "failed"
    assert workflow.error_code == "workflow_deadline_exceeded"
    assert "Late success" not in result[1]
    assert added[0].content == workflow.final_response
