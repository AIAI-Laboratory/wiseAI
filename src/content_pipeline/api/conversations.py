import asyncio
import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Any, Protocol
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from openai import APIError
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from content_pipeline.api.dependencies import get_runtime
from content_pipeline.application.conversations.deletion import (
    ConversationHasActiveRuns,
    ConversationHasPendingWork,
    ConversationNotFound,
)
from content_pipeline.infrastructure.persistence.database import Database
from content_pipeline.infrastructure.persistence.models import (
    ChatMessageModel,
    ConversationActionModel,
    ConversationEventModel,
    ConversationModel,
    ImageRequestModel,
    RunModel,
)

router = APIRouter(prefix="/studio", tags=["conversations"])


class ChatClient(Protocol):
    async def chat(
        self, model_alias: str, messages: list[ChatCompletionMessageParam]
    ) -> ChatCompletion: ...


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_request_id: str | None = Field(default=None, min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20_000)

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value


def _conversation(row: ConversationModel) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def _message(row: ChatMessageModel) -> dict[str, Any]:
    return {
        "id": row.id,
        "role": row.role,
        "content": row.content,
        "status": row.status,
        "created_at": row.created_at.isoformat(),
    }


def _image(row: ImageRequestModel) -> dict[str, Any]:
    return {
        "id": row.id,
        "prompt": row.prompt,
        "source_artifact_id": row.source_artifact_id,
        "source_media_type": row.source_media_type,
        "result_artifact_id": row.result_artifact_id,
        "result_media_type": row.result_media_type,
        "status": row.status,
        "error": row.error,
        "created_at": row.created_at.isoformat(),
    }


def _run(row: RunModel) -> dict[str, Any]:
    return {
        "run_id": row.run_id,
        "run_kind": row.run_kind,
        "status": row.status,
        "created_at": row.created_at.isoformat(),
    }


