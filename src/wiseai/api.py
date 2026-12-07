import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from wiseai.images import ImageGenerator
from wiseai.llm import LLMClient
from wiseai.research import ResearchService
from wiseai.search import SearchResult, WebSearchClient
from wiseai.settings import Settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class QuestionRequest(RequestModel):
    question: str = Field(
        min_length=1,
        max_length=20_000,
        description="Question sent to the configured text model.",
        examples=["Explain the difference between weather and climate."],
    )


class SearchRequest(RequestModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        description="Web search query.",
        examples=["Recent advances in battery recycling"],
    )
    max_results: int = Field(default=5, ge=1, le=10)


class ResearchRequest(RequestModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        description="Question to research using web sources.",
        examples=["What changed in recent battery recycling methods?"],
    )
    max_results: int = Field(default=5, ge=1, le=10)


class ImageRequest(RequestModel):
    prompt: str = Field(
        min_length=1,
        max_length=4000,
        description="Prompt sent to the configured image model.",
        examples=["A red fox in a snowy forest"],
    )


class AnswerResponse(BaseModel):
    answer: str


class SearchResultResponse(BaseModel):
    title: str
    url: str
    content: str


class SearchResponse(BaseModel):
    results: list[SearchResultResponse]


class ResearchResponse(BaseModel):
    answer: str
    sources: list[SearchResultResponse]


class ImageResponse(BaseModel):
    image_url: str | None
    image_base64: str | None
    revised_prompt: str | None


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    detail: str


def _require_provider_key(key: str | None, provider: str, setting: str) -> None:
    if not key:
        raise HTTPException(
            status_code=503,
            detail=f"{provider} is not configured. Set {setting}.",
        )


async def _provider_call[T](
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
            status_code=502,
            detail="The configured provider request failed.",
        ) from exc


def _provider_error_responses() -> dict[int | str, dict[str, Any]]:
    return {
        502: {"model": ErrorResponse, "description": "Provider request failed."},
        503: {
            "model": ErrorResponse,
            "description": "Provider credentials are missing.",
        },
    }


def _source_response(source: SearchResult) -> SearchResultResponse:
    return SearchResultResponse(
        title=source.title,
        url=source.url,
        content=source.content,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    llm = LLMClient(settings)
    search = WebSearchClient(settings)
    research = ResearchService(search, llm)
    images = ImageGenerator(settings)

    app = FastAPI(
        title="WiseAI API",
        description=(
            "Local development API for text Q&A, web search, research synthesis, "
            "and image generation. Provider credentials are configured server-side."
        ),
        version="0.1.0",
        openapi_tags=[
            {"name": "health", "description": "API process health."},
            {
                "name": "LiteLLM",
                "description": "Text and image model requests through LiteLLM.",
            },
            {"name": "Search", "description": "Web search."},
            {"name": "Research", "description": "Search followed by LLM synthesis."},
        ],
    )

    @app.middleware("http")
    async def log_requests_and_set_security_headers(request: Request, call_next):
        request_id = uuid4().hex
        request.state.request_id = request_id
        started_at = perf_counter()
        error_type = None
        try:
            response = await call_next(request)
        except Exception as exc:
            error_type = type(exc).__name__
            response = JSONResponse(
                status_code=500,
                content={"detail": "Internal server error."},
            )

        route = getattr(request.scope.get("route"), "path", "<unmatched>")
        status_code = response.status_code
        duration_ms = (perf_counter() - started_at) * 1000
        if error_type:
            logger.error(
                "http_request_failed request_id=%s method=%s route=%s status=%d "
                "error_type=%s duration_ms=%.2f",
                request_id,
                request.method,
                route,
                status_code,
                error_type,
                duration_ms,
            )
        else:
            log_level = (
                logging.ERROR
                if status_code >= 500
                else logging.WARNING
                if status_code >= 400
                else logging.INFO
            )
            logger.log(
                log_level,
                "http_request_completed request_id=%s method=%s route=%s "
                "status=%d duration_ms=%.2f",
                request_id,
                request.method,
                route,
                status_code,
                duration_ms,
            )
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://fastapi.tiangolo.com; "
            "font-src 'self' https://cdn.jsdelivr.net; connect-src 'self'; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
        return response

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["health"],
        summary="Check API process health",
    )
    async def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.post(
        "/api/v1/qa",
        response_model=AnswerResponse,
        tags=["LiteLLM"],
        summary="Ask the configured text model",
        responses=_provider_error_responses(),
    )
    async def answer_question(
        payload: QuestionRequest, http_request: Request
    ) -> AnswerResponse:
        _require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        answer = await _provider_call(
            lambda: llm.ask(payload.question),
            operation_name="llm.ask",
            request_id=http_request.state.request_id,
        )
        return AnswerResponse(answer=answer)

    @app.post(
        "/api/v1/search",
        response_model=SearchResponse,
        tags=["Search"],
        summary="Search the web",
        responses=_provider_error_responses(),
    )
    async def search_web(
        payload: SearchRequest, http_request: Request
    ) -> SearchResponse:
        _require_provider_key(settings.search_api_key, "Web search", "SEARCH_API_KEY")
        results = await _provider_call(
            lambda: search.search(payload.query, max_results=payload.max_results),
            operation_name="search.search",
            request_id=http_request.state.request_id,
        )
        return SearchResponse(results=[_source_response(item) for item in results])

    @app.post(
        "/api/v1/research",
        response_model=ResearchResponse,
        tags=["Research"],
        summary="Search the web and synthesize a cited answer",
        responses=_provider_error_responses(),
    )
    async def research_question(
        payload: ResearchRequest, http_request: Request
    ) -> ResearchResponse:
        _require_provider_key(settings.search_api_key, "Web search", "SEARCH_API_KEY")
        _require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        report = await _provider_call(
            lambda: research.research(payload.query, max_results=payload.max_results),
            operation_name="research.research",
            request_id=http_request.state.request_id,
        )
        return ResearchResponse(
            answer=report.answer,
            sources=[_source_response(source) for source in report.sources],
        )

    @app.post(
        "/api/v1/images",
        response_model=ImageResponse,
        tags=["LiteLLM"],
        summary="Generate an image",
        responses=_provider_error_responses(),
    )
    async def generate_image(
        payload: ImageRequest, http_request: Request
    ) -> ImageResponse:
        _require_provider_key(
            settings.image_api_key or settings.llm_api_key,
            "Image model",
            "IMAGE_API_KEY or LLM_API_KEY",
        )
        image = await _provider_call(
            lambda: images.generate(payload.prompt),
            operation_name="images.generate",
            request_id=http_request.state.request_id,
        )
        return ImageResponse(
            image_url=image.url,
            image_base64=image.b64_json,
            revised_prompt=image.revised_prompt,
        )

    return app


app = create_app()
