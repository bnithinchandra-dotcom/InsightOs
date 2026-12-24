"""Match the workflow finalization error-code length to the current model.

Revision ID: e83c9a7f42d1
Revises: d6f458ac12e1
"""
from alembic import op
import sqlalchemy as sa


revision = "e83c9a7f42d1"
down_revision = "d6f458ac12e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "workflow_executions",
        "stream_finalization_last_error",
        existing_type=sa.String(length=32),
        type_=sa.String(length=64),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "workflow_executions",
        "stream_finalization_last_error",
        existing_type=sa.String(length=64),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
