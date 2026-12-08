import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

logger = logging.getLogger("wiseai.api")


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorResponse(BaseModel):
    detail: str


class SearchResultResponse(BaseModel):
    title: str
    url: str
    content: str


async def provider_call[T](
    operation: Callable[[], Awaitable[T]], *, operation_name: str, request_id: str
) -> T:
    try:
        return await operation()
    except Exception as exc:
        logger.error(
            "provider_call_failed request_id=%s operation=%s error_type=%s",
            request_id,
            operation_name,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=502, detail="The configured provider request failed."
        ) from exc


def require_provider_key(key: str | None, provider: str, setting: str) -> None:
    if not key:
        raise HTTPException(
            status_code=503, detail=f"{provider} is not configured. Set {setting}."
        )


def provider_error_responses() -> dict[int | str, dict[str, Any]]:
    return {
        502: {
            "model": ErrorResponse,
            "description": "Nhà cung cấp không xử lý được yêu cầu.",
        },
        503: {
            "model": ErrorResponse,
            "description": "Chưa cấu hình khóa truy cập nhà cung cấp.",
        },
    }
