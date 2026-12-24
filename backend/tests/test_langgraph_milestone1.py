import asyncio

from types import SimpleNamespace

import pytest

from app.agent import checkpointer
from app.agent.checkpointer import CheckpointerInitializationError
from app.agent.langgraph_orchestrator import (
    SpecialistGraphServices,
    build_request_orchestration_graph,
    build_specialist_graph,
    workflow_checkpoint_config,
)


@pytest.fixture(autouse=True)
def reset_checkpointer():
    checkpointer._POSTGRES_CHECKPOINTER = None
    checkpointer._POSTGRES_POOL = None
    yield
    checkpointer.close_postgres_checkpoint_saver()


class FakePool:
    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.opened = False
        self.closed = False
        self.instances.append(self)

    def open(self, *, wait):
        assert wait is True
        self.opened = True

    def close(self):
        self.closed = True


class FakeSaver:
    setup_calls = 0
    fail_setup = False

    def __init__(self, pool):
        self.pool = pool

    def setup(self):
        type(self).setup_calls += 1
        if type(self).fail_setup:
            raise RuntimeError("database unavailable")


@pytest.fixture
def fake_checkpoint_dependencies(monkeypatch):
    FakePool.instances.clear()
    FakeSaver.setup_calls = 0
    FakeSaver.fail_setup = False
    monkeypatch.setattr(checkpointer, "_CHECKPOINTER_IMPORT_ERROR", None)
    monkeypatch.setattr(checkpointer, "ConnectionPool", FakePool)
    monkeypatch.setattr(checkpointer, "PostgresSaver", FakeSaver)
    monkeypatch.setattr(checkpointer, "dict_row", object())
    monkeypatch.setattr(checkpointer, "get_database_url", lambda: "postgresql+psycopg://user:pass@db/app")


def test_checkpointer_uses_reusable_pool_and_runs_setup_once(fake_checkpoint_dependencies):
    saver = checkpointer.initialize_postgres_checkpoint_saver(required=True)
    same_saver = checkpointer.get_postgres_checkpoint_saver(required=True)

    assert saver is same_saver
    assert saver.pool.opened
    assert saver.pool.kwargs["conninfo"] == "postgresql://user:pass@db/app"
    assert saver.pool.kwargs["kwargs"]["autocommit"] is True
    assert FakeSaver.setup_calls == 1

    checkpointer.close_postgres_checkpoint_saver()
    assert saver.pool.closed


def test_required_setup_failure_closes_pool_and_raises(fake_checkpoint_dependencies):
    FakeSaver.fail_setup = True

    with pytest.raises(CheckpointerInitializationError, match="initialization failed"):
        checkpointer.initialize_postgres_checkpoint_saver(required=True)

    assert FakePool.instances[0].closed
    assert checkpointer._POSTGRES_CHECKPOINTER is None


def test_production_setup_failure_is_not_silently_disabled(
    fake_checkpoint_dependencies,
    monkeypatch,
):
    FakeSaver.fail_setup = True
    monkeypatch.delenv("INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED", raising=False)
    monkeypatch.setenv("INSIGHTOS_ENV", "production")

    with pytest.raises(CheckpointerInitializationError, match="initialization failed"):
        checkpointer.initialize_postgres_checkpoint_saver()

    assert FakePool.instances[0].closed


def test_nonproduction_setup_failure_is_explicitly_disabled(
    fake_checkpoint_dependencies,
    caplog,
):
    FakeSaver.fail_setup = True

    assert checkpointer.initialize_postgres_checkpoint_saver(required=False) is None

    assert FakePool.instances[0].closed
    assert "Checkpointing is disabled because it is not required." in caplog.text


def test_production_requires_checkpointing_by_default(monkeypatch):
    monkeypatch.delenv("INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED", raising=False)
    monkeypatch.setenv("INSIGHTOS_ENV", "production")

    with pytest.raises(CheckpointerInitializationError, match="required"):
        build_specialist_graph(
            services=SpecialistGraphServices(
                router=object(),
                registry=object(),
                workflow_scheduler=lambda *args, **kwargs: None,
                request_context={},
            )
        )


