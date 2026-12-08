import asyncio
import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from weakref import WeakValueDictionary

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from wiseai.features.content_runs.router import (
    create_router as create_content_runs_router,
)
from wiseai.features.content_runs.store import MAX_REQUEST_BYTES, ContentRunStore
from wiseai.features.images.router import create_router as create_images_router
from wiseai.features.qa.router import create_router as create_qa_router
from wiseai.features.research.router import create_router as create_research_router
from wiseai.features.research.service import ResearchService
from wiseai.features.search.router import create_router as create_search_router
from wiseai.providers.images import ImageGenerator
from wiseai.providers.llm import LLMClient
from wiseai.providers.search import WebSearchClient
from wiseai.settings import Settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)
PROJECT_DIR = Path(__file__).resolve().parents[2]
WEB_DIR = PROJECT_DIR / "web"
BRAND_DIR = PROJECT_DIR / "assets" / "brand"


class HealthResponse(BaseModel):
    status: str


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
                "name": "Hỏi đáp",
                "description": "Gửi câu hỏi đến mô hình văn bản đã cấu hình.",
            },
            {
                "name": "Tạo ảnh",
                "description": "Tạo ảnh bằng mô hình đã cấu hình.",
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
    app.include_router(create_qa_router(settings, llm))
    app.include_router(create_search_router(settings, search))
    app.include_router(create_research_router(settings, research))
    app.include_router(create_images_router(settings, images))
    app.include_router(
        create_content_runs_router(
            settings, llm, search, images, content_runs, run_locks
        )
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
        tags=["Trạng thái API"],
        summary="Kiểm tra API đang hoạt động",
        description="Chỉ kiểm tra tiến trình API, không gọi dịch vụ bên ngoài.",
    )
    async def health() -> HealthResponse:
        return HealthResponse(status="ok")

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