def _fingerprint(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


async def _action(session: Any, conversation_id: str, key: str) -> Any:
    return await session.scalar(
        select(ConversationActionModel).where(
            ConversationActionModel.conversation_id == conversation_id,
            ConversationActionModel.client_request_id == key,
        )
    )


def _check_action(action: ConversationActionModel, kind: str, digest: str) -> None:
    if action.kind != kind or action.payload_hash != digest:
        raise HTTPException(status_code=409, detail="Idempotency key already used")


async def _chat_response(
    session: Any, action: ConversationActionModel
) -> dict[str, Any]:
    user = await session.get(ChatMessageModel, int(action.reference_id))
    assistant = (
        await session.get(ChatMessageModel, action.assistant_id)
        if action.assistant_id is not None
        else None
    )
    if user.status == "failed":
        raise HTTPException(status_code=502, detail="Chat provider failed")
    return {
        "user": _message(user),
        "assistant": _message(assistant) if assistant else None,
    }


class ConversationDeletingError(RuntimeError):
    pass


class ConversationService:
    def __init__(self, database: Database, client: ChatClient) -> None:
        self.database = database
        self.client = client
        self.locks: dict[str, asyncio.Lock] = {}

    async def mark_interrupted(self) -> None:
        async with self.database.session() as session:
            await session.execute(
                update(ChatMessageModel)
                .where(ChatMessageModel.status == "pending")
                .values(status="interrupted")
            )
            await session.execute(
                update(ImageRequestModel)
                .where(ImageRequestModel.status == "pending")
                .values(status="interrupted")
            )
            await session.commit()

    async def send(
        self, conversation_id: str, content: str, client_request_id: str | None = None
    ) -> dict[str, Any]:
        key = client_request_id or uuid4().hex
        digest = _fingerprint({"content": content})
        lock = self.locks.setdefault(conversation_id, asyncio.Lock())
        async with lock:
            async with self.database.session() as session:
                conversation = await session.get(ConversationModel, conversation_id)
                if conversation is None:
                    raise KeyError(conversation_id)
                if conversation.deleting:
                    raise ConversationDeletingError(conversation_id)
                existing = await _action(session, conversation_id, key)
                if existing is not None:
                    _check_action(existing, "chat", digest)
                    return await _chat_response(session, existing)
                if conversation.title == "Cuộc trò chuyện mới":
                    conversation.title = content.strip()[:80]
                conversation.updated_at = datetime.now(UTC).replace(tzinfo=None)
                user = ChatMessageModel(
                    conversation_id=conversation_id,
                    role="user",
                    content=content,
                    status="pending",
                )
                session.add(user)
                await session.flush()
                session.add_all(
                    [
                        ConversationActionModel(
                            conversation_id=conversation_id,
                            client_request_id=key,
                            kind="chat",
                            payload_hash=digest,
                            reference_id=str(user.id),
                        ),
                        ConversationEventModel(
                            conversation_id=conversation_id,
                            kind="chat",
                            reference_id=str(user.id),
                        ),
                    ]
                )
                try:
                    await session.commit()
                except IntegrityError:
                    await session.rollback()
                    existing = await _action(session, conversation_id, key)
                    if existing is None:
                        raise
                    _check_action(existing, "chat", digest)
                    return await _chat_response(session, existing)
                await session.refresh(user)
                rows = await session.scalars(
                    select(ChatMessageModel)
                    .where(ChatMessageModel.conversation_id == conversation_id)
                    .order_by(ChatMessageModel.id)
                )
                messages: list[ChatCompletionMessageParam] = []
                for row in rows:
                    if row.status != "complete" and row.id != user.id:
                        continue
                    if row.role == "user":
                        messages.append({"role": "user", "content": row.content})
                    elif row.role == "assistant":
                        messages.append({"role": "assistant", "content": row.content})
                user_id = user.id

            try:
                response = await self.client.chat("content-text", messages)
                if not response.choices or not isinstance(
                    response.choices[0].message.content, str
                ):
                    raise ValueError("Model returned no message")
                assistant_content = response.choices[0].message.content
            except (Exception, asyncio.CancelledError) as exc:
                async with self.database.session() as session:
                    failed = await session.get(ChatMessageModel, user_id)
                    if failed is not None:
                        failed.status = (
                            "interrupted"
                            if isinstance(exc, asyncio.CancelledError)
                            else "failed"
                        )
                        await session.commit()
                if isinstance(exc, asyncio.CancelledError):
                    raise
                raise ValueError("Chat provider failed") from exc
            async with self.database.session() as session:
                persisted_user = await session.get(ChatMessageModel, user_id)
                if persisted_user is None:
                    raise ValueError("Message no longer exists")
                persisted_user.status = "complete"
                assistant = ChatMessageModel(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=assistant_content,
                )
                session.add(assistant)
                await session.flush()
                action = await _action(session, conversation_id, key)
                action.assistant_id = assistant.id
                session.add(
                    ConversationEventModel(
                        conversation_id=conversation_id,
                        kind="chat",
                        reference_id=str(assistant.id),
                    )
                )
                conversation = await session.get(ConversationModel, conversation_id)
                if conversation is not None:
                    conversation.updated_at = datetime.now(UTC).replace(tzinfo=None)
                await session.commit()
                await session.refresh(assistant)
                return {
                    "user": _message(persisted_user),
                    "assistant": _message(assistant),
                }


@router.get("/conversations")
async def list_conversations(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    async with get_runtime(request).database.session() as session:
        rows = list(
            await session.scalars(
                select(ConversationModel)
                .order_by(
                    ConversationModel.updated_at.desc(), ConversationModel.id.desc()
                )
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "items": [_conversation(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }


@router.post("/conversations", status_code=201)
async def create_conversation(request: Request) -> dict[str, Any]:
    async with get_runtime(request).database.session() as session:
        conversation = ConversationModel(id=uuid4().hex, title="Cuộc trò chuyện mới")
        session.add(conversation)
        await session.commit()
        await session.refresh(conversation)
        return _conversation(conversation)


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: str, request: Request) -> dict[str, Any]:
    async with get_runtime(request).database.session() as session:
        if await session.get(ConversationModel, conversation_id) is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        rows = await session.scalars(
            select(ChatMessageModel)
            .where(ChatMessageModel.conversation_id == conversation_id)
            .order_by(ChatMessageModel.id)
        )
        return {"items": [_message(row) for row in rows]}


@router.get("/conversations/{conversation_id}/events")
async def list_events(
    conversation_id: str,
    request: Request,
    after_id: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    async with get_runtime(request).database.session() as session:
        if await session.get(ConversationModel, conversation_id) is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        events = list(
            await session.scalars(
                select(ConversationEventModel)
                .where(
                    ConversationEventModel.conversation_id == conversation_id,
                    ConversationEventModel.id > after_id,
                )
                .order_by(ConversationEventModel.id)
                .limit(limit + 1)
            )
        )
        page = events[:limit]
        references = {
            kind: [event.reference_id for event in page if event.kind == kind]
            for kind in ("chat", "run", "image")
        }
        chats = await session.scalars(
            select(ChatMessageModel).where(
                ChatMessageModel.id.in_([int(ref) for ref in references["chat"]])
            )
        )
        runs = await session.scalars(
            select(RunModel).where(RunModel.run_id.in_(references["run"]))
        )
        images = await session.scalars(
            select(ImageRequestModel).where(
                ImageRequestModel.id.in_(references["image"])
            )
        )
        data = {
            "chat": {str(row.id): _message(row) for row in chats},
            "run": {row.run_id: _run(row) for row in runs},
            "image": {row.id: _image(row) for row in images},
        }
        return {
            "items": [
                {
                    "id": event.id,
                    "kind": event.kind,
                    "created_at": event.created_at.isoformat(),
                    "data": data[event.kind][event.reference_id],
                }
                for event in page
            ],
            "next_after_id": page[-1].id if len(events) > limit else None,
        }


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str, payload: MessageRequest, request: Request
) -> dict[str, Any]:
    service: ConversationService = request.app.state.conversation_service
    try:
        return await service.send(
            conversation_id, payload.content, payload.client_request_id
        )
    except ConversationDeletingError as exc:
        raise HTTPException(
            status_code=409, detail="Conversation is being deleted"
        ) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    except (APIError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Chat provider failed") from exc


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str, request: Request) -> Response:
    try:
        await request.app.state.conversation_deletion_service.delete(conversation_id)
    except ConversationNotFound as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    except (ConversationHasActiveRuns, ConversationHasPendingWork) as exc:
        raise HTTPException(
            status_code=409, detail="Conversation has work in progress"
        ) from exc
    return Response(status_code=204)


@router.get("/runs")
async def list_runs(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    async with get_runtime(request).database.session() as session:
        rows = list(
            await session.scalars(
                select(RunModel)
                .order_by(RunModel.created_at.desc(), RunModel.run_id.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "items": [
                {
                    "run_id": row.run_id,
                    "run_kind": row.run_kind,
                    "status": row.status,
                    "created_at": row.created_at.isoformat(),
                }
                for row in rows[:limit]
            ],
            "next_offset": offset + limit if len(rows) > limit else None,
        }
