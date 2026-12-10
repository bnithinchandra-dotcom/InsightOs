from __future__ import annotations

import importlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


revision = importlib.import_module(
    "app.migrations.versions.c21c0f1e2a73_add_conversation_history_classification"
)


@pytest.fixture
def classification_schema():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE conversations "
            "(id INTEGER PRIMARY KEY, is_stream_test BOOLEAN NOT NULL DEFAULT 0)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE workflow_executions "
            "(conversation_id INTEGER, source_scope JSON, error_code VARCHAR)"
        )
        yield connection
    engine.dispose()


def test_migration_classifies_stream_normal_and_unknown_history(classification_schema):
    conn = classification_schema
    conn.exec_driver_sql(
        "INSERT INTO conversations (id, is_stream_test) VALUES (1, 0), (2, 1), (3, 0)"
    )
    conn.exec_driver_sql(
        "INSERT INTO workflow_executions VALUES (?, ?, ?)",
        (1, '{"project_id": 10}', None),
    )
    conn.exec_driver_sql(
        "INSERT INTO workflow_executions VALUES (?, ?, ?)",
        (2, '{"stream_test": true}', None),
    )

    with Operations.context(MigrationContext.configure(conn)):
        revision.upgrade()
        rows = conn.exec_driver_sql(
            "SELECT id, is_stream_test, history_class "
            "FROM conversations ORDER BY id"
        ).all()
        assert rows == [
            (1, 0, "normal"),
            (2, 1, "stream_test"),
            (3, 0, "legacy_unverified"),
        ]


def test_migration_downgrade_rejects_active_finalization(classification_schema):
    conn = classification_schema
    with Operations.context(MigrationContext.configure(conn)):
        revision.upgrade()
        conn.exec_driver_sql(
            "INSERT INTO workflow_executions "
            "(conversation_id, source_scope, error_code, stream_finalization_status) "
            "VALUES (1, NULL, NULL, 'pending')"
        )
        with pytest.raises(RuntimeError, match="active stream finalization"):
            revision.downgrade()
