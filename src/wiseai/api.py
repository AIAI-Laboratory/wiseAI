import asyncio
import base64
import binascii
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import uuid4
from weakref import WeakValueDictionary

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from wiseai.content_runs import (
    MAX_IMAGE_BYTES,
    MAX_IMAGES,
    MAX_REQUEST_BYTES,
    ContentBrief,
    ContentRunStore,
)
from wiseai.content_workflow import (
    COPY_SYSTEM_PROMPT,
    PLAN_SYSTEM_PROMPT,
    CreativePlan,
    creative_plan_prompt,
    final_copy_prompt,
    parse_creative_plan,
    parse_generated_copy,
)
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
PROJECT_DIR = Path(__file__).resolve().parents[2]
WEB_DIR = PROJECT_DIR / "web"
BRAND_DIR = PROJECT_DIR / "assets" / "brand"


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class QuestionRequest(RequestModel):
    question: str = Field(
        min_length=1,
        max_length=20_000,
        title="Câu hỏi",
        description="Câu hỏi gửi đến mô hình văn bản đã cấu hình.",
        examples=["Phân biệt thời tiết và khí hậu."],
    )


class SearchRequest(RequestModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        title="Từ khóa tìm kiếm",
        description="Nội dung cần tìm trên web.",
        examples=["Công nghệ tái chế pin mới"],
    )
    max_results: int = Field(
        default=5, ge=1, le=10, title="Số kết quả tối đa", description="Từ 1 đến 10."
    )


class ResearchRequest(RequestModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        title="Câu hỏi nghiên cứu",
        description="Câu hỏi cần trả lời bằng cách tìm kiếm nguồn trên web.",
        examples=["Những thay đổi gần đây trong công nghệ tái chế pin là gì?"],
    )
    max_results: int = Field(
        default=5, ge=1, le=10, title="Số kết quả tối đa", description="Từ 1 đến 10."
    )


class ImageRequest(RequestModel):
    prompt: str = Field(
        min_length=1,
        max_length=4000,
        title="Mô tả hình ảnh",
        description="Mô tả hình ảnh gửi đến mô hình tạo ảnh đã cấu hình.",
        examples=["Cáo đỏ trong khu rừng phủ tuyết"],
    )


class Phase2Request(RequestModel):
    approve_phase_1: Literal[True] = Field(
        title="Duyệt giai đoạn 1", description="Phải là true để xác nhận đã duyệt."
    )
    authorize_text_model: Literal[True] = Field(
        title="Cho phép gọi mô hình văn bản",
        description="Phải là true để cho phép tạo kế hoạch bằng mô hình văn bản.",
    )


class Phase3Request(RequestModel):
    approve_plan: Literal[True] = Field(
        title="Duyệt kế hoạch",
        description="Phải là true để xác nhận đã duyệt kế hoạch.",
    )
    authorize_provider_calls: Literal[True] = Field(
        title="Cho phép gọi nhà cung cấp",
        description="Phải là true để cho phép tạo nội dung và hình ảnh.",
    )
    image_platforms: list[str] = Field(
        min_length=1,
        max_length=3,
        title="Nền tảng cần tạo ảnh",
        description="Chọn từ 1 đến 3 nền tảng có trong kế hoạch đã duyệt.",
    )

    @field_validator("image_platforms")
    @classmethod
    def validate_image_platforms(cls, platforms: list[str]) -> list[str]:
        if len(set(platforms)) != len(platforms) or any(
            not platform.strip() or len(platform) > 50 for platform in platforms
        ):
            raise ValueError("image_platforms must be unique non-blank names")
        return platforms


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


