from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class PipelineConfigModel(Base):
    __tablename__ = "pipeline_configs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RunModel(Base):
    __tablename__ = "runs"
    run_id: Mapped[str] = mapped_column(String, primary_key=True)
    pipeline_version: Mapped[int] = mapped_column(Integer)
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON)
    run_kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(
        String, default="running", server_default="running"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RunStepModel(Base):
    __tablename__ = "run_steps"
    __table_args__ = (UniqueConstraint("run_id", "step_id", "attempt"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, index=True)
    step_id: Mapped[str] = mapped_column(String)
    position: Mapped[int] = mapped_column(Integer)
    attempt: Mapped[int] = mapped_column(Integer)
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ArtifactModel(Base):
    __tablename__ = "artifacts"
    artifact_id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, index=True)
    media_type: Mapped[str] = mapped_column(String)


class ConversationModel(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    deleting: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )


class ArtifactDeletionModel(Base):
    __tablename__ = "artifact_deletions"
    artifact_id: Mapped[str] = mapped_column(String, primary_key=True)


class ChatMessageModel(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String, index=True)
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, server_default="complete")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ConversationEventModel(Base):
    __tablename__ = "conversation_events"
    __table_args__ = (
        UniqueConstraint("conversation_id", "kind", "reference_id"),
        Index("ix_conversation_events_conversation_id_id", "conversation_id", "id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    reference_id: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ConversationActionModel(Base):
    __tablename__ = "conversation_actions"
    __table_args__ = (UniqueConstraint("conversation_id", "client_request_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String)
    client_request_id: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    payload_hash: Mapped[str] = mapped_column(String)
    reference_id: Mapped[str] = mapped_column(String)
    assistant_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ImageRequestModel(Base):
    __tablename__ = "image_requests"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    prompt: Mapped[str] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String)
    source_artifact_id: Mapped[str | None] = mapped_column(String, nullable=True)
    source_media_type: Mapped[str | None] = mapped_column(String, nullable=True)
    result_artifact_id: Mapped[str | None] = mapped_column(String, nullable=True)
    result_media_type: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String)
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    error_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ImageGenerationModel(Base):
    __tablename__ = "image_edits"
    artifact_id: Mapped[str] = mapped_column(String, primary_key=True)
    media_type: Mapped[str] = mapped_column(String)
    source_artifact_id: Mapped[str] = mapped_column(String)
    source_media_type: Mapped[str] = mapped_column(String)
    prompt: Mapped[str] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
