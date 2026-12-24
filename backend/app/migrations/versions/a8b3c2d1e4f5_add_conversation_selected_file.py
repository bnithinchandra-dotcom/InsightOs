"""Persist the selected file for each conversation.

Revision ID: a8b3c2d1e4f5
Revises: f44a1b2c3d4e
"""

import sqlalchemy as sa
from alembic import op


revision = "a8b3c2d1e4f5"
down_revision = "f44a1b2c3d4e"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "conversations",
        sa.Column("selected_file_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "selected_file_version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.create_foreign_key(
        "fk_conversations_selected_file_id_dataset_files",
        "conversations",
        "dataset_files",
        ["selected_file_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_conversations_selected_file_id",
        "conversations",
        ["selected_file_id"],
    )


def downgrade():
    op.drop_index("ix_conversations_selected_file_id", table_name="conversations")
    op.drop_constraint(
        "fk_conversations_selected_file_id_dataset_files",
        "conversations",
        type_="foreignkey",
    )
    op.drop_column("conversations", "selected_file_version")
    op.drop_column("conversations", "selected_file_id")