class ContentRunResponse(BaseModel):
    run_id: str
    phase: int
    status: str
    error_code: str | None = None
    created_at: str
    expires_at: str
    warnings: list[str]
    phase_statuses: dict[str, str] = Field(default_factory=dict)
    phase_metadata: dict[str, dict[str, str]] = Field(default_factory=dict)
    caller_intent: dict[str, Any] = Field(default_factory=dict)
    brief: dict[str, Any]
    artifacts: list[str]
    sources: list[dict[str, Any]] = Field(default_factory=list)
    facts: list[dict[str, Any]] = Field(default_factory=list)
    assets: list[dict[str, Any]] = Field(default_factory=list)
    creative_plan: dict[str, Any] | None = None
    generated_copy: list[dict[str, Any]] = Field(default_factory=list)
    generated_images: list[dict[str, Any]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    detail: str


class RequestBodyTooLarge(Exception):
    pass


class ContentRunBodyLimitMiddleware:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != "/api/v1/content-runs"
        ):
            await self.app(scope, receive, send)
            return
        content_length = next(
            (
                value
                for name, value in scope["headers"]
                if name.lower() == b"content-length"
            ),
            None,
        )
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    await JSONResponse(
                        status_code=413,
                        content={"detail": "Content run request is too large."},
                    )(scope, receive, send)
                    return
            except ValueError:
                content_length = None
        bytes_received = 0
        response_messages = []

        async def limited_receive():
            nonlocal bytes_received
            message = await receive()
            if message["type"] == "http.request":
                bytes_received += len(message.get("body", b""))
                if bytes_received > self.max_bytes:
                    scope["content_run_body_too_large"] = True
                    raise RequestBodyTooLarge
            return message

        async def buffered_send(message):
            response_messages.append(message)

        try:
            await self.app(scope, limited_receive, buffered_send)
        except RequestBodyTooLarge:
            scope["content_run_body_too_large"] = True
        if scope.get("content_run_body_too_large"):
            await JSONResponse(
                status_code=413,
                content={"detail": "Content run request is too large."},
            )(scope, receive, send)
            return
        for message in response_messages:
            await send(message)


