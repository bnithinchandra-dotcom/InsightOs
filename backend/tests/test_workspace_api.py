import os
import re
from collections import deque
from datetime import timedelta
from io import BytesIO
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import auth, main
from app.agent import api as chat
from app.agent.tools import ToolRegistry
from app.database import Base
from app.models import AuthSession, Conversation, DatasetFile, EDAAnalysis, PreprocessingExecution, User, WorkflowExecution

HEADER = {"X-InsightOS-Request": "1"}
PASSWORD = "correct horse fixture battery"
PROFILE = "/api/v1/workspace/profile"


@pytest.fixture
def database(monkeypatch):
    dsn = os.getenv("INSIGHTOS_SECURITY_TEST_DATABASE_URL")
    if dsn:
        engine = create_engine(dsn)
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    for module in (auth, main, chat):
        monkeypatch.setattr(module, "SessionLocal", factory)
    monkeypatch.setenv("INSIGHTOS_SESSION_SECRET", "fixture-only-signed-session-key-of-sufficient-length")
    monkeypatch.setattr(auth, "_attempts", deque())
    monkeypatch.setattr(main, "initialize_postgres_checkpoint_saver", lambda: None)
    monkeypatch.setattr(main, "close_postgres_checkpoint_saver", lambda: None)
    yield factory
    engine.dispose()


def register(client, name):
    response = client.post("/api/v1/auth/register", json={
        "email": f"{name.lower()}@example.invalid",
        "display_name": name,
        "password": PASSWORD,
    }, headers=HEADER)
    assert response.status_code == 201, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
    assert response.headers["cache-control"] == "no-store"
    return response.json()["id"]


def test_every_protected_operation_rejects_an_unauthenticated_request(database):
    methods = {"get", "post", "put", "patch", "delete"}
    public_paths = {"/api/v1/auth/login", "/api/v1/auth/logout", "/api/v1/auth/register"}
    with TestClient(main.app, base_url="https://testserver") as client:
        for path, operations in main.app.openapi()["paths"].items():
            if not path.startswith("/api/v1/") or path in public_paths:
                continue
            concrete_path = re.sub(r"\{[^}]+\}", "1", path)
            for method in methods.intersection(operations):
                response = client.request(method, concrete_path)
                assert response.status_code == 401, (method, path, response.text)


def test_missing_invalid_and_forged_credentials(database):
    with TestClient(main.app, base_url="https://testserver") as client:
        assert client.get(PROFILE).status_code == 401
        invalid = client.post("/api/v1/auth/login", headers=HEADER, json={
            "email": "alice@example.invalid", "password": "secret-fixture",
            "unrecognized_field": "secret-fixture",
        })
        assert invalid.status_code == 422 and "secret-fixture" not in invalid.text
        assert client.get(PROFILE, headers={"X-User-Id": "1", "Authorization": "Bearer forged"}).status_code == 401
        register(client, "Alice")
        assert client.get(PROFILE, headers={"X-InsightOS-Account": "999"}).status_code == 401
        token = client.cookies.get(auth.COOKIE)
        for forged in ("abc", token.split(".")[0], token[:-1] + ("a" if token[-1] != "a" else "b")):
            client.cookies.set(auth.COOKIE, forged, domain="testserver.local", path="/api/v1")
            assert client.get(PROFILE).status_code == 401


def test_login_expiry_disable_delete_and_logout(database):
    with TestClient(main.app, base_url="https://testserver") as client:
        owner_id = register(client, "Alice")
        token = client.cookies.get(auth.COOKIE)
        assert client.post("/api/v1/projects", json={"name": "Missing CSRF"}).status_code == 403
        assert client.post("/api/v1/auth/logout", headers=HEADER).status_code == 200
        client.cookies.set(auth.COOKIE, token, domain="testserver.local", path="/api/v1")
        assert client.get(PROFILE).status_code == 401

        login = "/api/v1/auth/login"
        assert client.post(login, headers=HEADER, json={"email": "alice@example.invalid", "password": "wrong"}).status_code == 401
        assert client.post(login, headers=HEADER, json={"email": "unknown@example.invalid", "password": "wrong"}).status_code == 401
        credentials = {"email": "ALICE@example.invalid", "password": PASSWORD}
        assert client.post(login, headers=HEADER, json=credentials).status_code == 200
        with database.begin() as session:
            session.query(AuthSession).one().expires_at = auth._now() - timedelta(seconds=1)
        assert client.get(PROFILE).status_code == 401
        assert client.post(login, headers=HEADER, json=credentials).status_code == 200
        with database.begin() as session:
            session.get(User, owner_id).disabled = True
        assert client.get(PROFILE).status_code == 401
        assert client.post(login, headers=HEADER, json=credentials).status_code == 401
        with database.begin() as session:
            session.delete(session.get(User, owner_id))
        assert client.get(PROFILE).status_code == 401


