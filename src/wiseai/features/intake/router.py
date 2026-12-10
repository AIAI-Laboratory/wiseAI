import asyncio
from typing import cast
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile

from wiseai.features.common import (
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.intake.schemas import (
    FileIntakeResponse,
    NormalizationRequest,
    NormalizationResponse,
    SourceExtraction,
    SourceType,
    TextIntakeRequest,
)
from wiseai.features.intake.service import (
    IntakeService,
    image_data_url,
    safe_source_name,
    validate_image,
)

MAX_FILES = 10
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = 25 * 1024 * 1024


async def extract_uploaded_source(
    source_id: str,
    source_name: str,
    source_type: SourceType,
    file_bytes: bytes,
    intake: IntakeService,
    request_id: str,
) -> SourceExtraction:
    if source_type == "unknown":
        return SourceExtraction(
            source_id=source_id,
            source_name=source_name,
            source_type="unknown",
            content="",
            status="rejected",
            error="Unsupported file type. Accepted types: TXT, MD, PNG, JPEG.",
        )
    if not file_bytes:
        return SourceExtraction(
            source_id=source_id,
            source_name=source_name,
            source_type=source_type,
            content="",
            status="rejected",
            error="File is empty.",
        )

    try:
        if source_type in {"text", "markdown"}:
            source_text = file_bytes.decode("utf-8-sig")
            if len(source_text) > 50_000:
                raise ValueError("Text file exceeds the 50,000 character limit.")
            extracted_content = await provider_call(
                lambda: intake.extract_text(source_name, source_text),
                operation_name="intake.extract_text",
                request_id=request_id,
            )
        else:
            media_type = await asyncio.to_thread(validate_image, file_bytes)
            extracted_content = await provider_call(
                lambda: intake.extract_image(
                    source_name, image_data_url(file_bytes, media_type)
                ),
                operation_name="intake.extract_image",
                request_id=request_id,
            )
    except HTTPException:
        return SourceExtraction(
            source_id=source_id,
            source_name=source_name,
            source_type=source_type,
            content="",
            status="failed",
            error="The configured model could not process this file.",
        )
    except (UnicodeDecodeError, ValueError):
        return SourceExtraction(
            source_id=source_id,
            source_name=source_name,
            source_type=source_type,
            content="",
            status="rejected",
            error=(
                "File content is invalid, unsupported, or exceeds the allowed limits."
            ),
        )

    return SourceExtraction(
        source_id=source_id,
        source_name=source_name,
        source_type=source_type,
        content=extracted_content,
        status="completed",
    )


def create_router(settings, intake: IntakeService) -> APIRouter:
    """Register stateless intake endpoints used before content generation."""
    router = APIRouter()

    @router.post(
        "/api/v1/intake/text",
        response_model=SourceExtraction,
        tags=["Tiếp nhận đầu vào"],
        summary="Trích xuất thông tin từ văn bản thô",
        description=(
            "Gửi văn bản copy, ghi chú hoặc bản nháp tới model văn bản để trích "
            "xuất nội dung hữu ích. Kết quả vẫn cần người dùng xác nhận."
        ),
        responses=provider_error_responses(),
    )
    async def extract_text(payload: TextIntakeRequest, http_request: Request):
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        extracted_content = await provider_call(
            lambda: intake.extract_text(payload.source_name, payload.text),
            operation_name="intake.extract_text",
            request_id=http_request.state.request_id,
        )
        return SourceExtraction(
            source_id=uuid4().hex,
            source_name=payload.source_name,
            source_type="text",
            content=extracted_content,
            status="completed",
        )

    @router.post(
        "/api/v1/intake/files",
        response_model=FileIntakeResponse,
        tags=["Tiếp nhận đầu vào"],
        summary="Trích xuất nội dung từ file",
        description=(
            "Nhận tối đa 10 file TXT, MD, PNG hoặc JPEG. Văn bản và ảnh được gửi "
            "tới model đã cấu hình để trích xuất; kết quả được trả riêng từng file."
        ),
        responses={
            **provider_error_responses(),
            400: {"description": "Multipart sai định dạng hoặc vượt 10 file."},
            413: {"description": "Vượt giới hạn dung lượng file hoặc tổng dung lượng."},
            422: {"description": "Không có file hợp lệ trong request."},
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "files": {
                                    "type": "array",
                                    "items": {"type": "string", "format": "binary"},
                                }
                            },
                            "required": ["files"],
                        }
                    }
                },
            }
        },
    )
    async def extract_files(http_request: Request):
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        form = await http_request.form(
            max_files=MAX_FILES,
            max_fields=0,
            max_part_size=MAX_FILE_BYTES,
        )
        raw_uploads = form.getlist("files")
        if not raw_uploads or any(
            not isinstance(upload, UploadFile) for upload in raw_uploads
        ):
            raise HTTPException(
                status_code=422, detail="At least one uploaded file is required."
            )
        uploads = cast(list[UploadFile], raw_uploads)

        pending_sources: list[tuple[str, str, SourceType, bytes]] = []
        total_bytes = 0
        for upload in uploads:
            source_id = uuid4().hex
            source_name = safe_source_name(upload.filename)
            remaining_request_bytes = MAX_REQUEST_BYTES - total_bytes
            read_limit = min(MAX_FILE_BYTES, remaining_request_bytes)
            file_bytes = await upload.read(read_limit + 1)
            await upload.close()
            if len(file_bytes) > MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail="A file exceeds 10 MB.")
            if len(file_bytes) > remaining_request_bytes:
                raise HTTPException(
                    status_code=413, detail="Request exceeds the 25 MB limit."
                )
            total_bytes += len(file_bytes)

            suffix = source_name.rsplit(".", maxsplit=1)[-1].lower()
            if suffix == "md":
                source_type: SourceType = "markdown"
            elif suffix == "txt":
                source_type = "text"
            elif suffix in {"png", "jpg", "jpeg"}:
                source_type = "image"
            else:
                source_type = "unknown"
            pending_sources.append(
                (source_id, source_name, source_type, file_bytes)
            )

        sources = await asyncio.gather(
            *(
                extract_uploaded_source(
                    source_id,
                    source_name,
                    source_type,
                    file_bytes,
                    intake,
                    http_request.state.request_id,
                )
                for source_id, source_name, source_type, file_bytes in pending_sources
            )
        )
        return FileIntakeResponse(sources=sources)

    @router.post(
        "/api/v1/intake/normalize",
        response_model=NormalizationResponse,
        tags=["Tiếp nhận đầu vào"],
        summary="Chuẩn hóa nội dung đã trích xuất",
        description=(
            "Tổng hợp các nguồn đã trích xuất thành cấu trúc sản phẩm, điểm chính, "
            "bản nháp, claim cần kiểm tra, thông tin thiếu và mâu thuẫn."
        ),
        responses=provider_error_responses(),
    )
    async def normalize_sources(
        payload: NormalizationRequest, http_request: Request
    ):
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        normalized_input = await provider_call(
            lambda: intake.normalize(payload.sources),
            operation_name="intake.normalize",
            request_id=http_request.state.request_id,
        )
        return NormalizationResponse(normalized_input=normalized_input)

    return router
