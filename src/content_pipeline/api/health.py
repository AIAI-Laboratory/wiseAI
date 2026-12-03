import asyncio
from collections.abc import Sequence
from typing import Literal, Protocol, cast

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator

from content_pipeline.adapters.images.client import GeneratedImage
from content_pipeline.adapters.llm.client import LiteLLMProxyClient

router = APIRouter()


class ImageProbeClient(Protocol):
    async def generate(
        self, model_alias: str, prompt: str, n: int, size: str
    ) -> Sequence[GeneratedImage]: ...


class LLMProbeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    models: list[Literal["content-text", "content-image"]] = [
        "content-text",
        "content-image",
    ]

    @field_validator("models")
    @classmethod
    def validate_models(
        cls, models: list[Literal["content-text", "content-image"]]
    ) -> list[Literal["content-text", "content-image"]]:
        if not 1 <= len(models) <= 2 or len(set(models)) != len(models):
            raise ValueError("models must contain one or two unique aliases")
        return models


class ModelProbeResponse(BaseModel):
    status: Literal["ok", "error"]
    error: str | None = None


class LLMProbeResponse(BaseModel):
    proxy: Literal["ok", "error"]
    models: dict[str, ModelProbeResponse]


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/llm", response_model=None)
async def llm_health(request: Request) -> dict[str, str] | JSONResponse:
    text = cast(LiteLLMProxyClient, request.app.state.llm_text_client)
    try:
        await asyncio.wait_for(text.check_proxy(), timeout=10)
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "service": "litellm"},
        )
    return {"status": "ok", "service": "litellm"}


@router.post(
    "/health/llm/check",
    response_model=LLMProbeResponse,
    responses={503: {"model": LLMProbeResponse}},
)
async def check_llm_models(
    payload: LLMProbeRequest, request: Request
) -> LLMProbeResponse | JSONResponse:
    text = cast(LiteLLMProxyClient, request.app.state.llm_text_client)
    try:
        await asyncio.wait_for(text.check_proxy(), timeout=10)
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"proxy": "error", "models": {}},
        )

    images = cast(ImageProbeClient, request.app.state.llm_image_client)
    results: dict[str, ModelProbeResponse] = {}
    for model in payload.models:
        try:
            if model == "content-text":
                response = await asyncio.wait_for(
                    text.chat(
                        model,
                        [{"role": "user", "content": "Reply with exactly OK."}],
                    ),
                    timeout=60,
                )
                if not response.choices:
                    raise ValueError("Model returned no choices")
            else:
                generated = await asyncio.wait_for(
                    images.generate(
                        model,
                        "A simple red circle on a white background.",
                        1,
                        "1024x1024",
                    ),
                    timeout=180,
                )
                if not generated:
                    raise ValueError("Model returned no image")
            results[model] = ModelProbeResponse(status="ok")
        except Exception:
            results[model] = ModelProbeResponse(
                status="error", error="model_check_failed"
            )
    return LLMProbeResponse(proxy="ok", models=results)
