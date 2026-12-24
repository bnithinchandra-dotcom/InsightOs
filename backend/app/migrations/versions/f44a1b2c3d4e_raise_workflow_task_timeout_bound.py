"""Raise workflow task timeout bound after five-minute hardening.

Revision ID: f44a1b2c3d4e
Revises: e83c9a7f42d1
"""

from alembic import op


revision = "f44a1b2c3d4e"
down_revision = "e83c9a7f42d1"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        "ck_workflow_tasks_timeout_bounds",
        "workflow_tasks",
        type_="check",
    )
    op.create_check_constraint(
        "ck_workflow_tasks_timeout_bounds",
        "workflow_tasks",
        "timeout_seconds BETWEEN 1 AND 600",
    )


def downgrade():
    op.drop_constraint(
        "ck_workflow_tasks_timeout_bounds",
        "workflow_tasks",
        type_="check",
    )
    op.create_check_constraint(
        "ck_workflow_tasks_timeout_bounds",
        "workflow_tasks",
        "timeout_seconds BETWEEN 1 AND 300",
    )
