import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from wiseai.features.content_workflow.router import (
    create_router as create_content_workflow_router,
)
from wiseai.features.content_workflow.service import ContentWorkflowService
from wiseai.features.images.router import create_router as create_images_router
from wiseai.features.intake.router import create_router as create_intake_router
from wiseai.features.intake.service import IntakeService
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


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    llm = LLMClient(settings)
    search = WebSearchClient(settings)
    research = ResearchService(search)
    images = ImageGenerator(settings)
    intake = IntakeService(llm)
    content_workflow = ContentWorkflowService(llm)

    app = FastAPI(
        title="API WiseAI",
        description=(
            "API chạy cục bộ để hỏi đáp bằng mô hình văn bản, tìm kiếm web, tổng hợp "
            "nghiên cứu, lập kế hoạch nội dung, soạn bản nháp và tạo hình ảnh. Khóa "
            "nhà cung cấp được cấu hình trên máy chủ."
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
                "name": "Quy trình bài đăng",
                "description": (
                    "Lập kế hoạch và soạn bản nháp theo từng yêu cầu. Kết quả và "
                    "trạng thái duyệt do giao diện giữ trong phiên hiện tại."
                ),
            },
            {
                "name": "Tiếp nhận đầu vào",
                "description": "Trích xuất và chuẩn hóa nội dung text cùng file ảnh.",
            },
        ],
    )
    app.include_router(create_qa_router(settings, llm))
    app.include_router(create_search_router(settings, search))
    app.include_router(create_research_router(settings, research))
    app.include_router(create_images_router(settings, images))
    app.include_router(create_intake_router(settings, intake))
    app.include_router(create_content_workflow_router(settings, content_workflow))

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
    async def root_page():
        index_file = WEB_DIR / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="Root page not found.")
        return FileResponse(index_file)

    app.mount(
        "/brand",
        StaticFiles(directory=BRAND_DIR, check_dir=False),
        name="brand-assets",
    )
    app.mount(
        "/static",
        StaticFiles(directory=WEB_DIR, check_dir=False, html=False),
        name="web-assets",
    )

    return app


app = create_app()
