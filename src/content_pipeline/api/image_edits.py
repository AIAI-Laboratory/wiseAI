from __future__ import annotations

import asyncio
import hashlib
import warnings
from io import BytesIO
from typing import Annotated, Any, Literal, Protocol
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from openai import APIError
from PIL import Image, UnidentifiedImageError
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from starlette.background import BackgroundTask

from content_pipeline.adapters.images.client import (
    ImageEditUnavailableError,
    ImageResponseError,
)
from content_pipeline.api.conversations import (
    _action,
    _check_action,
    _fingerprint,
    _image,
)
from content_pipeline.api.dependencies import StudioRuntime, get_runtime
from content_pipeline.infrastructure.persistence.models import (
    ConversationActionModel,
    ConversationEventModel,
    ConversationModel,
    ImageEditModel,
    ImageRequestModel,
)

router = APIRouter(prefix="/studio/image-edits", tags=["image-edits"])
conversation_router = APIRouter(prefix="/studio", tags=["image-edits"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
SOURCE_STORAGE_ERROR = "Image source storage failed"
MEDIA_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}


class ImageEditsClient(Protocol):
    async def edit_image(
        self, image: bytes, media_type: str, prompt: str, mode: str
    ) -> bytes: ...


class InvalidImageError(ValueError):
    pass


def image_media_type(data: bytes) -> str:
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise InvalidImageError
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=list(MEDIA_TYPES)) as image:
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise InvalidImageError
                media_type = MEDIA_TYPES.get(image.format or "")
                if media_type is None:
                    raise InvalidImageError
                image.load()
                return media_type
    except (
        UnidentifiedImageError,
        EOFError,
        ValueError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise InvalidImageError from error


@conversation_router.post("/conversations/{conversation_id}/image-requests")
async def create_conversation_image_request(
    conversation_id: str,
    request: Request,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
    image: Annotated[UploadFile, File()],
    prompt: Annotated[str, Form(max_length=20_000)],
    mode: Annotated[Literal["reference", "edit"], Form()],
    client_request_id: Annotated[str, Form(min_length=1, max_length=200)],
) -> dict[str, Any]:
    async with runtime.database.session() as session:
        if await session.get(ConversationModel, conversation_id) is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
    if not prompt.strip():
        raise HTTPException(status_code=422, detail="Prompt must not be empty")
    data = await image.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MiB")
    try:
        media_type = await run_in_threadpool(image_media_type, data)
    except InvalidImageError:
        raise HTTPException(
            status_code=422, detail="Invalid or unsupported image"
        ) from None
    digest = _fingerprint(
        {"prompt": prompt, "mode": mode, "image": hashlib.sha256(data).hexdigest()}
    )
    request_id = uuid4().hex
    async with runtime.database.session() as session:
        existing = await _action(session, conversation_id, client_request_id)
        if existing is not None:
            _check_action(existing, "image", digest)
            if not await _claim_source_retry(session, existing):
                return await _existing_image(session, existing)
            request_id = existing.reference_id
        else:
            row = ImageRequestModel(
                id=request_id, prompt=prompt, mode=mode, status="pending"
            )
            session.add_all(
                [
                    row,
                    ConversationActionModel(
                        conversation_id=conversation_id,
                        client_request_id=client_request_id,
                        kind="image",
                        payload_hash=digest,
                        reference_id=request_id,
                    ),
                    ConversationEventModel(
                        conversation_id=conversation_id,
                        kind="image",
                        reference_id=request_id,
                    ),
                ]
            )
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing = await _action(session, conversation_id, client_request_id)
                if existing is None:
                    raise
                _check_action(existing, "image", digest)
                if not await _claim_source_retry(session, existing):
                    return await _existing_image(session, existing)
                request_id = existing.reference_id

    try:
        source = await run_in_threadpool(
            runtime.artifact_store.save, "image-edits", data, media_type
        )
    except (Exception, asyncio.CancelledError) as exc:
        async with runtime.database.session() as session:
            row = await session.get(ImageRequestModel, request_id)
            assert row is not None
            row.status = (
                "interrupted" if isinstance(exc, asyncio.CancelledError) else "failed"
            )
            row.error = SOURCE_STORAGE_ERROR
            row.error_status = 503
            await session.commit()
        if isinstance(exc, asyncio.CancelledError):
            raise
        raise HTTPException(status_code=503, detail=SOURCE_STORAGE_ERROR) from None

    error_status = None
    error_message = None
    try:
        async with runtime.database.session() as session:
            row = await session.get(ImageRequestModel, request_id)
            assert row is not None
            row.source_artifact_id = source.artifact_id
            row.source_media_type = source.media_type
            await session.commit()
        client: ImageEditsClient | None = getattr(
            request.app.state, "image_edits_client", None
        )
        if client is None:
            error_status, error_message = 503, "Image editing is unavailable"
        else:
            result = await client.edit_image(data, media_type, prompt, mode)
            result_media_type = await run_in_threadpool(image_media_type, result)
            artifact = await run_in_threadpool(
                runtime.artifact_store.save, "image-edits", result, result_media_type
            )
            async with runtime.database.session() as session:
                row = await session.get(ImageRequestModel, request_id)
                assert row is not None
                row.result_artifact_id = artifact.artifact_id
                row.result_media_type = artifact.media_type
                row.status = "succeeded"
                session.add(
                    ImageEditModel(
                        artifact_id=artifact.artifact_id,
                        media_type=artifact.media_type,
                        source_artifact_id=source.artifact_id,
                        source_media_type=source.media_type,
                        prompt=prompt,
                        mode=mode,
                    )
                )
                await session.commit()
                await session.refresh(row)
                return _image(row)
    except ImageEditUnavailableError:
        error_status, error_message = 501, "Image editing route or model is unavailable"
    except asyncio.CancelledError:
        async with runtime.database.session() as session:
            row = await session.get(ImageRequestModel, request_id)
            assert row is not None
            row.status = "interrupted"
            await session.commit()
        raise
    except Exception:
        error_status, error_message = 502, "Image provider failed"
    async with runtime.database.session() as session:
        row = await session.get(ImageRequestModel, request_id)
        assert row is not None
        row.status = "failed"
        row.error = error_message
        row.error_status = error_status
        await session.commit()
    raise HTTPException(status_code=error_status, detail=error_message)


async def _claim_source_retry(session: Any, action: ConversationActionModel) -> bool:
    row = await session.get(ImageRequestModel, action.reference_id)
    assert row is not None
    if row.source_artifact_id is not None or not (
        row.status == "interrupted"
        or (row.status == "failed" and row.error == SOURCE_STORAGE_ERROR)
    ):
        return False
    result = await session.execute(
        update(ImageRequestModel)
        .where(
            ImageRequestModel.id == row.id,
            or_(
                ImageRequestModel.status == "interrupted",
                and_(
                    ImageRequestModel.status == "failed",
                    ImageRequestModel.error == SOURCE_STORAGE_ERROR,
                ),
            ),
            ImageRequestModel.source_artifact_id.is_(None),
        )
        .values(status="pending", error=None, error_status=None)
        .returning(ImageRequestModel.id)
    )
    claimed = result.scalar_one_or_none() is not None
    await session.commit()
    if not claimed:
        await session.refresh(row)
    return claimed


async def _existing_image(
    session: Any, action: ConversationActionModel
) -> dict[str, Any]:
    row = await session.get(ImageRequestModel, action.reference_id)
    assert row is not None
    if row.status == "failed":
        raise HTTPException(status_code=row.error_status, detail=row.error)
    return _image(row)


@router.post("")
async def create_image_edit(
    request: Request,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
    image: Annotated[UploadFile, File()],
    prompt: Annotated[str, Form(max_length=20_000)],
    mode: Annotated[Literal["reference", "edit"], Form()],
) -> dict[str, str]:
    if not prompt.strip():
        raise HTTPException(status_code=422, detail="Prompt must not be empty")
    data = await image.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MiB")
    try:
        media_type = await run_in_threadpool(image_media_type, data)
    except InvalidImageError:
        raise HTTPException(
            status_code=422, detail="Invalid or unsupported image"
        ) from None

    client: ImageEditsClient | None = getattr(
        request.app.state, "image_edits_client", None
    )
    if client is None:
        raise HTTPException(status_code=503, detail="Image editing is unavailable")
    try:
        result = await client.edit_image(data, media_type, prompt, mode)
    except ImageEditUnavailableError:
        raise HTTPException(
            status_code=501, detail="Image editing route or model is unavailable"
        ) from None
    except (APIError, ImageResponseError, RuntimeError, ValueError):
        raise HTTPException(status_code=502, detail="Image provider failed") from None
    try:
        result_media_type = await run_in_threadpool(image_media_type, result)
    except (InvalidImageError, TypeError):
        raise HTTPException(
            status_code=502, detail="Image provider returned invalid image"
        ) from None
    source = await run_in_threadpool(
        runtime.artifact_store.save, "image-edits", data, media_type
    )
    artifact = await run_in_threadpool(
        runtime.artifact_store.save, "image-edits", result, result_media_type
    )
    async with runtime.database.session() as session:
        session.add(
            ImageEditModel(
                artifact_id=artifact.artifact_id,
                media_type=artifact.media_type,
                source_artifact_id=source.artifact_id,
                source_media_type=source.media_type,
                prompt=prompt,
                mode=mode,
            )
        )
        await session.commit()
    return {"artifact_id": artifact.artifact_id, "media_type": artifact.media_type}


@router.get("")
async def list_image_edits(
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    async with runtime.database.session() as session:
        rows = list(
            await session.scalars(
                select(ImageEditModel)
                .order_by(
                    ImageEditModel.created_at.desc(), ImageEditModel.artifact_id.desc()
                )
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "items": [
                {
                    "artifact_id": row.artifact_id,
                    "media_type": row.media_type,
                    "source_artifact_id": row.source_artifact_id,
                    "source_media_type": row.source_media_type,
                    "prompt": row.prompt,
                    "mode": row.mode,
                    "created_at": row.created_at.isoformat(),
                }
                for row in rows[:limit]
            ],
            "next_offset": offset + limit if len(rows) > limit else None,
        }


@router.get("/{artifact_id}")
async def get_image_edit(
    artifact_id: str, runtime: Annotated[StudioRuntime, Depends(get_runtime)]
) -> StreamingResponse:
    try:
        stream, media_type = await run_in_threadpool(
            runtime.artifact_store.open, artifact_id
        )
    except (KeyError, ValueError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="Image not found") from None
    if media_type not in MEDIA_TYPES.values():
        stream.close()
        raise HTTPException(status_code=404, detail="Image not found")
    return StreamingResponse(
        stream, media_type=media_type, background=BackgroundTask(stream.close)
    )