def _safe_provider_url(url: str | None) -> str | None:
    if not url or len(url) > 2048:
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if (
        parsed.scheme == "https"
        and parsed.netloc
        and parsed.username is None
        and parsed.password is None
    ):
        return url
    return None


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
        502: {
            "model": ErrorResponse,
            "description": "Nhà cung cấp không xử lý được yêu cầu.",
        },
        503: {
            "model": ErrorResponse,
            "description": "Chưa cấu hình khóa truy cập nhà cung cấp.",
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
    content_runs = ContentRunStore()
    run_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    app = FastAPI(
        title="API WiseAI",
        description=(
            "API chạy cục bộ để hỏi đáp bằng mô hình văn bản, tìm kiếm web, tổng hợp "
            "nghiên cứu và tạo hình ảnh. Khóa nhà cung cấp được cấu hình trên máy chủ."
        ),
        version="0.1.0",
        openapi_tags=[
            {
                "name": "Trạng thái API",
                "description": "Kiểm tra API có đang hoạt động.",
            },
            {
                "name": "Mô hình AI",
                "description": "Gửi yêu cầu đến mô hình văn bản hoặc mô hình tạo ảnh.",
            },
            {"name": "Tìm kiếm web", "description": "Tìm và trả về trích đoạn từ web."},
            {
                "name": "Nghiên cứu",
                "description": "Tìm nguồn trên web rồi tổng hợp câu trả lời.",
            },
            {
                "name": "Quy trình nội dung",
                "description": (
                    "Tạo, xem và tải tài nguyên của một lượt xử lý nội dung."
                ),
            },
        ],
    )
    app.add_middleware(ContentRunBodyLimitMiddleware, max_bytes=MAX_REQUEST_BYTES)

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

    def content_run_response(run_id: str, manifest: dict) -> ContentRunResponse:
        try:
            brief = content_runs.read_phase_json(run_id, 1, "normalized-brief.json")
            sources = content_runs.read_phase_json(run_id, 1, "sources.json")
            facts = content_runs.read_phase_json(run_id, 1, "facts.json")
            assets = content_runs.read_phase_json(run_id, 1, "asset-manifest.json")
            creative_plan = content_runs.read_phase_json(
                run_id, 2, "creative-plan.json"
            )
            generated_copy = content_runs.read_phase_json(
                run_id, 3, "generated-copy.json"
            )
            generated_images = content_runs.read_phase_json(
                run_id, 3, "generated-images.json"
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=500, detail="Stored content run is invalid."
            ) from exc
        if not isinstance(brief, dict):
            raise HTTPException(
                status_code=500, detail="Stored content run is invalid."
            )
        return ContentRunResponse(
            run_id=run_id,
            phase=manifest.get("phase", 1),
            status=manifest["status"],
            error_code=manifest.get("error_code"),
            created_at=manifest["created_at"],
            expires_at=manifest["expires_at"],
            warnings=manifest.get("warnings", []),
            phase_statuses=manifest.get("phase_statuses", {}),
            phase_metadata=manifest.get("phase_metadata", {}),
            caller_intent=manifest.get("caller_intent", {}),
            brief=brief,
            artifacts=manifest.get("artifacts", []),
            sources=sources if isinstance(sources, list) else [],
            facts=facts if isinstance(facts, list) else [],
            assets=assets if isinstance(assets, list) else [],
            creative_plan=creative_plan if isinstance(creative_plan, dict) else None,
            generated_copy=(
                generated_copy.get("platform_copies", [])
                if isinstance(generated_copy, dict)
                else []
            ),
            generated_images=(
                generated_images if isinstance(generated_images, list) else []
            ),
        )

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["Trạng thái API"],
        summary="Kiểm tra API đang hoạt động",
        description="Chỉ kiểm tra tiến trình API, không gọi dịch vụ bên ngoài.",
    )
    async def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.post(
        "/api/v1/qa",
        response_model=AnswerResponse,
        tags=["Mô hình AI"],
        summary="Đặt câu hỏi cho mô hình văn bản",
        description=(
            "Gửi câu hỏi đến mô hình đã cấu hình. API không tìm trên web và "
            "không lưu lịch sử hội thoại."
        ),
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
        tags=["Tìm kiếm web"],
        summary="Tìm thông tin trên web",
        description=(
            "Trả về các trích đoạn kết quả tìm kiếm, không tải toàn bộ trang web."
        ),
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
        tags=["Nghiên cứu"],
        summary="Tìm nguồn và tổng hợp câu trả lời",
        description=(
            "Tìm trên web rồi dùng mô hình văn bản để tổng hợp câu trả lời kèm nguồn. "
            "Trích dẫn do mô hình tạo ra chưa được kiểm chứng tự động."
        ),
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
        "/api/v1/content-runs",
        response_model=ContentRunResponse,
        status_code=201,
        tags=["Quy trình nội dung"],
        summary="Giai đoạn 1: Nhập thông tin nội dung",
        description=(
            "Nhận bản mô tả và ảnh tải lên, lưu dữ liệu, rồi tìm trích đoạn web "
            "cho giai đoạn 1. URL do người dùng cung cấp không được truy cập."
        ),
        responses={
            413: {
                "model": ErrorResponse,
                "description": "Vượt quá giới hạn kích thước yêu cầu hoặc số ảnh.",
            },
            422: {
                "model": ErrorResponse,
                "description": "Bản mô tả hoặc ảnh tải lên không hợp lệ.",
            },
            502: {
                "model": ErrorResponse,
                "description": "Nhà cung cấp tìm kiếm không xử lý được yêu cầu.",
            },
            503: {
                "model": ErrorResponse,
                "description": "Chưa cấu hình nhà cung cấp tìm kiếm.",
            },
        },
    )
    async def create_content_run(
        http_request: Request,
        brief: str = Form(...),
        images: list[UploadFile] = File(default=[]),
    ) -> ContentRunResponse:
        if len(images) > MAX_IMAGES:
            raise HTTPException(
                status_code=413, detail="At most five images are allowed."
            )
        try:
            parsed_brief = ContentBrief.model_validate_json(brief)
        except ValidationError as exc:
            errors = [
                {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
                for error in exc.errors(include_url=False)
            ]
            raise HTTPException(status_code=422, detail=errors) from exc

        run_id, phase_dir, manifest = content_runs.create(parsed_brief)
        stored_assets = []
        try:
            _require_provider_key(
                settings.search_api_key, "Web search", "SEARCH_API_KEY"
            )
            for upload in images:
                content = bytearray()
                while chunk := await upload.read(64 * 1024):
                    content.extend(chunk)
                    if len(content) > 10 * 1024 * 1024:
                        raise ValueError("Each image must be 10 MB or smaller.")
                stored_assets.append(
                    content_runs.save_upload(run_id, phase_dir, bytes(content))
                )
            query_parts = [parsed_brief.product_name, parsed_brief.objective]
            if parsed_brief.market:
                query_parts.append(parsed_brief.market)
            results = await _provider_call(
                lambda: search.search(" ".join(query_parts), max_results=5),
                operation_name="content_run.search",
                request_id=http_request.state.request_id,
            )
            warnings_list = []
            if not results:
                warnings_list.append(
                    "No usable search sources were found; facts need review."
                )
            if parsed_brief.source_urls:
                warnings_list.append(
                    "User-provided URLs were recorded but not fetched."
                )
            warnings_list.append(
                "Search excerpts are unverified; review sources before using claims."
            )
            content_runs.finish(
                run_id,
                phase_dir,
                manifest,
                brief=parsed_brief,
                sources=results,
                assets=stored_assets,
                warnings_list=warnings_list,
                status="needs_review",
            )
        except HTTPException as exc:
            content_runs.mark_failed(run_id, phase_dir, manifest, stored_assets)
            if exc.status_code in {502, 503}:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail=exc.detail,
                    headers={"X-Content-Run-ID": run_id},
                ) from exc
            raise
        except ValueError as exc:
            content_runs.discard_assets(run_id, phase_dir, stored_assets)
            content_runs.mark_failed(run_id, phase_dir, manifest)
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            content_runs.mark_failed(run_id, phase_dir, manifest, stored_assets)
            logger.error(
                "content_run_failed request_id=%s run_id=%s error_type=%s",
                http_request.state.request_id,
                run_id,
                type(exc).__name__,
            )
            raise HTTPException(
                status_code=500, detail="Content run failed; the run was saved."
            ) from exc
        finally:
            for upload in images:
                await upload.close()

        return content_run_response(run_id, manifest)

    @app.post(
        "/api/v1/content-runs/{run_id}/phase-2",
        response_model=ContentRunResponse,
        tags=["Quy trình nội dung"],
        summary="Giai đoạn 2: Lập kế hoạch sáng tạo",
        description=(
            "Tạo kế hoạch cho từng nền tảng bằng mô hình văn bản. Cần xác nhận đã "
            "duyệt giai đoạn 1 và cho phép gọi mô hình."
        ),
        responses=_provider_error_responses()
        | {
            409: {
                "model": ErrorResponse,
                "description": "Lượt xử lý chưa ở trạng thái phù hợp.",
            }
        },
    )
    async def prepare_creative_plan(
        run_id: str, payload: Phase2Request, http_request: Request
    ) -> ContentRunResponse:
        _require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        run_lock = run_locks.setdefault(run_id, asyncio.Lock())
        async with run_lock:
            stored_run = content_runs.load(run_id)
            if stored_run is None:
                raise HTTPException(status_code=404, detail="Content run not found.")
            manifest, _ = stored_run
            if manifest.get("phase") != 1 or manifest.get("status") != "needs_review":
                raise HTTPException(
                    status_code=409,
                    detail="Phase 1 must be reviewed before Phase 2.",
                )
            brief_record = content_runs.read_phase_json(
                run_id, 1, "normalized-brief.json"
            )
            sources = content_runs.read_phase_json(run_id, 1, "sources.json")
            if not isinstance(brief_record, dict) or not isinstance(sources, list):
                raise HTTPException(
                    status_code=500, detail="Stored content run is invalid."
                )
            brief = ContentBrief.model_validate(brief_record)
            manifest.setdefault("caller_intent", {})["phase_2"] = {
                "phase_1_approved": payload.approve_phase_1,
                "text_model_authorized": payload.authorize_text_model,
                "recorded_at": datetime.now(UTC).isoformat(),
            }
            content_runs.update_phase_status(run_id, manifest, 2, "phase_2_running")
            try:
                response = await _provider_call(
                    lambda: llm.ask(
                        creative_plan_prompt(brief, sources),
                        system_prompt=PLAN_SYSTEM_PROMPT,
                    ),
                    operation_name="content_run.phase_2",
                    request_id=http_request.state.request_id,
                )
                plan = parse_creative_plan(response, brief.platforms)
                required_risks = [
                    "No verified product facts were supplied.",
                    "No brand guide was supplied.",
                    "Platform export requirements are unverified.",
                ]
                plan.unresolved_risks = list(
                    dict.fromkeys([*plan.unresolved_risks, *required_risks])
                )[-25:]
                artifact = content_runs.write_phase_json(
                    run_id, 2, "creative-plan.json", plan.model_dump(mode="json")
                )
                manifest.setdefault("artifacts", []).append(artifact)
                manifest.setdefault("warnings", []).append(
                    "Creative plan is unverified and requires review."
                )
                manifest.setdefault("phase_metadata", {})["2"] = {
                    "generated_at": datetime.now(UTC).isoformat(),
                    "model": settings.llm_model,
                }
                content_runs.update_phase_status(run_id, manifest, 2, "needs_review")
            except HTTPException as exc:
                content_runs.update_phase_status(
                    run_id, manifest, 2, "failed", error_code="phase_2_failed"
                )
                raise HTTPException(
                    status_code=exc.status_code,
                    detail=exc.detail,
                    headers={"X-Content-Run-ID": run_id},
                ) from exc
            except ValueError as exc:
                content_runs.update_phase_status(
                    run_id, manifest, 2, "failed", error_code="phase_2_failed"
                )
                raise HTTPException(
                    status_code=502,
                    detail="The text provider returned an invalid creative plan.",
                    headers={"X-Content-Run-ID": run_id},
                ) from exc
            return content_run_response(run_id, manifest)

    @app.post(
        "/api/v1/content-runs/{run_id}/phase-3",
        response_model=ContentRunResponse,
        tags=["Quy trình nội dung"],
        summary="Giai đoạn 3: Tạo nội dung và ảnh",
        description=(
            "Tạo nội dung cho các nền tảng trong kế hoạch và chỉ tạo ảnh cho nền "
            "tảng đã chọn. Kết quả cần được người dùng kiểm tra."
        ),
        responses=_provider_error_responses()
        | {
            409: {
                "model": ErrorResponse,
                "description": "Lượt xử lý chưa ở trạng thái phù hợp.",
            }
        },
    )
    async def generate_content(
        run_id: str, payload: Phase3Request, http_request: Request
    ) -> ContentRunResponse:
        _require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        _require_provider_key(
            settings.image_api_key or settings.llm_api_key,
            "Image model",
            "IMAGE_API_KEY or LLM_API_KEY",
        )
        run_lock = run_locks.setdefault(run_id, asyncio.Lock())
        async with run_lock:
            stored_run = content_runs.load(run_id)
            if stored_run is None:
                raise HTTPException(status_code=404, detail="Content run not found.")
            manifest, _ = stored_run
            if manifest.get("phase") != 2 or manifest.get("status") != "needs_review":
                raise HTTPException(
                    status_code=409,
                    detail="A Phase 2 plan must be reviewed before Phase 3.",
                )
            brief_record = content_runs.read_phase_json(
                run_id, 1, "normalized-brief.json"
            )
            plan_record = content_runs.read_phase_json(run_id, 2, "creative-plan.json")
            if not isinstance(brief_record, dict) or not isinstance(plan_record, dict):
                raise HTTPException(
                    status_code=500, detail="Stored content run is invalid."
                )
            brief = ContentBrief.model_validate(brief_record)
            try:
                plan = CreativePlan.model_validate(plan_record)
            except ValidationError as exc:
                raise HTTPException(
                    status_code=500, detail="Stored creative plan is invalid."
                ) from exc
            plan_platforms = [entry.platform for entry in plan.platform_plans]
            if any(name not in plan_platforms for name in payload.image_platforms):
                raise HTTPException(
                    status_code=422,
                    detail="Image platforms must be selected from the approved plan.",
                )
            manifest.setdefault("caller_intent", {})["phase_3"] = {
                "plan_approved": payload.approve_plan,
                "provider_calls_authorized": payload.authorize_provider_calls,
                "image_platforms": payload.image_platforms,
                "recorded_at": datetime.now(UTC).isoformat(),
            }
            content_runs.update_phase_status(run_id, manifest, 3, "phase_3_running")
            try:
                response = await _provider_call(
                    lambda: llm.ask(
                        final_copy_prompt(brief, plan),
                        system_prompt=COPY_SYSTEM_PROMPT,
                    ),
                    operation_name="content_run.phase_3_copy",
                    request_id=http_request.state.request_id,
                )
                generated_copy = parse_generated_copy(response, plan_platforms)
            except (HTTPException, ValueError) as exc:
                content_runs.update_phase_status(
                    run_id, manifest, 3, "failed", error_code="phase_3_failed"
                )
                if isinstance(exc, HTTPException):
                    raise HTTPException(
                        status_code=exc.status_code,
                        detail=exc.detail,
                        headers={"X-Content-Run-ID": run_id},
                    ) from exc
                raise HTTPException(
                    status_code=502,
                    detail="The text provider returned invalid content.",
                    headers={"X-Content-Run-ID": run_id},
                ) from exc

            copy_artifact = content_runs.write_phase_json(
                run_id,
                3,
                "generated-copy.json",
                generated_copy.model_dump(mode="json"),
            )
            manifest.setdefault("phase_metadata", {})["3"] = {
                "generated_at": datetime.now(UTC).isoformat(),
                "model": settings.llm_model,
            }
            manifest.setdefault("artifacts", []).append(copy_artifact)
            images_artifact = content_runs.write_phase_json(
                run_id, 3, "generated-images.json", []
            )
            manifest["artifacts"].append(images_artifact)
            content_runs.write_manifest(run_id, manifest)
            phase_three_dir = content_runs.phase_directory(run_id, 3)
            plan_by_platform = {entry.platform: entry for entry in plan.platform_plans}
            image_records = []
            image_failed = False
            for platform in payload.image_platforms:
                image_plan = plan_by_platform[platform]
                try:
                    generated = await _provider_call(
                        lambda: images.generate(image_plan.image_prompt),
                        operation_name="content_run.phase_3_image",
                        request_id=http_request.state.request_id,
                    )
                    record = {
                        "platform": platform,
                        "prompt": image_plan.image_prompt,
                        "revised_prompt": (
                            generated.revised_prompt[:1500]
                            if generated.revised_prompt
                            else None
                        ),
                        "generated_at": datetime.now(UTC).isoformat(),
                        "model": settings.image_model,
                    }
                    if generated.b64_json:
                        if len(generated.b64_json) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
                            raise ValueError("Generated image exceeds the 10 MB limit.")
                        image_bytes = base64.b64decode(
                            generated.b64_json, validate=True
                        )
                        record.update(
                            content_runs.save_generated_image(
                                run_id, phase_three_dir, image_bytes
                            )
                        )
                        record["status"] = "saved"
                        manifest["artifacts"].append(f"phase-3/{record['path']}")
                    elif provider_url := _safe_provider_url(generated.url):
                        record.update(
                            status="provider_reference", provider_url=provider_url
                        )
                    else:
                        raise ValueError("Image provider returned no usable image.")
                except (HTTPException, ValueError, binascii.Error) as exc:
                    image_failed = True
                    record = {
                        "platform": platform,
                        "status": "failed",
                        "error_code": "image_generation_failed",
                    }
                    logger.warning(
                        "content_run_image_failed request_id=%s run_id=%s "
                        "platform=%s error_type=%s",
                        http_request.state.request_id,
                        run_id,
                        platform,
                        type(exc).__name__,
                    )
                image_records.append(record)
                content_runs.write_phase_json(
                    run_id, 3, "generated-images.json", image_records
                )
                if image_failed:
                    break

            if image_failed:
                manifest.setdefault("warnings", []).append(
                    "Some images failed; saved copy and image results were preserved."
                )
            manifest.setdefault("warnings", []).append(
                "Generated copy and images require human factual and visual review."
            )
            final_status = "partially_completed" if image_failed else "completed"
            content_runs.update_phase_status(run_id, manifest, 3, final_status)
            return content_run_response(run_id, manifest)

    @app.get(
        "/api/v1/content-runs/{run_id}/assets/{asset_id}",
        tags=["Quy trình nội dung"],
        summary="Tải ảnh đã lưu",
        description=("Tải ảnh đã tải lên hoặc ảnh được tạo và lưu trong lượt xử lý."),
        responses={404: {"model": ErrorResponse}},
    )
    async def download_content_asset(run_id: str, asset_id: str):
        stored_asset = content_runs.find_asset(run_id, asset_id)
        if stored_asset is None:
            raise HTTPException(status_code=404, detail="Content asset not found.")
        path, asset = stored_asset
        return FileResponse(
            path,
            media_type=asset["media_type"],
            filename=path.name,
        )

    @app.get(
        "/api/v1/content-runs/{run_id}",
        response_model=ContentRunResponse,
        tags=["Quy trình nội dung"],
        summary="Xem kết quả lượt xử lý",
        description=(
            "Trả về bản mô tả, trạng thái các giai đoạn, nguồn, tài nguyên và "
            "kết quả đã lưu."
        ),
    )
    async def get_content_run(run_id: str) -> ContentRunResponse:
        stored_run = content_runs.load(run_id)
        if stored_run is None:
            raise HTTPException(status_code=404, detail="Content run not found.")
        manifest, _ = stored_run
        return content_run_response(run_id, manifest)

    @app.post(
        "/api/v1/images",
        response_model=ImageResponse,
        tags=["Mô hình AI"],
        summary="Tạo một hình ảnh",
        description=(
            "Gửi mô tả đến mô hình tạo ảnh. API trả kết quả từ nhà cung cấp và "
            "không tải hoặc lưu ảnh."
        ),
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

    @app.get("/", include_in_schema=False)
    async def workbench_ui():
        index_file = WEB_DIR / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="Workbench UI not found.")
        return FileResponse(index_file)

    app.mount(
        "/assets",
        StaticFiles(directory=WEB_DIR / "assets", check_dir=False),
        name="workbench-assets",
    )
    app.mount(
        "/brand",
        StaticFiles(directory=BRAND_DIR, check_dir=False),
        name="brand-assets",
    )

    return app


app = create_app()
