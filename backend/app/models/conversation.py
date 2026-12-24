from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.dataset import Dataset
from app.models.project import Project


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Active', 'Processing')",
            name="ck_conversations_status",
        ),
        CheckConstraint(
            "(status = 'Active' AND processing_token IS NULL AND "
            "processing_started_at IS NULL) OR "
            "(status = 'Processing' AND processing_token IS NOT NULL AND "
            "processing_started_at IS NOT NULL)",
            name="ck_conversations_processing_state",
        ),
        CheckConstraint(
            "history_class IN ('normal', 'stream_test', 'legacy_unverified')",
            name="ck_conversations_history_class",
        ),
        Index("ix_conversations_updated_at", "updated_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="Active")
    is_stream_test: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false(), default=False)
    history_class: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'normal'"),
        default="normal",
    )
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    selected_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_files.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    selected_file_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
        default=1,
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )
    processing_token: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    project: Mapped[Project | None] = relationship()
    dataset: Mapped[Dataset | None] = relationship()
    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ConversationMessage.sequence",
    )


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="ck_conversation_messages_role",
        ),
        CheckConstraint(
            "sequence > 0",
            name="ck_conversation_messages_sequence",
        ),
        UniqueConstraint(
            "conversation_id",
            "sequence",
            name="uq_conversation_messages_sequence",
        ),
        Index(
            "ix_conversation_messages_conversation_created",
            "conversation_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow,
        nullable=False,
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
