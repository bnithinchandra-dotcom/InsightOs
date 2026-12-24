import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tests.auth_support import authenticate_as, authenticated_client
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.agent import account_budget
from app.agent import api as chat_api
from app.agent import dashboard_quota
from app.agent.config import AgentSettings, EverydayChatSettings
from app.agent.contracts import (
    AgentOutcome,
    ModelIdentity,
    ModelResponse,
    ProviderCapabilities,
    ProviderError,
    ProviderHealth,
    ProviderMessage,
    ToolCall,
    ToolResult,
    UsageMetadata,
)
from app.agent.specialist_agents import DataIntelligenceResult
from app.agent import runtime as agent_runtime
from app.database import Base
from app.migrations.versions import (
    da7304d9fe22_add_conversations as conversation_migration,
)
from app.models import (
    Conversation,
    ConversationMessage,
    Dataset,
    DatasetFile,
    Dashboard,
    Project,
    User,
    WorkflowExecution,
    WorkflowTask,
)
from tests.test_agent_orchestrator import FakeRegistry, build_handoff
from alembic.migration import MigrationContext
from alembic.operations import Operations


class ConversationApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        event.listen(self.engine, "connect", enable_foreign_keys)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
        with self.session_factory() as session:
            user = User(email="assistant-test@example.invalid")
            session.add(user)
            session.flush()
            project = Project(name="Assistant fixture", user_id=user.id)
            other_project = Project(name="Other assistant fixture", user_id=user.id)
            session.add(project)
            session.add(other_project)
            session.flush()
            dataset = Dataset(
                name="Assistant dataset",
                project_id=project.id,
                status="Ready",
            )
            session.add(dataset)
            session.commit()
            self.project_id = project.id
            self.user_id = user.id
            self.other_project_id = other_project.id
            self.dataset_id = dataset.id

        self.session_patch = patch.object(chat_api, "SessionLocal", self.session_factory)
        self.session_patch.start()
        main_session = patch.object(main, "SessionLocal", self.session_factory)
        main_session.start()
        self.addCleanup(main_session.stop)
        budget_session = patch.object(account_budget, "SessionLocal", self.session_factory)
        budget_session.start()
        self.addCleanup(budget_session.stop)
        quota_session = patch.object(
            dashboard_quota,
            "SessionLocal",
            self.session_factory,
        )
        quota_session.start()
        self.addCleanup(quota_session.stop)
        self.client = authenticated_client(self, main.app)

    def tearDown(self):
        self.session_patch.stop()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _create_conversation(self, payload=None):
        response = self.client.post(
            "/api/v1/chat/conversations",
            json=payload or {},
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_conversation_source_selection_is_persisted_and_authorized(self):
        with self.session_factory() as session:
            original = DatasetFile(
                dataset_id=self.dataset_id,
                filename="original.csv",
                storage_key="raw/original.csv",
                file_size_bytes=100,
                status="Ready",
                normalization_status="Ready",
                idempotency_key="original-source",
            )
            derived = DatasetFile(
                dataset_id=self.dataset_id,
                filename="cleaned.parquet",
                storage_key="derived/cleaned.parquet",
                file_size_bytes=90,
                status="Ready",
                normalization_status="Ready",
                idempotency_key="derived-source",
            )
            session.add_all([original, derived])
            session.commit()
            original_id, derived_id = original.id, derived.id

        conversation = self._create_conversation({
            "project_id": self.project_id,
            "dataset_id": self.dataset_id,
            "file_id": original_id,
        })
        self.assertEqual(conversation["selected_file_id"], original_id)
        self.assertEqual(conversation["selected_file_version"], 2)

        updated = self.client.put(
            f"/api/v1/chat/conversations/{conversation['id']}/source",
            json={"file_id": derived_id, "expected_version": 2},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["selected_file_id"], derived_id)
        self.assertEqual(updated.json()["selected_file_version"], 3)

        restored = self.client.get(
            f"/api/v1/chat/conversations/{conversation['id']}",
        )
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertEqual(restored.json()["selected_file_id"], derived_id)

        endpoint = f"/api/v1/chat/conversations/{conversation['id']}/source"
        self.assertEqual(self.client.put(endpoint, json={"file_id": 99999}).status_code, 404)
        with self.session_factory.begin() as session:
            session.get(DatasetFile, derived_id).normalization_status = "Failed"
        unavailable = self.client.get(endpoint)
        self.assertEqual(unavailable.json()["status"], "unavailable")
        self.assertIsNone(unavailable.json()["selected_file_id"])
        self.assertEqual(self.client.put(endpoint, json={"file_id": derived_id}).status_code, 409)
        self.assertEqual(self.client.get(f"/api/v1/chat/conversations/{conversation['id']}").json()["selected_file_id"], None)

    def test_conversation_source_rejects_wrong_dataset_file(self):
        with self.session_factory() as session:
            other_dataset = Dataset(
                name="Other dataset",
                project_id=self.project_id,
                status="Ready",
            )
            session.add(other_dataset)
            session.flush()
            other_file = DatasetFile(
                dataset_id=other_dataset.id,
                filename="other.csv",
                storage_key="raw/other.csv",
                file_size_bytes=100,
                status="Ready",
                normalization_status="Ready",
                idempotency_key="other-source",
            )
            session.add(other_file)
            session.commit()
            other_file_id = other_file.id

        conversation = self._create_conversation({
            "project_id": self.project_id,
            "dataset_id": self.dataset_id,
        })
        response = self.client.put(
            f"/api/v1/chat/conversations/{conversation['id']}/source",
            json={"file_id": other_file_id},
        )
        self.assertIn(response.status_code, {404, 409})

    def test_initial_greeting_persists_without_provider_or_dataset_execution(self):
        for prompt, expected in (
            ("Hi", "Hi! How can I help?"),
            ("Hello!", "Hi! How can I help?"),
            ("How are you?", "I'm ready to help. What would you like to work on?"),
            ("¡Hola!", "¡Hola! ¿En qué puedo ayudarte?"),
        ):
            with (
                self.subTest(prompt=prompt),
                patch.object(chat_api, "execute_agent_request", side_effect=AssertionError("model called")),
                patch.object(chat_api, "clean_chat_dataset", side_effect=AssertionError("dataset inspected")),
                patch.object(chat_api, "automatic_chat_dashboard", side_effect=AssertionError("dashboard called")),
                patch.object(chat_api, "get_initialized_postgres_checkpoint_saver",
                             side_effect=AssertionError("checkpointer acquired")),
            ):
                conversation = self._create_conversation({"dataset_id": self.dataset_id})
                response = self.client.post(
                    f"/api/v1/chat/conversations/{conversation['id']}/messages", json={"content": prompt},
                )
                self.assertEqual(response.status_code, 200, response.text)
                turn = response.json()
                self.assertEqual(turn["assistant_message"]["content"], expected)
                self.assertEqual(turn["assistant_message"]["metadata"]["usage"], {"input_tokens": 0, "output_tokens": 0})
                self.assertEqual(turn["assistant_message"]["metadata"]["model_telemetry"], [])
                self.assertNotIn("execute;", response.headers["Server-Timing"])
                self.assertEqual(turn["conversation"]["status"], "Active")
                with self.session_factory() as session:
                    workflow = session.get(WorkflowExecution, turn["workflow_id"])
                    self.assertEqual((workflow.owner_user_id, workflow.status, workflow.tasks),
                                     (self.user_id, "completed", []))
                    messages = session.query(ConversationMessage).filter_by(
                        conversation_id=conversation["id"],
                    ).order_by(ConversationMessage.sequence).all()
                    self.assertEqual([(message.sequence, message.content) for message in messages],
                                     [(1, prompt), (2, expected)])

    def test_request_id_replays_persisted_response_without_reexecution(self):
        conversation = self._create_conversation()
        outcome = AgentOutcome("completed", "Verified reply", (), (), (), UsageMetadata())
        endpoint = f"/api/v1/chat/conversations/{conversation['id']}/messages"
        payload = {"content": "Explain recursion", "request_id": "submission_12345"}
        with patch.object(chat_api, "execute_agent_request", return_value=outcome) as execute:
            first = self.client.post(endpoint, json=payload)
            replay = self.client.post(endpoint, json=payload)
            conflict = self.client.post(endpoint, json={**payload, "content": "Different request"})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(first.json(), replay.json())
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(conflict.status_code, 409)
        with self.session_factory() as session:
            self.assertEqual(session.query(ConversationMessage).count(), 2)
            self.assertEqual(session.query(WorkflowExecution).count(), 1)

    def test_request_id_replay_checks_conversation_ownership(self):
        conversation = self._create_conversation()
        outcome = AgentOutcome("completed", "Private reply", (), (), (), UsageMetadata())
        endpoint = f"/api/v1/chat/conversations/{conversation['id']}/messages"
        payload = {"content": "Explain recursion", "request_id": "submission_private"}
        with patch.object(chat_api, "execute_agent_request", return_value=outcome):
            self.assertEqual(self.client.post(endpoint, json=payload).status_code, 200)
        with self.session_factory() as session:
            other = User(email="replay-other@example.invalid")
            session.add(other)
            session.commit()
            other_id = other.id
        with authenticate_as(main.app, SimpleNamespace(id=other_id)):
            self.assertEqual(self.client.post(endpoint, json=payload).status_code, 404)

    def test_everyday_chat_uses_existing_conversation_flow_with_uploaded_dataset(self):
        conversation = self._create_conversation({"dataset_id": self.dataset_id})
        everyday_settings = EverydayChatSettings(
            enabled=True,
            provider="ollama",
            base_url="http://127.0.0.1:11434",
            model="qwen3:1.7b",
            timeout_seconds=30,
            max_output_tokens=512,
            context_tokens=8192,
            keep_alive_seconds=180,
        )
        responses = [
            AgentOutcome("completed", "Hello from everyday chat.", (), (), (), UsageMetadata()),
            AgentOutcome("completed", "Recursion is a function calling itself.", (), (), (), UsageMetadata()),
        ]
        with (
            patch.object(chat_api, "get_everyday_chat_settings", return_value=everyday_settings),
            patch.object(chat_api, "execute_everyday_chat", side_effect=responses) as everyday_chat,
            patch.object(chat_api, "execute_agent_request", side_effect=AssertionError("analytics model called")),
            patch.object(chat_api, "clean_chat_dataset", side_effect=AssertionError("dataset tool called")),
            patch.object(chat_api, "automatic_chat_dashboard", side_effect=AssertionError("dashboard tool called")),
        ):
            greeting = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Hello!"},
            )
            general = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Explain recursion in Python."},
            )

        self.assertEqual(greeting.status_code, 200, greeting.text)
        self.assertEqual(general.status_code, 200, general.text)
        self.assertEqual(everyday_chat.call_count, 2)
        self.assertEqual(
            everyday_chat.call_args.kwargs["history"][-1]["content"],
            responses[0].assistant_text,
        )
        self.assertEqual(everyday_chat.call_args.kwargs["account_owner_id"], self.user_id)
        self.assertEqual(general.json()["assistant_message"]["content"], responses[1].assistant_text)

    def test_dataset_request_stays_on_langgraph_when_everyday_chat_is_enabled(self):
        conversation = self._create_conversation({"dataset_id": self.dataset_id})
        everyday_settings = EverydayChatSettings(
            enabled=True,
            provider="ollama",
            base_url="http://127.0.0.1:11434",
            model="qwen3:1.7b",
            timeout_seconds=30,
            max_output_tokens=512,
            context_tokens=8192,
            keep_alive_seconds=180,
        )
        with (
            patch.object(chat_api, "get_everyday_chat_settings", return_value=everyday_settings),
            patch.object(
                chat_api,
                "execute_agent_request",
                return_value=AgentOutcome("blocked", "Select a file first.", (), (), (), UsageMetadata()),
            ) as analytics,
            patch.object(chat_api, "execute_everyday_chat", side_effect=AssertionError("chat model called")),
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Find missing values."},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(analytics.call_args.kwargs["context"]["dataset_id"], self.dataset_id)

    def test_greeting_with_an_analytical_question_uses_the_normal_route(self):
        prompts = (
            "Hey, how many missing values are there?",
            (
                "Hello InsightOS! I'm ready to analyze my student dataset today. "
                "How many missing values are there?"
            ),
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                conversation = self._create_conversation({"dataset_id": self.dataset_id})
                outcome = AgentOutcome("completed", "Analysis result", (), (), (), UsageMetadata())
                with patch.object(
                    chat_api,
                    "execute_agent_request",
                    return_value=outcome,
                ) as execute:
                    response = self.client.post(
                        f"/api/v1/chat/conversations/{conversation['id']}/messages",
                        json={"content": prompt},
                    )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(execute.call_args.kwargs["user_message"], prompt)
                self.assertEqual(
                    execute.call_args.kwargs["context"]["dataset_id"],
                    self.dataset_id,
                )
                self.assertIn("execute;", response.headers["Server-Timing"])

    def test_acceptance_dataset_ready_greeting_uses_fast_path(self):
        prompts = (
            "Hello InsightOS! I'm ready to analyze my student dataset today.",
            "hello   insightos,   I'M ready to analyze my student dataset today!!!",
            "  HELLO, InsightOS! I am ready to analyze my student dataset today?  ",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                conversation = self._create_conversation({"dataset_id": self.dataset_id})
                with (
                    patch.object(
                        chat_api,
                        "execute_agent_request",
                        side_effect=AssertionError("agent orchestration invoked"),
                    ) as execute_agent,
                    patch.object(
                        agent_runtime,
                        "execute_orchestrated_inspection",
                        side_effect=AssertionError("dataset inspection invoked"),
                    ) as inspect_dataset,
                    patch.object(
                        agent_runtime,
                        "ToolRegistry",
                        side_effect=AssertionError("analytics tool registry invoked"),
                    ) as tool_registry,
                    patch.object(
                        agent_runtime,
                        "create_provider",
                        side_effect=AssertionError("model provider invoked"),
                    ) as create_provider,
                    patch.object(
                        agent_runtime,
                        "AgentModelRouter",
                        side_effect=AssertionError("model router invoked"),
                    ) as model_router,
                    patch.object(
                        chat_api,
                        "_workflow_tool_scheduler",
                        side_effect=AssertionError("analytics execution invoked"),
                    ) as scheduler,
                    patch.object(
                        chat_api,
                        "clean_chat_dataset",
                        side_effect=AssertionError("cleaning invoked"),
                    ) as cleaning,
                    patch.object(
                        chat_api,
                        "automatic_chat_dashboard",
                        side_effect=AssertionError("dashboard generation invoked"),
                    ) as dashboard,
                    patch.object(
                        chat_api,
                        "get_initialized_postgres_checkpoint_saver",
                        side_effect=AssertionError("checkpoint saver invoked"),
                    ) as checkpointer,
                ):
                    response = self.client.post(
                        f"/api/v1/chat/conversations/{conversation['id']}/messages",
                        json={"content": prompt},
                    )

                self.assertEqual(response.status_code, 200, response.text)
                turn = response.json()
                self.assertEqual(turn["execution_status"], "completed")
                self.assertEqual(
                    turn["assistant_message"]["content"],
                    "Hi! How can I help?",
                )
                self.assertIsNone(turn["error_code"])
                self.assertNotIn("execute;", response.headers["Server-Timing"])
                self.assertEqual(turn["conversation"]["status"], "Active")
                for dependency in (
                    execute_agent,
                    inspect_dataset,
                    tool_registry,
                    create_provider,
                    model_router,
                    scheduler,
                    cleaning,
                    dashboard,
                    checkpointer,
                ):
                    dependency.assert_not_called()

                with self.session_factory() as session:
                    workflow = session.get(WorkflowExecution, turn["workflow_id"])
                    self.assertEqual(
                        (workflow.owner_user_id, workflow.status, workflow.tasks),
                        (self.user_id, "completed", []),
                    )
                    messages = (
                        session.query(ConversationMessage)
                        .filter_by(conversation_id=conversation["id"])
                        .order_by(ConversationMessage.sequence)
                        .all()
                    )
                    self.assertEqual(
                        [
                            (message.sequence, message.role, message.content)
                            for message in messages
                        ],
                        [
                            (1, "user", prompt.strip()),
                            (2, "assistant", "Hi! How can I help?"),
                        ],
                    )

    def test_automatic_dashboard_generation_enforces_successful_weekly_quota(self):
        with self.session_factory.begin() as session:
            session.add(Dashboard(
                id="0" * 32,
                owner_user_id=self.user_id,
                title="Existing dashboard",
                description=None,
                definition={"automatic_snapshot": {"summary": "Keep me."}},
            ))
        failed = AgentOutcome(
            status="failed",
            assistant_text="Dashboard generation failed.",
            activities=(),
            structured_results=(),
            warnings=(),
            usage=UsageMetadata(input_tokens=0, output_tokens=0),
            error_code="dashboard_source_unavailable",
        )
        generated = AgentOutcome(
            status="completed",
            assistant_text="Dashboard created.",
            activities=(),
            structured_results=({
                "tool": "automatic_dashboard",
                "status": "succeeded",
                "summary": "Test dashboard",
                "data": {
                    "summary": "Fixture report.",
                    "metrics": [],
                    "charts": [],
                    "provenance": {},
                },
            },),
            warnings=(),
            usage=UsageMetadata(input_tokens=0, output_tokens=0),
        )

        with (
            patch.object(chat_api, "clean_chat_dataset", return_value=None),
            patch.object(chat_api, "automatic_chat_dashboard", return_value=failed) as generate,
        ):
            failed_conversation = self._create_conversation({"dataset_id": self.dataset_id})
            failed_response = self.client.post(
                f"/api/v1/chat/conversations/{failed_conversation['id']}/messages",
                json={"content": "Create a dashboard"},
            )
            self.assertEqual(failed_response.status_code, 200, failed_response.text)
            self.assertEqual(
                self.client.get("/api/v1/dashboards/quota").json()["remaining"],
                5,
            )

            generate.return_value = generated
            generated_dashboard_ids = []
            for index in range(5):
                conversation = self._create_conversation({"dataset_id": self.dataset_id})
                response = self.client.post(
                    f"/api/v1/chat/conversations/{conversation['id']}/messages",
                    json={"content": f"Create dashboard {index + 1}"},
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["execution_status"], "completed")
                generated_dashboard_ids.append(response.json()["workflow_id"])

            sixth_conversation = self._create_conversation({"dataset_id": self.dataset_id})
            sixth = self.client.post(
                f"/api/v1/chat/conversations/{sixth_conversation['id']}/messages",
                json={"content": "Create another dashboard"},
            )

        self.assertEqual(sixth.status_code, 200, sixth.text)
        self.assertEqual(sixth.json()["execution_status"], "blocked")
        self.assertEqual(sixth.json()["error_code"], "dashboard_generation_quota_exceeded")
        self.assertIn("next slot opens", sixth.json()["assistant_message"]["content"])
        self.assertEqual(generate.call_count, 6)
        with self.session_factory() as session:
            self.assertEqual(session.query(Dashboard).count(), 6)
            self.assertEqual(session.get(Dashboard, "0" * 32).title, "Existing dashboard")
        self.assertEqual(self.client.get("/api/v1/dashboards/quota").json()["used"], 5)

        renamed = self.client.patch(
            "/api/v1/dashboards/" + ("0" * 32) + "/presentation",
            json={"title": "Still available"},
        )
        self.assertEqual(renamed.status_code, 200, renamed.text)
        deleted = self.client.delete(
            f"/api/v1/dashboards/{generated_dashboard_ids[0]}"
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(len(self.client.get("/api/v1/dashboards").json()), 5)
        after_deletion_conversation = self._create_conversation({"dataset_id": self.dataset_id})
        after_deletion = self.client.post(
            f"/api/v1/chat/conversations/{after_deletion_conversation['id']}/messages",
            json={"content": "Create a replacement dashboard"},
        )
        self.assertEqual(after_deletion.status_code, 200, after_deletion.text)
        self.assertEqual(
            after_deletion.json()["error_code"],
            "dashboard_generation_quota_exceeded",
        )
        self.assertEqual(
            self.client.get("/api/v1/dashboards/quota").json()["used"],
            5,
        )

    def test_superseded_dashboard_generation_releases_its_reservation(self):
        generated = AgentOutcome(
            status="completed",
            assistant_text="Dashboard created.",
            activities=(),
            structured_results=({
                "tool": "automatic_dashboard",
                "status": "succeeded",
                "summary": "Test dashboard",
                "data": {"summary": "Fixture report.", "metrics": [], "charts": [], "provenance": {}},
            },),
            warnings=(),
            usage=UsageMetadata(input_tokens=0, output_tokens=0),
        )

        def supersede_request(*_args, **_kwargs):
            with self.session_factory.begin() as session:
                conversation = (
                    session.query(Conversation)
                    .filter(
                        Conversation.owner_user_id == self.user_id,
                        Conversation.status == "Processing",
                    )
                    .one()
                )
                conversation.processing_token = "f" * 32
            return generated

        conversation = self._create_conversation({"dataset_id": self.dataset_id})
        with (
            patch.object(chat_api, "clean_chat_dataset", return_value=None),
            patch.object(chat_api, "automatic_chat_dashboard", side_effect=supersede_request),
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Create a dashboard"},
            )

        self.assertEqual(response.status_code, 409)
        quota = self.client.get("/api/v1/dashboards/quota")
        self.assertEqual(quota.status_code, 200, quota.text)
        self.assertEqual(quota.json()["remaining"], 5)
        self.assertEqual(quota.json()["reserved"], 0)
        with self.session_factory() as session:
            self.assertEqual(session.query(Dashboard).count(), 0)

    def test_chat_automatically_saves_a_fee_dashboard_without_calling_the_model(self):
        import pyarrow as pa
        from app.models import Dashboard
        from app.multi_dataset_analytics import AnalyticsSource

        with self.session_factory.begin() as session:
            file = DatasetFile(dataset_id=self.dataset_id, filename="payments.csv", storage_key="test-source",
                               file_size_bytes=50, status="Ready")
            session.add(file)
            session.flush()
            file_id = file.id
        source = AnalyticsSource("selected", self.dataset_id, file_id, 0, pa.table({
            "price": ["20.50", "30", "100", "2"],
            "state": ["North", "North", "South", "South"],
            "payment_status": ["captured", "captured", "failed", "refunded"],
            "course_name": ["A", "B", "A", "B"],
            "payment_date": ["23-01-2026", "05-02-2026", "07-02-2026", "08-02-2026"],
            "email": ["private@example.invalid"] * 4,
        }), "a" * 64, "b" * 64)
        conversation = self._create_conversation({"dataset_id": self.dataset_id})
        with patch.object(main, "_load_multi_dataset_sources", return_value=[source]) as loader, patch.object(
            chat_api, "execute_agent_request", side_effect=AssertionError("Dashboard invoked a model"),
        ):
            response = self.client.post(f"/api/v1/chat/conversations/{conversation['id']}/messages",
                                        json={"content": "Build a dashboard based on total fee paid at different states"})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["execution_status"], "completed")
        snapshot = result["structured_results"][0]["data"]
        self.assertEqual(snapshot["metrics"][0]["value"], 50.5)
        self.assertEqual(snapshot["charts"][0]["data"]["labels"], ["North"])
        self.assertEqual(snapshot["charts"][1]["data"]["labels"], ["2026-01", "2026-02"])
        self.assertEqual(snapshot["charts"][0]["chart_type"], "horizontal_bar")
        self.assertEqual(snapshot["charts"][1]["chart_type"], "combo")
        self.assertEqual(snapshot["charts"][2]["chart_type"], "horizontal_bar")
        self.assertEqual(snapshot["charts"][3]["chart_type"], "donut")
        latest_month = next(metric for metric in snapshot["metrics"] if metric["label"] == "Latest month recorded paid fees")
        self.assertEqual(latest_month["value"], 30.0)
        self.assertEqual(latest_month["sparkline"], [20.5, 30.0])
        self.assertAlmostEqual(latest_month["comparison_percent"], 46.3414634146)
        self.assertEqual(latest_month["comparison_label"], "vs previous month")
        self.assertNotIn("private@example.invalid", response.text)
        self.assertEqual(loader.call_args.args[2].id, self.user_id)
        with self.session_factory() as session:
            dashboard = session.get(Dashboard, snapshot["dashboard_id"])
            self.assertEqual(dashboard.owner_user_id, self.user_id)
            self.assertEqual(dashboard.definition["automatic_snapshot"], snapshot)

    def test_create_list_and_paginate_conversation_messages(self):
        conversation = self._create_conversation({
            "title": "Existing data",
            "project_id": self.project_id,
            "dataset_id": self.dataset_id,
        })
        with self.session_factory() as session:
            for sequence in range(1, 4):
                session.add(
                    ConversationMessage(
                        conversation_id=conversation["id"],
                        sequence=sequence,
                        role="user" if sequence % 2 else "assistant",
                        content=f"message {sequence}",
                    )
                )
            session.commit()

        listed = self.client.get("/api/v1/chat/conversations?limit=1&offset=0")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 1)
        page = self.client.get(
            f"/api/v1/chat/conversations/{conversation['id']}?limit=2&offset=1"
        )
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.json()["total_messages"], 3)
        self.assertEqual([item["sequence"] for item in page.json()["messages"]], [2, 3])

    def test_clarification_is_persisted_as_a_paused_workflow(self):
        conversation = self._create_conversation()

        def clarify(**kwargs):
            workflow_id = kwargs["context"]["workflow_id"]
            return AgentOutcome(
                status="blocked",
                assistant_text="Which dataset should I use?",
                activities=(),
                structured_results=(
                    {
                        "type": "pending_clarification",
                        "status": "pending",
                        "workflow_id": workflow_id,
                        "questions": ["Which dataset should I use?"],
                    },
                ),
                warnings=(),
                usage=UsageMetadata(),
            )

        with patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
            return_value=object(),
        ), patch.object(
            chat_api,
            "execute_agent_request",
            side_effect=clarify,
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Build a dashboard from my data."},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["execution_status"], "blocked")
        workflow_id = response.json()["workflow_id"]
        with self.session_factory() as session:
            workflow = session.get(WorkflowExecution, workflow_id)
            self.assertEqual(workflow.status, "blocked")
            self.assertEqual(
                workflow.source_scope["pending_clarification"],
                {
                    "state": "pending",
                    "questions": ["Which dataset should I use?"],
                },
            )

    def test_user_answer_resumes_the_pending_clarification_workflow(self):
        conversation = self._create_conversation()

        def clarify(**kwargs):
            workflow_id = kwargs["context"]["workflow_id"]
            return AgentOutcome(
                status="blocked",
                assistant_text="Which dataset should I use?",
                activities=(),
                structured_results=(
                    {
                        "type": "pending_clarification",
                        "status": "pending",
                        "workflow_id": workflow_id,
                        "questions": ["Which dataset should I use?"],
                    },
                ),
                warnings=(),
                usage=UsageMetadata(),
            )

        with patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
            return_value=object(),
        ), patch.object(chat_api, "execute_agent_request", side_effect=clarify):
            first = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Build a dashboard from my data."},
            )
        self.assertEqual(first.status_code, 200, first.text)
        pending_workflow_id = first.json()["workflow_id"]
        captured_context = {}

        def resume(**kwargs):
            captured_context.update(kwargs["context"])
            return AgentOutcome(
                status="completed",
                assistant_text="I will continue with dataset 42.",
                activities=(),
                structured_results=(),
                warnings=(),
                usage=UsageMetadata(),
            )

        with patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
            return_value=object(),
        ), patch.object(chat_api, "execute_agent_request", side_effect=resume):
            second = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Use dataset 42."},
            )

        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(
            captured_context["pending_clarification"],
            {
                "workflow_id": pending_workflow_id,
                "questions": ["Which dataset should I use?"],
            },
        )
        self.assertNotEqual(second.json()["workflow_id"], pending_workflow_id)
        with self.session_factory() as session:
            parent = session.get(WorkflowExecution, pending_workflow_id)
            child = session.get(WorkflowExecution, second.json()["workflow_id"])
            self.assertEqual(parent.status, "completed")
            self.assertEqual(
                parent.source_scope["pending_clarification"]["state"],
                "resolved",
            )
            self.assertEqual(
                child.source_scope["continuation_of_workflow_id"],
                pending_workflow_id,
            )

    def test_failed_clarification_resume_keeps_the_original_question_pending(self):
        conversation = self._create_conversation()

        def clarify(**kwargs):
            workflow_id = kwargs["context"]["workflow_id"]
            return AgentOutcome(
                status="blocked",
                assistant_text="Which dataset should I use?",
                activities=(),
                structured_results=(
                    {
                        "type": "pending_clarification",
                        "status": "pending",
                        "workflow_id": workflow_id,
                        "questions": ["Which dataset should I use?"],
                    },
                ),
                warnings=(),
                usage=UsageMetadata(),
            )

        with patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
            return_value=object(),
        ), patch.object(chat_api, "execute_agent_request", side_effect=clarify):
            first = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Build a dashboard from my data."},
            )
        self.assertEqual(first.status_code, 200, first.text)
        pending_workflow_id = first.json()["workflow_id"]
        failure = AgentOutcome(
            status="failed",
            assistant_text="The model is unavailable.",
            activities=(),
            structured_results=(),
            warnings=("Provider unavailable.",),
            usage=UsageMetadata(),
            error_code="provider_unavailable",
        )
        with patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
            return_value=object(),
        ), patch.object(
            chat_api,
            "execute_agent_request",
            return_value=failure,
        ):
            second = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Use dataset 42."},
            )
        self.assertEqual(second.status_code, 200, second.text)
        with self.session_factory() as session:
            pending_workflow = session.get(WorkflowExecution, pending_workflow_id)
            self.assertEqual(
                pending_workflow.source_scope["pending_clarification"]["state"],
                "pending",
            )

    def test_invalid_context_ids_and_mismatched_dataset_return_client_errors(self):
        missing = self.client.post(
            "/api/v1/chat/conversations",
            json={"project_id": 9999},
        )
        self.assertEqual(missing.status_code, 404)

        invalid = self.client.post(
            "/api/v1/chat/conversations",
            json={"project_id": str(self.project_id)},
        )
        self.assertEqual(invalid.status_code, 422)

        mismatch = self.client.post(
            "/api/v1/chat/conversations",
            json={"project_id": self.other_project_id, "dataset_id": self.dataset_id},
        )
        self.assertEqual(mismatch.status_code, 422)

        invalid_path = self.client.get("/api/v1/chat/conversations/0")
        self.assertEqual(invalid_path.status_code, 422)

    def test_conversation_access_rechecks_project_ownership(self):
        conversation = self._create_conversation()
        with self.session_factory() as session:
            foreign_user = User(email="foreign-owner@example.invalid")
            session.add(foreign_user)
            session.flush()
            foreign_project = Project(
                name="Foreign project",
                user_id=foreign_user.id,
            )
            session.add(foreign_project)
            session.flush()
            stored_conversation = session.get(Conversation, conversation["id"])
            stored_conversation.project_id = foreign_project.id
            session.commit()

        retrieved = self.client.get(f"/api/v1/chat/conversations/{conversation['id']}")
        sent = self.client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "Read this conversation"},
        )

        self.assertEqual(retrieved.status_code, 404)
        self.assertEqual(sent.status_code, 404)

    def test_send_persists_user_and_assistant_outcome(self):
        conversation = self._create_conversation()
        outcome = AgentOutcome(
            status="completed",
            assistant_text="The stored profile is ready.",
            activities=(),
            structured_results=(),
            warnings=(),
            usage=UsageMetadata(input_tokens=12, output_tokens=8),
        )
        checkpointer = object()
        with patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
            return_value=checkpointer,
        ), patch.object(
            chat_api,
            "execute_agent_request",
            return_value=outcome,
        ) as execute:
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Summarize my profile"},
            )

        self.assertIs(execute.call_args.kwargs["checkpointer"], checkpointer)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["execution_status"], "completed")
        detail = self.client.get(f"/api/v1/chat/conversations/{conversation['id']}")
        self.assertEqual(
            [message["role"] for message in detail.json()["messages"]],
            ["user", "assistant"],
        )
        self.assertEqual(detail.json()["messages"][1]["content"], "The stored profile is ready.")
        self.assertEqual(detail.json()["status"], "Active")

    def test_api_runs_model_tool_loop_with_persisted_history(self):
        conversation = self._create_conversation()

        class SequenceProvider:
            def __init__(self):
                self.responses = iter((
                    ModelResponse(
                        ProviderMessage(
                            role="assistant",
                            content=json.dumps(
                                {
                                    "decision": "continue",
                                    "intent": "List the projects.",
                                    "plan": ["Use the registered project lookup."],
                                    "tool_calls": [
                                        {"name": "list_projects", "arguments": {}}
                                    ],
                                    "handoff_request": None,
                                    "response": "The project lookup is proposed.",
                                    "clarification_questions": [],
                                }
                            ),
                        ),
                        finish_reason="tool_calls",
                        usage=UsageMetadata(input_tokens=10, output_tokens=10),
                    ),
                    ModelResponse(
                        ProviderMessage(
                            role="assistant",
                            content=json.dumps(
                                {
                                    "decision": "answer",
                                    "intent": "Summarize the project lookup.",
                                    "plan": ["Report the returned project names."],
                                    "tool_calls": [],
                                    "handoff_request": None,
                                    "response": (
                                        "The available projects are Assistant fixture "
                                        "and Other assistant fixture."
                                    ),
                                    "clarification_questions": [],
                                }
                            ),
                        ),
                        finish_reason="stop",
                        usage=UsageMetadata(input_tokens=10, output_tokens=10),
                    ),
                ))
                self.requests = []

            def complete(self, request):
                self.requests.append(request)
                return next(self.responses)

        provider = SequenceProvider()
        settings = AgentSettings(
            provider="ollama",
            base_url="http://127.0.0.1:11434",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=3,
            max_tool_calls=2,
            max_history_messages=4,
        )
        with patch.object(main, "SessionLocal", self.session_factory), patch.object(
            agent_runtime,
            "get_agent_settings",
            return_value=settings,
        ), patch.object(
            agent_runtime,
            "create_provider",
            return_value=provider,
        ):
            greeting = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Hello"},
            )
            tool_turn = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "List my projects"},
            )

        self.assertEqual(greeting.status_code, 200, greeting.text)
        self.assertEqual(
            greeting.json()["assistant_message"]["content"],
            "Hi! How can I help?",
        )
        self.assertEqual(tool_turn.status_code, 200, tool_turn.text)
        self.assertEqual(tool_turn.json()["execution_status"], "completed")
        self.assertEqual(
            tool_turn.json()["assistant_message"]["content"],
            "The available projects are Assistant fixture and Other assistant fixture.",
        )
        self.assertEqual(
            tool_turn.json()["tool_activities"][0]["tool_name"],
            "list_projects",
        )
        self.assertEqual(
            tool_turn.json()["tool_activities"][0]["status"],
            "succeeded",
        )
        self.assertIsInstance(
            tool_turn.json()["structured_results"][0]["data"][0]["created_at"],
            str,
        )
        workflow_response = self.client.get(
            f"/api/v1/chat/workflows/{tool_turn.json()['workflow_id']}"
        )
        self.assertEqual(workflow_response.status_code, 200)
        self.assertEqual(
            [task["task_type"] for task in workflow_response.json()["tasks"]],
            ["list_projects"],
        )
        self.assertEqual(
            workflow_response.json()["tasks"][0]["status"],
            "completed",
        )
        self.assertEqual(
            [(message.role, message.content) for message in provider.requests[0].messages[-3:]],
            [
                ("user", "Hello"),
                ("assistant", "Hi! How can I help?"),
                ("user", "List my projects"),
            ],
        )
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(provider.requests[1].messages[-1].role, "tool")
        detail = self.client.get(
            f"/api/v1/chat/conversations/{conversation['id']}"
        ).json()
        self.assertEqual(
            [message["role"] for message in detail["messages"]],
            ["user", "assistant", "user", "assistant"],
        )

    def test_dataset_inspection_orchestrator_persists_a_verified_chat_answer(self):
        conversation = self._create_conversation({"dataset_id": self.dataset_id})
        registry = FakeRegistry(build_handoff(self.dataset_id))
        with patch("app.agent.runtime.ToolRegistry", return_value=registry):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "How many rows and columns are in this dataset?"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["execution_status"], "completed")
        self.assertRegex(body["workflow_id"], r"^[0-9a-f]{32}$")
        self.assertIn("has 3 rows", body["assistant_message"]["content"])
        self.assertIn("has 2 columns", body["assistant_message"]["content"])
        trace = next(
            result["data"]
            for result in body["structured_results"]
            if result["tool"] == "orchestration_trace"
        )
        self.assertEqual(trace["dataset_id"], self.dataset_id)
        self.assertEqual(trace["outcome"], "completed")
        self.assertEqual(
            [call[0] for call in registry.calls],
            ["list_files", "get_inspection_handoff"],
        )
        workflow_response = self.client.get(
            f"/api/v1/chat/workflows/{body['workflow_id']}"
        )
        self.assertEqual(workflow_response.status_code, 200, workflow_response.text)
        workflow = workflow_response.json()
        self.assertEqual(workflow["status"], "completed")
        self.assertEqual(workflow["conversation_id"], conversation["id"])
        self.assertEqual(workflow["source_scope"]["dataset_id"], self.dataset_id)
        self.assertTrue(workflow["source_scope"]["source_fingerprint"])
        self.assertEqual(
            [task["task_type"] for task in workflow["tasks"]],
            ["list_files", "get_inspection_handoff"],
        )
        self.assertTrue(
            all(task["status"] == "completed" for task in workflow["tasks"])
        )
        self.assertTrue(
            all(task["result_summary"] for task in workflow["tasks"])
        )
        self.assertTrue(
            all(task["input_references"] for task in workflow["tasks"])
        )
        self.assertEqual(workflow["tasks"][0]["depends_on"], [])
        self.assertEqual(
            workflow["tasks"][1]["depends_on"],
            [workflow["tasks"][0]["task_id"]],
        )
        with self.session_factory() as session:
            persisted = session.get(WorkflowExecution, body["workflow_id"])
            self.assertEqual(persisted.objective, "How many rows and columns are in this dataset?")
            self.assertEqual(session.query(WorkflowTask).filter_by(
                workflow_id=body["workflow_id"]
            ).count(), 2)
        missing_workflow = self.client.get(
            "/api/v1/chat/workflows/" + ("0" * 32)
        )
        self.assertEqual(missing_workflow.status_code, 404)

    def test_scheduler_reuses_completed_read_for_identical_source_identity(self):
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="a" * 32,
                owner_user_id=self.user_id,
                idempotency_key="b" * 32,
                objective="Inspect the selected dataset",
                status="running",
                current_step=0,
            )
            session.add(workflow)
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            "a" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        executions = []

        def execute():
            executions.append("ran")
            result = ToolResult(
                status="succeeded",
                summary="Dataset files were listed.",
                data=[{"id": 1, "status": "Ready"}],
                references=({"type": "dataset_file", "dataset_id": self.dataset_id},),
            )
            return "{}", result, "Listing files"

        first = schedule(
            "list_files",
            {"dataset_id": self.dataset_id},
            execute,
            idempotent=True,
            max_retries=1,
        )
        second = schedule(
            "list_files",
            {"dataset_id": self.dataset_id},
            execute,
            idempotent=True,
            max_retries=1,
        )
        with self.session_factory() as session:
            dataset = session.get(Dataset, self.dataset_id)
            dataset.updated_at += timedelta(seconds=1)
            session.commit()
        third = schedule(
            "list_files",
            {"dataset_id": self.dataset_id},
            execute,
            idempotent=True,
            max_retries=1,
        )

        self.assertEqual(executions, ["ran", "ran"])
        self.assertEqual(first[1].data, second[1].data)
        self.assertEqual(first[3], second[3])
        self.assertNotEqual(second[3], third[3])
        with self.session_factory() as session:
            tasks = session.query(WorkflowTask).filter_by(
                workflow_id="a" * 32
            ).all()
            self.assertEqual(len(tasks), 2)
            self.assertTrue(all(task.status == "completed" for task in tasks))
            self.assertEqual(
                tasks[0].output_references[0]["type"],
                "dataset_file",
            )

    def test_specialist_tasks_persist_role_dependencies_and_versioned_handoffs(self):
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="9" * 32,
                owner_user_id=self.user_id,
                dataset_id=self.dataset_id,
                idempotency_key="8" * 32,
                objective="Run selected-file analysis",
                status="running",
                current_step=0,
            )
            session.add(workflow)
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            "9" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        executions = []

        def stage_execution(role, task_type):
            def execute():
                executions.append(role)
                with self.session_factory() as session:
                    persisted = (
                        session.query(WorkflowTask)
                        .filter_by(
                            workflow_id="9" * 32,
                            task_type=task_type,
                            agent=role,
                            status="running",
                        )
                        .order_by(WorkflowTask.sequence.desc())
                        .first()
                    )
                    self.assertIsNotNone(persisted)
                    self.assertIsNotNone(persisted.started_at)
                    for edge in persisted.dependencies:
                        dependency = session.get(
                            WorkflowTask,
                            edge.depends_on_task_id,
                        )
                        self.assertEqual(dependency.status, "completed")
                return "{}", ToolResult(
                    status="succeeded",
                    summary=f"{role} completed.",
                    data={
                        "handoff": {
                            "stage": role,
                            "source_fingerprint": "source-v1",
                            "dataset_id": self.dataset_id,
                            "file_id": 1,
                            "verified": True,
                        }
                    },
                    references=(
                        {
                            "type": "specialist_handoff",
                            "source_fingerprint": "source-v1",
                            "dataset_id": self.dataset_id,
                            "file_id": 1,
                        },
                    ),
                ), role

            return execute

        data_arguments = {
            "dataset_id": self.dataset_id,
            "file_id": 1,
            "requested_operation": "run_eda_analysis",
            "stage_input_fingerprint": "a" * 64,
        }
        data_task = schedule(
            "specialist_data_intelligence",
            data_arguments,
            stage_execution("data_intelligence", "specialist_data_intelligence"),
            idempotent=True,
            max_retries=1,
            agent="data_intelligence",
        )
        reused_data_task = schedule(
            "specialist_data_intelligence",
            data_arguments,
            stage_execution("data_intelligence", "specialist_data_intelligence"),
            idempotent=True,
            max_retries=1,
            agent="data_intelligence",
        )
        changed_data_task = schedule(
            "specialist_data_intelligence",
            {**data_arguments, "stage_input_fingerprint": "b" * 64},
            stage_execution("data_intelligence", "specialist_data_intelligence"),
            idempotent=True,
            max_retries=1,
            agent="data_intelligence",
        )
        analytics_task = schedule(
            "specialist_analytics_modelling",
            {
                **data_arguments,
                "stage_input_fingerprint": "c" * 64,
            },
            stage_execution("analytics_modelling", "specialist_analytics_modelling"),
            idempotent=True,
            max_retries=1,
            depends_on=[data_task[3]],
            agent="analytics_modelling",
        )

        self.assertEqual(len(executions), 3)
        self.assertEqual(data_task[3], reused_data_task[3])
        self.assertNotEqual(data_task[3], changed_data_task[3])
        with self.session_factory() as session:
            tasks = {
                task.task_key: task
                for task in session.query(WorkflowTask).filter_by(
                    workflow_id="9" * 32
                )
            }
            data = tasks[data_task[3]]
            analytics = tasks[analytics_task[3]]
            self.assertEqual(data.agent, "data_intelligence")
            self.assertEqual(data.task_type, "specialist_data_intelligence")
            self.assertEqual(data.status, "completed")
            self.assertEqual(data.output_references[0]["source_fingerprint"], "source-v1")
            self.assertEqual(analytics.agent, "analytics_modelling")
            self.assertEqual(analytics.status, "completed")
            dependency = session.query(chat_api.WorkflowTaskDependency).filter_by(
                task_id=analytics.id
            ).one()
            self.assertEqual(dependency.depends_on_task_id, data.id)

    def test_explicit_recovery_revalidates_and_resumes_failed_specialist(self):
        stale = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
        objective = "Run EDA on the selected file."
        inspection = {
            "dataset_id": self.dataset_id,
            "file_id": 1,
            "source_fingerprint": "source-v1",
            "profile": {"tables": [{"columns": [{"name": "sales"}]}]},
        }
        evidence = [{"type": "dataset_file_inspection", "source_fingerprint": "source-v1"}]
        arguments = {
            "dataset_id": self.dataset_id,
            "file_id": 1,
            "analysis_type": "univariate",
            "selected_columns": ["sales"],
        }
        material = {
            "objective": objective,
            "operation": "run_eda_analysis",
            "arguments": arguments,
            "inspection": inspection,
            "evidence_references": evidence,
        }
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="7" * 32,
                owner_user_id=self.user_id,
                dataset_id=self.dataset_id,
                idempotency_key="6" * 32,
                objective=objective,
                status="running",
                current_step=0,
                source_scope={
                    "project_id": self.project_id,
                    "dataset_id": self.dataset_id,
                },
            )
            session.add(workflow)
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            "7" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        failed_task = schedule(
            "specialist_data_intelligence",
            {
                **arguments,
                "requested_operation": "run_eda_analysis",
                "requested_arguments": arguments,
                "stage_input_fingerprint": chat_api._fingerprint_json(material),
                "source_fingerprint": "source-v1",
            },
            lambda: (
                "",
                ToolResult(
                    status="failed",
                    summary="The provider timed out.",
                    error_code="provider_timeout",
                    retryable=True,
                ),
                "data_intelligence",
            ),
            idempotent=True,
            max_retries=1,
            agent="data_intelligence",
        )
        self.assertEqual(failed_task[1].status, "failed")

        class RecoveryRegistry:
            def provider_schemas(self, *, context=None):
                return ()

            def is_engine_operation(self, name):
                return name == "run_eda_analysis"

            def prepare_engine_inspection(self, name, tool_arguments, *, context=None):
                self_name = name
                if self_name != "run_eda_analysis" or tool_arguments != arguments:
                    return ToolResult(
                        status="failed",
                        summary="Unexpected recovery inputs.",
                        error_code="invalid_recovery_inputs",
                    )
                return ToolResult(
                    status="succeeded",
                    summary="Current selected-file inspection.",
                    data=inspection,
                    references=tuple(evidence),
                )

        result = DataIntelligenceResult(
            contract_version=1,
            status="completed",
            summary="The selected sales field is present.",
            observed_fields=["sales"],
            recommended_operation="run_eda_analysis",
            evidence_references=evidence,
        )
        with patch.object(chat_api, "ToolRegistry", RecoveryRegistry), patch.object(
            chat_api, "get_agent_settings", return_value=SimpleNamespace(provider="ollama")
        ), patch.object(chat_api, "create_provider", return_value=object()), patch.object(
            chat_api, "AgentModelRouter", return_value=object()
        ), patch.object(
            chat_api, "run_data_intelligence", return_value=(result, "fixture-model")
        ):
            with self.session_factory() as session:
                workflow = session.get(WorkflowExecution, "7" * 32)
                workflow.status = "failed"
                workflow.updated_at = stale
                task = session.query(WorkflowTask).filter_by(
                    workflow_id="7" * 32
                ).one()
                task.updated_at = stale
                session.commit()
            recovered = self.client.post(
                "/api/v1/chat/workflows/" + "7" * 32 + "/recover"
            )

        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()["status"], "partial")
        self.assertEqual(
            recovered.json()["recovery"]["recovered"],
            [failed_task[3]],
        )
        with self.session_factory() as session:
            task = session.query(WorkflowTask).filter_by(
                workflow_id="7" * 32
            ).one()
            self.assertEqual(task.status, "completed")
            handoff = task.result_summary["data"]["handoff"]
            self.assertEqual(handoff["source_fingerprint"], "source-v1")
            self.assertEqual(handoff["output"]["observed_fields"], ["sales"])

    def test_scheduler_identity_tracks_every_multi_dataset_source(self):
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="e" * 32,
                owner_user_id=self.user_id,
                idempotency_key="f" * 32,
                objective="Join selected datasets",
                status="running",
                current_step=0,
            )
            second_dataset = Dataset(
                name="Second analytics source",
                project_id=self.project_id,
                status="Ready",
            )
            session.add_all([workflow, second_dataset])
            session.flush()
            second_file = DatasetFile(
                dataset_id=second_dataset.id,
                filename="second-source.csv",
                storage_key=f"{second_dataset.id}/upload/second-source.csv",
                file_size_bytes=32,
                checksum="a" * 64,
                status="Ready",
            )
            session.add(second_file)
            session.commit()
            second_dataset_id = second_dataset.id
            second_file_id = second_file.id

        schedule = chat_api._workflow_tool_scheduler(
            "e" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        arguments = {
            "sources": [
                {
                    "alias": "selected",
                    "dataset_id": self.dataset_id,
                    "file_id": 1,
                    "table_index": 0,
                },
                {
                    "alias": "other",
                    "dataset_id": second_dataset_id,
                    "file_id": second_file_id,
                    "table_index": 0,
                },
            ],
            "joins": [],
            "dimensions": [],
            "metrics": [],
        }
        executions = []

        def execute():
            executions.append("ran")
            return "{}", ToolResult(
                status="succeeded",
                summary="Multi-dataset result.",
                data={"group_count": 1},
            ), "Analyzing datasets"

        first = schedule(
            "analyze_multiple_datasets",
            arguments,
            execute,
            idempotent=True,
            max_retries=1,
        )
        repeated = schedule(
            "analyze_multiple_datasets",
            arguments,
            execute,
            idempotent=True,
            max_retries=1,
        )
        with self.session_factory() as session:
            source_file = session.get(DatasetFile, second_file_id)
            source_file.checksum = "b" * 64
            source_file.updated_at += timedelta(seconds=1)
            session.commit()
        stale = schedule(
            "analyze_multiple_datasets",
            arguments,
            execute,
            idempotent=True,
            max_retries=1,
        )

        self.assertEqual(executions, ["ran", "ran"])
        self.assertEqual(first[1].data, repeated[1].data)
        self.assertEqual(first[3], repeated[3])
        self.assertNotEqual(repeated[3], stale[3])

    def test_recovery_endpoint_replays_stale_read_and_is_repeat_safe(self):
        stale = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="c" * 32,
                owner_user_id=self.user_id,
                dataset_id=self.dataset_id,
                idempotency_key="d" * 32,
                objective="List the selected dataset files",
                status="running",
                current_step=0,
                source_scope={
                    "project_id": self.project_id,
                    "dataset_id": self.dataset_id,
                },
            )
            session.add(workflow)
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            "c" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        schedule(
            "list_files",
            {"dataset_id": self.dataset_id},
            lambda: (
                "{}",
                ToolResult(
                    status="succeeded",
                    summary="Listed files before interruption.",
                    data=[],
                ),
                "Listing files",
            ),
            idempotent=True,
            max_retries=1,
        )
        with self.session_factory() as session:
            workflow = session.get(WorkflowExecution, "c" * 32)
            task = session.query(WorkflowTask).filter_by(workflow_id="c" * 32).one()
            workflow.status = "running"
            workflow.updated_at = stale
            task.status = "running"
            task.updated_at = stale
            session.commit()

        executions = []

        class RecoveryRegistry:
            def provider_schemas(self, *, context=None):
                return ({"function": {"name": "list_files"}},)

            def is_engine_operation(self, name):
                return False

            def execute(self, name, arguments, *, context=None):
                executions.append((name, arguments))
                return (
                    "{}",
                    ToolResult(
                        status="succeeded",
                        summary="Recovered file listing.",
                        data=[],
                        references=({"type": "file_listing"},),
                    ),
                    "Listing files",
                )

        with patch.object(chat_api, "ToolRegistry", RecoveryRegistry):
            recovered = self.client.post(
                "/api/v1/chat/workflows/" + "c" * 32 + "/recover"
            )
            repeated = self.client.post(
                "/api/v1/chat/workflows/" + "c" * 32 + "/recover"
            )

        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()["status"], "completed")
        recovered_tasks = recovered.json()["recovery"]["recovered"]
        self.assertEqual(len(recovered_tasks), 1)
        self.assertTrue(recovered_tasks[0].startswith("tool:"))
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["recovery"]["recovered"], [])
        self.assertEqual(len(executions), 1)

        with self.session_factory() as session:
            workflow = session.get(WorkflowExecution, "c" * 32)
            dataset = session.get(Dataset, self.dataset_id)
            workflow.status = "running"
            workflow.updated_at = stale
            dataset.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            session.commit()
        with patch.object(chat_api, "ToolRegistry", RecoveryRegistry):
            invalidated = self.client.post(
                "/api/v1/chat/workflows/" + "c" * 32 + "/recover"
            )
        self.assertEqual(invalidated.status_code, 200, invalidated.text)
        self.assertEqual(invalidated.json()["status"], "blocked")
        self.assertEqual(
            len(invalidated.json()["recovery"]["invalidated"]),
            1,
        )
        self.assertEqual(len(executions), 1)

    def test_recovery_preserves_current_completed_non_idempotent_engine_task(self):
        stale = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="5" * 32,
                owner_user_id=self.user_id,
                dataset_id=self.dataset_id,
                idempotency_key="4" * 32,
                objective="Run deterministic analysis",
                status="running",
                current_step=0,
                source_scope={
                    "project_id": self.project_id,
                    "dataset_id": self.dataset_id,
                },
            )
            session.add(workflow)
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            "5" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        executions = []

        def execute():
            executions.append("engine")
            return "{}", ToolResult(
                status="succeeded",
                summary="Deterministic result was persisted.",
                data={"dataset_id": self.dataset_id, "file_id": 1, "rows": 3},
            ), "Run analysis"

        scheduled = schedule(
            "run_eda_analysis",
            {"dataset_id": self.dataset_id, "file_id": 1},
            execute,
            idempotent=False,
        )
        with self.session_factory() as session:
            workflow = session.get(WorkflowExecution, "5" * 32)
            workflow.status = "running"
            workflow.updated_at = stale
            task = session.query(WorkflowTask).filter_by(
                workflow_id="5" * 32
            ).one()
            task.updated_at = stale
            session.commit()

        class RecoveryRegistry:
            def provider_schemas(self, *, context=None):
                return ({"function": {"name": "run_eda_analysis"}},)

            def is_engine_operation(self, name):
                return name == "run_eda_analysis"

        with patch.object(chat_api, "ToolRegistry", RecoveryRegistry):
            recovered = self.client.post(
                "/api/v1/chat/workflows/" + "5" * 32 + "/recover"
            )

        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()["status"], "completed")
        self.assertEqual(recovered.json()["recovery"]["reused"], [scheduled[3]])
        self.assertEqual(executions, ["engine"])
        with self.session_factory() as session:
            task = session.query(WorkflowTask).filter_by(
                workflow_id="5" * 32
            ).one()
            self.assertEqual(task.status, "completed")
            self.assertFalse(task.idempotent)
            self.assertEqual(task.result_summary["data"]["rows"], 3)

    def test_scheduler_reuses_stable_non_idempotent_engine_task_key(self):
        workflow_id = "6" * 32
        with self.session_factory() as session:
            session.add(
                WorkflowExecution(
                    id=workflow_id,
                    owner_user_id=self.user_id,
                    dataset_id=self.dataset_id,
                    idempotency_key="7" * 32,
                    objective="Run deterministic analysis",
                    status="running",
                    current_step=0,
                    source_scope={
                        "project_id": self.project_id,
                        "dataset_id": self.dataset_id,
                    },
                )
            )
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            workflow_id,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        executions = []

        def execute():
            executions.append("engine")
            return "{}", ToolResult(
                status="succeeded",
                summary="Deterministic result was persisted.",
                data={"dataset_id": self.dataset_id, "file_id": 1, "rows": 3},
            ), "Run analysis"

        task_key = "engine:" + "a" * 48
        scheduled = schedule(
            "run_eda_analysis",
            {"dataset_id": self.dataset_id, "file_id": 1},
            execute,
            idempotent=False,
            max_retries=0,
            task_key=task_key,
        )
        reused = schedule(
            "run_eda_analysis",
            {"dataset_id": self.dataset_id, "file_id": 1},
            execute,
            idempotent=False,
            max_retries=0,
            task_key=task_key,
        )

        self.assertEqual(scheduled[3], task_key)
        self.assertEqual(reused[3], task_key)
        self.assertEqual(executions, ["engine"])
        with self.session_factory() as session:
            task = session.query(WorkflowTask).filter_by(
                workflow_id=workflow_id,
                task_key=task_key,
            ).one()
            self.assertEqual(task.status, "completed")
            self.assertFalse(task.idempotent)
            self.assertEqual(task.max_retries, 0)

    def test_recovery_invalidates_dependent_task_when_upstream_output_changes(self):
        stale = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
        with self.session_factory() as session:
            workflow = WorkflowExecution(
                id="3" * 32,
                owner_user_id=self.user_id,
                dataset_id=self.dataset_id,
                idempotency_key="2" * 32,
                objective="Inspect selected files",
                status="running",
                current_step=0,
                source_scope={
                    "project_id": self.project_id,
                    "dataset_id": self.dataset_id,
                },
            )
            session.add(workflow)
            session.commit()

        schedule = chat_api._workflow_tool_scheduler(
            "3" * 32,
            self.user_id,
            {"project_id": self.project_id, "dataset_id": self.dataset_id},
        )
        first = schedule(
            "list_files",
            {"dataset_id": self.dataset_id},
            lambda: (
                "{}",
                ToolResult(
                    status="succeeded",
                    summary="Files listed.",
                    data=[{"id": 1}],
                ),
                "Listing files",
            ),
            idempotent=True,
            max_retries=1,
        )
        second = schedule(
            "get_inspection_handoff",
            {"dataset_id": self.dataset_id, "file_id": 1},
            lambda: (
                "{}",
                ToolResult(
                    status="succeeded",
                    summary="Inspection handoff saved.",
                    data={"fingerprint": "upstream-v1"},
                ),
                "Inspecting file",
            ),
            idempotent=True,
            max_retries=1,
            depends_on=[first[3]],
        )
        with self.session_factory() as session:
            workflow = session.get(WorkflowExecution, "3" * 32)
            workflow.status = "running"
            workflow.updated_at = stale
            upstream = session.query(WorkflowTask).filter_by(
                workflow_id="3" * 32,
                task_key=first[3],
            ).one()
            upstream.result_summary = {
                **upstream.result_summary,
                "data": [{"id": 99}],
            }
            session.commit()

        class RecoveryRegistry:
            def provider_schemas(self, *, context=None):
                return (
                    {"function": {"name": "list_files"}},
                    {"function": {"name": "get_inspection_handoff"}},
                )

            def is_engine_operation(self, name):
                return False

        with patch.object(chat_api, "ToolRegistry", RecoveryRegistry):
            recovered = self.client.post(
                "/api/v1/chat/workflows/" + "3" * 32 + "/recover"
            )

        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()["recovery"]["reused"], [first[3]])
        self.assertEqual(recovered.json()["recovery"]["invalidated"], [second[3]])
        with self.session_factory() as session:
            downstream = session.query(WorkflowTask).filter_by(
                workflow_id="3" * 32,
                task_key=second[3],
            ).one()
            self.assertEqual(downstream.status, "blocked")
            self.assertEqual(downstream.error_code, "recovery_source_changed")

    def test_workflow_retrieval_uses_authenticated_owner_with_multiple_accounts(self):
        conversation = self._create_conversation()
        with patch.object(
            chat_api,
            "execute_agent_request",
            side_effect=RuntimeError("must not leak"),
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Inspect the available data"},
            )
        self.assertEqual(response.status_code, 200)

        with self.session_factory() as session:
            session.add(User(email="second-owner@example.invalid"))
            session.commit()

        workflow_response = self.client.get(
            f"/api/v1/chat/workflows/{response.json()['workflow_id']}"
        )
        self.assertEqual(workflow_response.status_code, 200)
        with self.session_factory() as session:
            other_owner = session.query(User).filter(
                User.email == "second-owner@example.invalid"
            ).one()
        with authenticate_as(main.app, other_owner), patch.object(
            chat_api,
            "get_initialized_postgres_checkpoint_saver",
        ) as checkpoint_getter:
            unauthorized_recovery = self.client.post(
                f"/api/v1/chat/workflows/{response.json()['workflow_id']}/recover"
            )
        self.assertEqual(unauthorized_recovery.status_code, 404)
        checkpoint_getter.assert_not_called()

    def test_unexpected_agent_failure_is_saved_as_failed_not_success(self):
        conversation = self._create_conversation()
        with patch.object(
            chat_api,
            "execute_agent_request",
            side_effect=RuntimeError("must not leak"),
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Analyze existing data"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["execution_status"], "failed")
        self.assertNotIn("must not leak", response.text)
        detail = self.client.get(f"/api/v1/chat/conversations/{conversation['id']}")
        self.assertEqual(detail.json()["status"], "Active")
        self.assertEqual(
            detail.json()["messages"][1]["metadata"]["error_code"],
            "agent_execution_failed",
        )

    def test_empty_model_response_failure_is_saved_with_error_metadata(self):
        conversation = self._create_conversation()
        outcome = AgentOutcome(
            status="failed",
            assistant_text=(
                "The configured model returned an empty response. Retry, and check "
                "the local model if this continues."
            ),
            activities=(),
            structured_results=(),
            warnings=("The configured model returned an empty response.",),
            usage=UsageMetadata(),
            error_code="provider_response_invalid",
        )
        with patch.object(
            chat_api,
            "execute_agent_request",
            return_value=outcome,
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "10+10"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["execution_status"], "failed")
        self.assertEqual(result["error_code"], "provider_response_invalid")
        self.assertIn("returned an empty response", result["assistant_message"]["content"])
        detail = self.client.get(
            f"/api/v1/chat/conversations/{conversation['id']}"
        ).json()
        self.assertEqual(
            detail["messages"][1]["metadata"]["error_code"],
            "provider_response_invalid",
        )

    def test_send_persists_clear_provider_unavailable_error(self):
        conversation = self._create_conversation()
        settings = AgentSettings(
            provider="ollama",
            base_url="http://127.0.0.1:11434",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=1,
            max_tool_calls=1,
            max_history_messages=1,
        )
        provider = Mock()
        provider.complete.side_effect = ProviderError(
            "provider_unavailable",
            "The configured model provider is unavailable.",
            retryable=True,
        )
        with patch.object(
            agent_runtime,
            "get_agent_settings",
            return_value=settings,
        ), patch.object(
            agent_runtime,
            "create_provider",
            return_value=provider,
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Tell me a joke."},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["execution_status"], "provider_unavailable")
        self.assertEqual(response.json()["error_code"], "provider_unavailable")
        self.assertIn("provider is unavailable", response.json()["assistant_message"]["content"])
        self.assertNotIn("fixture-secret", response.text)

    def test_active_processing_conversation_rejects_duplicate_send(self):
        conversation = self._create_conversation()
        with self.session_factory() as session:
            record = session.get(Conversation, conversation["id"])
            record.status = "Processing"
            record.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
            record.processing_token = "active-processing-token"
            session.commit()
        with patch.object(chat_api, "execute_agent_request") as execute:
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Do not start twice"},
            )
        self.assertEqual(response.status_code, 409)
        execute.assert_not_called()
        with self.session_factory() as session:
            self.assertEqual(session.query(ConversationMessage).count(), 0)

    def test_superseded_execution_cannot_persist_a_stale_response(self):
        conversation = self._create_conversation()
        outcome = AgentOutcome(
            status="completed",
            assistant_text="A stale answer.",
            activities=(),
            structured_results=(),
            warnings=(),
            usage=UsageMetadata(),
        )

        def supersede_request(**_kwargs):
            with self.session_factory() as session:
                record = session.get(Conversation, conversation["id"])
                record.processing_started_at = (
                    datetime.now(timezone.utc).replace(tzinfo=None)
                    - timedelta(seconds=3_000)
                )
                record.processing_token = "newer-processing-token"
                session.commit()
            return outcome

        with patch.object(
            chat_api,
            "PROCESSING_LEASE_SECONDS",
            1,
        ), patch.object(
            chat_api,
            "execute_agent_request",
            side_effect=supersede_request,
        ):
            response = self.client.post(
                f"/api/v1/chat/conversations/{conversation['id']}/messages",
                json={"content": "Original request"},
            )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("A stale answer.", response.text)
        with self.session_factory() as session:
            record = session.get(Conversation, conversation["id"])
            self.assertEqual(record.status, "Processing")
            self.assertIsNotNone(record.processing_token)
            self.assertEqual(session.query(ConversationMessage).count(), 1)
            workflow = (
                session.query(WorkflowExecution)
                .filter_by(conversation_id=conversation["id"])
                .one()
            )
            self.assertEqual(workflow.status, "cancelled")
            self.assertEqual(workflow.error_code, "response_superseded")

    def test_provider_status_reports_unconfigured_without_claiming_capabilities(self):
        settings = AgentSettings(
            provider="none",
            base_url=None,
            model=None,
            api_key=None,
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=1,
            max_tool_calls=1,
            max_history_messages=1,
        )
        with patch.object(chat_api, "get_agent_settings", return_value=settings):
            response = self.client.get("/api/v1/chat/provider-status")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "not_configured")
        self.assertEqual(response.json()["capabilities"]["text_generation"], "unsupported")
        self.assertIsNone(response.json()["limits"]["context_window_tokens"])

    def test_provider_status_reports_live_health_and_unverified_model_capabilities(self):
        settings = AgentSettings(
            provider="ollama",
            base_url="http://localhost:11434",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=1,
            max_tool_calls=1,
            max_history_messages=1,
        )
        provider = Mock()
        provider.check_health.return_value = ProviderHealth(status="healthy")
        role_overrides = {
            "INSIGHTOS_LLM_MODEL_ORCHESTRATOR": "qwen3:8b",
            "INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE": "qwen3:4b-instruct",
            "INSIGHTOS_LLM_MODEL_ANALYTICS": "qwen3:4b-instruct",
            "INSIGHTOS_LLM_MODEL_PRESENTATION": "qwen3:0.6b",
        }
        with patch.dict("os.environ", role_overrides), patch.object(
            chat_api, "get_agent_settings", return_value=settings
        ), patch.object(
            chat_api,
            "create_provider",
            return_value=provider,
        ):
            response = self.client.get("/api/v1/chat/provider-status")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")
        self.assertEqual(
            response.json()["capabilities"]["text_generation"],
            "unverified",
        )
        self.assertEqual(response.json()["capabilities"]["streaming"], "unsupported")
        self.assertEqual(
            response.json()["provider_capabilities"]["streaming"],
            "unsupported",
        )
        self.assertEqual(response.json()["limits"]["max_output_tokens"], 32)
        self.assertEqual(response.json()["configured_models"], {
            "orchestrator": "qwen3:8b",
            "data_intelligence": "qwen3:4b-instruct",
            "analytics_modelling": "qwen3:4b-instruct",
            "insights_visualization": "qwen3:0.6b",
        })
        self.assertEqual(
            response.json()["model_statuses"]["orchestrator"]["validation_status"],
            "validated",
        )
        self.assertEqual(
            response.json()["model_statuses"]["data_intelligence"]["validation_status"],
            "candidate",
        )
        self.assertEqual(
            response.json()["model_statuses"]["insights_visualization"]["validation_status"],
            "candidate",
        )
        self.assertNotIn("localhost", response.text)

    def test_provider_status_exposes_identity_and_declared_adapter_capabilities(self):
        settings = AgentSettings(
            provider="ollama",
            base_url="http://localhost:11434",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=1,
            max_tool_calls=1,
            max_history_messages=1,
        )
        provider = Mock()
        provider.check_health.return_value = ProviderHealth(
            status="healthy",
            model_identity=ModelIdentity(
                provider="ollama",
                model="fixture-model",
                digest="fixture-digest",
            ),
            capabilities=ProviderCapabilities(
                text_generation="supported",
                tool_calling="supported",
                structured_output="supported",
                streaming="unsupported",
                local_inference="supported",
            ),
        )
        with patch.object(chat_api, "get_agent_settings", return_value=settings), patch.object(
            chat_api,
            "create_provider",
            return_value=provider,
        ):
            response = self.client.get("/api/v1/chat/provider-status")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["model_identity"],
            {
                "provider": "ollama",
                "model": "fixture-model",
                "digest": "fixture-digest",
            },
        )
        self.assertEqual(
            response.json()["provider_capabilities"]["tool_calling"],
            "supported",
        )
        self.assertEqual(response.json()["capabilities"]["tool_calling"], "unverified")

    def test_provider_status_reports_unavailable_runtime_without_raw_error(self):
        settings = AgentSettings(
            provider="ollama",
            base_url="http://localhost:11434",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=1,
            max_tool_calls=1,
            max_history_messages=1,
        )
        provider = Mock()
        provider.check_health.side_effect = ProviderError(
            "provider_unavailable",
            "private runtime detail",
        )
        with patch.object(chat_api, "get_agent_settings", return_value=settings), patch.object(
            chat_api,
            "create_provider",
            return_value=provider,
        ):
            response = self.client.get("/api/v1/chat/provider-status")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "unavailable")
        self.assertNotIn("private runtime detail", response.text)

    def test_provider_status_sanitizes_health_check_failures(self):
        settings = AgentSettings(
            provider="ollama",
            base_url="http://provider.invalid",
            model="fixture-model",
            api_key="fixture-secret",
            timeout_seconds=1,
            max_output_tokens=32,
            max_model_turns=1,
            max_tool_calls=1,
            max_history_messages=1,
        )
        provider = Mock()
        provider.check_health.side_effect = ProviderError(
            "provider_authentication_failed",
            "fixture-secret",
        )
        with patch.object(chat_api, "get_agent_settings", return_value=settings), patch.object(
            chat_api,
            "create_provider",
            return_value=provider,
        ):
            response = self.client.get("/api/v1/chat/provider-status")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "failed")
        self.assertNotIn("fixture-secret", response.text)

    def test_conversation_migration_upgrade_and_downgrade(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE IF EXISTS conversation_messages")
            connection.exec_driver_sql("DROP TABLE IF EXISTS conversations")
            context = MigrationContext.configure(connection)
            operations = Operations(context)
            with patch.object(conversation_migration, "op", operations):
                conversation_migration.upgrade()
                names = {
                    row[0]
                    for row in connection.exec_driver_sql(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                self.assertIn("conversations", names)
                self.assertIn("conversation_messages", names)
                timestamp = "2026-10-19 10:00:00"
                connection.exec_driver_sql(
                    "INSERT INTO conversations "
                    "(title, status, project_id, dataset_id, created_at, updated_at) "
                    "VALUES ('Fixture', 'Active', ?, ?, ?, ?)",
                    (self.project_id, self.dataset_id, timestamp, timestamp),
                )
                conversation_id = connection.exec_driver_sql(
                    "SELECT id FROM conversations"
                ).scalar_one()
                connection.exec_driver_sql(
                    "INSERT INTO conversation_messages "
                    "(conversation_id, sequence, role, content, created_at) "
                    "VALUES (?, 1, 'user', 'Hello', ?)",
                    (conversation_id, timestamp),
                )
                with self.assertRaises(IntegrityError):
                    with connection.begin_nested():
                        connection.exec_driver_sql(
                            "INSERT INTO conversation_messages "
                            "(conversation_id, sequence, role, content, created_at) "
                            "VALUES (?, 1, 'assistant', 'Duplicate', ?)",
                            (conversation_id, timestamp),
                        )
                with self.assertRaises(IntegrityError):
                    with connection.begin_nested():
                        connection.exec_driver_sql(
                            "INSERT INTO conversation_messages "
                            "(conversation_id, sequence, role, content, created_at) "
                            "VALUES (?, 0, 'user', 'Invalid sequence', ?)",
                            (conversation_id, timestamp),
                        )
                connection.exec_driver_sql(
                    "DELETE FROM datasets WHERE id = ?",
                    (self.dataset_id,),
                )
                self.assertIsNone(
                    connection.exec_driver_sql(
                        "SELECT dataset_id FROM conversations WHERE id = ?",
                        (conversation_id,),
                    ).scalar_one()
                )
                connection.exec_driver_sql(
                    "DELETE FROM conversations WHERE id = ?",
                    (conversation_id,),
                )
                self.assertEqual(
                    connection.exec_driver_sql(
                        "SELECT count(*) FROM conversation_messages"
                    ).scalar_one(),
                    0,
                )
                conversation_migration.downgrade()
                names = {
                    row[0]
                    for row in connection.exec_driver_sql(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                self.assertNotIn("conversations", names)
                self.assertNotIn("conversation_messages", names)

    def test_analytics_capabilities_route_registered_and_available(self):
        response = self.client.get("/api/v1/chat/analytics/capabilities")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("operations", payload)
        self.assertIn("plan_limits", payload)
        operations = payload["operations"]
        self.assertIsInstance(operations, list)
        self.assertGreater(len(operations), 0)
        first_op = operations[0]
        self.assertIn("operation", first_op)
        self.assertIn("description", first_op)
        self.assertIn("workflow_report_result", first_op)
        self.assertEqual(payload["plan_limits"]["maximum_operations"], 5)
        self.assertEqual(payload["plan_limits"]["maximum_dependency_depth"], 4)


    def test_analytics_capabilities_route_prefix_is_chat_not_root(self):
        """Regression: endpoint must be reachable at /api/v1/chat/analytics/capabilities."""
        wrong_path = self.client.get("/analytics/capabilities")
        self.assertEqual(wrong_path.status_code, 404)

        wrong_v1 = self.client.get("/api/v1/analytics/capabilities")
        self.assertNotEqual(
            wrong_v1.status_code,
            200,
            "Capabilities must not be reachable without /chat prefix",
        )

        correct = self.client.get("/api/v1/chat/analytics/capabilities")
        self.assertEqual(correct.status_code, 200)



if __name__ == "__main__":
    unittest.main()
