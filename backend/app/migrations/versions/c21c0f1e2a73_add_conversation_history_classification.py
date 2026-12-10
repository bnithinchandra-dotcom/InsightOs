"""Add durable conversation history classification and stream finalization state."""

import sqlalchemy as sa
from alembic import op


revision = "c21c0f1e2a73"
down_revision = "b42f20ce18a7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "conversations",
        sa.Column(
            "history_class",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'normal'"),
        ),
    )

    for column_name in (
        "stream_usage_receipt_id",
        "stream_dispatch_state",
        "stream_settlement_status",
        "stream_finalization_status",
        "stream_finalization_last_error",
    ):
        op.add_column(
            "workflow_executions",
            sa.Column(column_name, sa.String(64 if column_name == "stream_usage_receipt_id" else 32), nullable=True),
        )
    op.add_column(
        "workflow_executions",
        sa.Column("stream_finalization_attempt_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "workflow_executions",
        sa.Column("stream_finalization_completed_at", sa.DateTime(), nullable=True),
    )

    conversation = sa.table(
        "conversations",
        sa.column("id", sa.Integer),
        sa.column("is_stream_test", sa.Boolean),
        sa.column("history_class", sa.String),
    )
    workflow = sa.table(
        "workflow_executions",
        sa.column("conversation_id", sa.Integer),
        sa.column("source_scope", sa.JSON),
        sa.column("error_code", sa.String),
    )

    bind = op.get_bind()
    conversation_rows = bind.execute(
        sa.select(conversation.c.id, conversation.c.is_stream_test)
    ).all()
    workflow_rows = bind.execute(
        sa.select(
            workflow.c.conversation_id,
            workflow.c.source_scope,
            workflow.c.error_code,
        )
    ).all()

    stream_ids: set[int] = set()
    ordinary_ids: set[int] = set()
    for conversation_id, scope, error_code in workflow_rows:
        if conversation_id is None:
            continue
        is_stream_scope = (
            isinstance(scope, dict)
            and scope.get("stream_test") is True
        )
        if is_stream_scope or error_code in {"stream_test_failed", "stream_test_cancelled"}:
            stream_ids.add(conversation_id)
        elif isinstance(scope, dict):
            ordinary_ids.add(conversation_id)

    for conversation_id, is_stream_test in conversation_rows:
        if is_stream_test or conversation_id in stream_ids:
            classification = "stream_test"
            is_test = True
        elif conversation_id in ordinary_ids:
            classification = "normal"
            is_test = False
        else:
            classification = "legacy_unverified"
            is_test = False
        bind.execute(
            conversation.update()
            .where(conversation.c.id == conversation_id)
            .values(history_class=classification, is_stream_test=is_test)
        )


def downgrade():
    protected = op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM workflow_executions "
            "WHERE stream_finalization_status IS NOT NULL "
            "AND stream_finalization_status != 'completed' LIMIT 1"
        )
    ).first()
    if protected:
        raise RuntimeError("Downgrade would remove active stream finalization state.")
    op.drop_column("workflow_executions", "stream_finalization_completed_at")
    op.drop_column("workflow_executions", "stream_finalization_attempt_count")
    op.drop_column("workflow_executions", "stream_finalization_last_error")
    op.drop_column("workflow_executions", "stream_finalization_status")
    op.drop_column("workflow_executions", "stream_settlement_status")
    op.drop_column("workflow_executions", "stream_dispatch_state")
    op.drop_column("workflow_executions", "stream_usage_receipt_id")
    op.drop_column("conversations", "history_class")