def create_resources(client, database, owner_id, name, real_storage):
    project = client.post("/api/v1/projects", headers=HEADER, json={"name": name, "user_id": 999}).json()
    dataset = client.post(f"/api/v1/projects/{project['id']}/datasets", headers=HEADER, json={"name": name}).json()
    conversation = client.post("/api/v1/chat/conversations", headers=HEADER, json={"title": name}).json()
    dashboard = client.post("/api/v1/dashboards", headers=HEADER, json={
        "title": name, "analysis_request": None, "chart_requests": [],
    }).json()
    workflow = f"{owner_id:032x}"
    with database.begin() as session:
        file = DatasetFile(dataset_id=dataset["id"], filename=f"{name}.csv", storage_key=f"{dataset['id']}/fixture.csv",
                           checksum="a" * 64, file_size_bytes=4, status="Ready")
        session.add(file)
        session.flush()
        file_id = file.id
        if real_storage:
            real_storage.put_object("insightos-raw", file.storage_key, BytesIO(b"a\n1\n"), 4)
            real_storage.put_object("insightos-processed", f"{dataset['id']}/derived.parquet", BytesIO(b"data"), 4)
        artifact = PreprocessingExecution(dataset_id=dataset["id"], file_id=file_id,
            status="Completed", execution_key="b" * 64, plan={}, plan_sha256="b" * 64,
            artifact_storage_key=f"{dataset['id']}/derived.parquet", artifact_sha256="c" * 64, artifact_size_bytes=4)
        analysis = EDAAnalysis(dataset_id=dataset["id"], file_id=file_id, status="Completed",
            analysis_type="univariate", analysis_key="d" * 64, configuration={}, configuration_sha256="d" * 64,
            result={"owner_evidence": name})
        session.add_all([artifact, analysis])
        session.flush()
        artifact_id, analysis_id = artifact.id, analysis.id
        session.add(WorkflowExecution(id=workflow, owner_user_id=owner_id, dataset_id=dataset["id"],
                                      conversation_id=conversation["id"], idempotency_key=workflow, objective=name,
                                      status="completed", current_step=0))
    return project["id"], dataset["id"], file_id, conversation["id"], dashboard["id"], workflow, artifact_id, analysis_id