def test_request_graph_compiles_and_returns_safe_non_success_result():
    graph = build_request_orchestration_graph()
    result = graph.invoke(
        {"workflow_id": "workflow-1", "user_request": "analyze data", "operation_type": "analytics"}
    )

    assert result["execution_status"] == "blocked"
    assert result["error_code"] == "specialist_graph_not_configured"
    assert result["final_response"]["status"] == "blocked"


def test_request_graph_rejects_empty_requests():
    result = build_request_orchestration_graph().invoke({"user_request": "  "})

    assert result["execution_status"] == "blocked"
    assert result["error_code"] == "missing_user_request"


def test_request_graph_routes_everyday_chat_without_entering_data_workflow():
    calls = []

    graph = build_request_orchestration_graph(
        route_classifier=lambda *_args, **_kwargs: True,
        everyday_chat_executor=lambda state: (
            calls.append(("everyday_chat", state["user_request"]))
            or SimpleNamespace(status="completed", error_code=None)
        ),
        data_intelligence_executor=lambda _state: calls.append(("data", None)),
    )
    result = graph.invoke(
        {"user_request": "Explain a Python dictionary.", "everyday_enabled": True}
    )

    assert result["route"] == "everyday_chat"
    assert result["execution_status"] == "completed"
    assert calls == [("everyday_chat", "Explain a Python dictionary.")]


def test_request_graph_routes_data_intelligence_to_existing_executor():
    calls = []

    graph = build_request_orchestration_graph(
        route_classifier=lambda *_args, **_kwargs: False,
        everyday_chat_executor=lambda _state: calls.append("everyday_chat"),
        data_intelligence_executor=lambda state: (
            calls.append(("data", state["user_request"]))
            or SimpleNamespace(status="completed", error_code=None)
        ),
    )
    result = graph.invoke(
        {
            "user_request": "Find missing values in the dataset.",
            "everyday_enabled": True,
        }
    )

    assert result["route"] == "data_intelligence"
    assert result["execution_status"] == "completed"
    assert calls == [("data", "Find missing values in the dataset.")]


def test_request_graph_propagates_checkpoint_identity_to_specialist_graph():
    invocations = []

    class SpecialistGraph:
        def invoke(self, state, *, config):
            invocations.append(config)
            return {"execution_status": "completed"}

    result = build_request_orchestration_graph(
        specialist_graph=SpecialistGraph()
    ).invoke(
        {"user_request": "analyze data"},
        config={"configurable": {"thread_id": "workflow-" + "a" * 32}},
    )

    assert result["execution_status"] == "completed"
    assert invocations[0]["configurable"]["thread_id"] == "workflow-" + "a" * 32
    assert invocations[0]["configurable"]["checkpoint_ns"] == "specialist_graph"


def test_workflow_id_is_used_as_checkpoint_thread_id():
    assert workflow_checkpoint_config("workflow-123") == {
        "configurable": {"thread_id": "workflow-123"}
    }

    with pytest.raises(ValueError, match="workflow_id"):
        workflow_checkpoint_config("")


def test_fastapi_lifespan_uses_and_closes_the_single_saver(monkeypatch):
    from app import main

    saver = object()
    calls = []
    monkeypatch.setattr(
        main,
        "initialize_postgres_checkpoint_saver",
        lambda: calls.append("initialize") or saver,
    )
    monkeypatch.setattr(
        main,
        "close_postgres_checkpoint_saver",
        lambda: calls.append("close"),
    )

    async def exercise_lifespan():
        async with main.lifespan(main.app):
            assert main.app.state.langgraph_checkpointer is saver

    asyncio.run(exercise_lifespan())
    assert calls == ["initialize", "close"]


def test_fastapi_startup_propagates_required_checkpoint_failure(monkeypatch):
    from app import main

    def fail_initialization():
        raise CheckpointerInitializationError("required checkpointing failed")

    monkeypatch.setattr(main, "initialize_postgres_checkpoint_saver", fail_initialization)

    async def exercise_lifespan():
        async with main.lifespan(main.app):
            pytest.fail("Lifespan should not start without required checkpointing.")

    with pytest.raises(CheckpointerInitializationError, match="required checkpointing failed"):
        asyncio.run(exercise_lifespan())