def test_two_user_boundaries_cover_files_tools_and_workflows(database, monkeypatch):
    real_storage = main.get_storage_client() if os.getenv("INSIGHTOS_SECURITY_TEST_MINIO") == "1" else None
    storage = Mock(wraps=real_storage)
    if real_storage:
        for bucket in ("insightos-raw", "insightos-processed"):
            if not real_storage.bucket_exists(bucket):
                real_storage.make_bucket(bucket)
    else:
        storage.get_object.side_effect = lambda bucket, key: BytesIO(
            b"a\n1\n" if bucket == "insightos-raw" else b"data"
        )
    monkeypatch.setattr(main, "get_storage_client", lambda: storage)
    checkpointer = Mock(side_effect=AssertionError("foreign workflow reached checkpoint storage"))
    monkeypatch.setattr(chat, "get_initialized_postgres_checkpoint_saver", checkpointer)
    with TestClient(main.app, base_url="https://testserver") as alice, TestClient(main.app, base_url="https://testserver") as bob:
        alice_id = register(alice, "Alice")
        bob_id = register(bob, "Bob")
        alice_resources = create_resources(alice, database, alice_id, "Alice private", real_storage)
        bob_resources = create_resources(bob, database, bob_id, "Bob private", real_storage)

        for owner, other, resources, foreign_resources, foreign_id in (
            (alice, bob, alice_resources, bob_resources, bob_id),
            (bob, alice, bob_resources, alice_resources, alice_id),
        ):
            project, dataset, file, conversation, dashboard, workflow, artifact, analysis = resources
            prefix = f"/api/v1/datasets/{dataset}"
            file_path = f"{prefix}/files/{file}"
            chat_path = f"/api/v1/chat/conversations/{conversation}"
            run = f"/api/v1/chat/workflows/{workflow}"
            dashboard_path = f"/api/v1/dashboards/{dashboard}"
            assert [row["id"] for row in owner.get("/api/v1/projects").json()] == [project]
            assert [row["id"] for row in owner.get("/api/v1/chat/conversations").json()] == [conversation]
            for path in (prefix, file_path, chat_path, run, dashboard_path, f"{file_path}/eda/{analysis}"):
                response = owner.get(path)
                assert response.status_code == 200, response.text
                response = other.get(path, headers={"X-User-Id": str(alice_id if owner is alice else bob_id)})
                assert response.status_code == 404, response.text
                assert "private" not in response.text.lower()

            original = owner.get(f"{file_path}/download")
            assert original.status_code == 200 and original.content == b"a\n1\n"
            assert "attachment" in original.headers["content-disposition"]
            processed = owner.get(f"{file_path}/preprocess/{artifact}/artifact")
            assert processed.status_code == 200 and processed.content == b"data"
            assert owner.get(f"{file_path}/preprocess/{foreign_resources[6]}/artifact").status_code == 404
            for path in (
                f"{file_path}/download", f"{file_path}/normalization",
                f"{file_path}/quality-analysis", f"{file_path}/preprocess",
                f"{file_path}/preprocess/{artifact}/artifact", f"{file_path}/eda/{analysis}", f"{prefix}/schema-analyses",
                f"{run}/tasks/saved/analytics-result",
            ):
                assert other.get(path).status_code == 404
            assert owner.get(f"{prefix}/files/{foreign_resources[2]}").status_code == 404
            assert owner.get("/api/v1/datasets/9999").status_code == 404
            assert owner.get("/api/v1/datasets/invalid").status_code == 422
            for method, path, body in (
                ("POST", f"{file_path}/normalize", {}),
                ("POST", f"{file_path}/quality-analysis", {}),
                ("POST", f"{file_path}/eda", {"analysis_type": "univariate", "selected_columns": ["a"]}),
                ("POST", f"{run}/recover", None),
                ("POST", f"{chat_path}/messages", {"content": "Read private data"}),
                ("DELETE", prefix, None),
                ("DELETE", dashboard_path, None),
            ):
                result = other.request(method, path, headers=HEADER, json=body)
                assert result.status_code == 404, (path, result.text)
            result = ToolRegistry().execute("list_files", {"dataset_id": dataset}, context={"owner_user_id": foreign_id})[1]
            assert result.status == "failed" and result.error_code == "http_404"
            assert other.post("/api/v1/chat/conversations", headers=HEADER, json={"owner_user_id": owner.cookies.get(auth.COOKIE)}).status_code == 422

        assert storage.get_object.call_count == 4
        checkpointer.assert_not_called()


def test_existing_accounts_are_never_claimed_by_registration(database):
    with database.begin() as session:
        session.add(User(email="legacy@example.invalid"))
        session.add(Conversation(title="Unassigned legacy conversation"))
    with TestClient(main.app, base_url="https://testserver") as client:
        assert client.post("/api/v1/auth/register", headers=HEADER, json={
            "email": "legacy@example.invalid", "display_name": "An impersonator", "password": PASSWORD,
        }).status_code == 409
        assert client.post("/api/v1/auth/login", headers=HEADER, json={
            "email": "legacy@example.invalid", "password": PASSWORD,
        }).status_code == 401
        register(client, "Alice")
        assert client.get("/api/v1/chat/conversations").json() == []
        assert client.get("/api/v1/chat/conversations/1").status_code == 404
