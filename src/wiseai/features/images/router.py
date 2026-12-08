from fastapi import APIRouter, Request

from wiseai.features.common import (
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.images.schemas import ImageRequest, ImageResponse


def create_router(settings, images) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/v1/images",
        response_model=ImageResponse,
        tags=["Tạo ảnh"],
        summary="Tạo một hình ảnh",
        description=(
            "Gửi mô tả đến mô hình tạo ảnh. API trả kết quả từ nhà cung cấp và "
            "không tải hoặc lưu ảnh."
        ),
        responses=provider_error_responses(),
    )
    async def generate_image(payload: ImageRequest, http_request: Request):
        require_provider_key(
            settings.image_api_key or settings.llm_api_key,
            "Image model",
            "IMAGE_API_KEY or LLM_API_KEY",
        )
        image = await provider_call(
            lambda: images.generate(payload.prompt),
            operation_name="images.generate",
            request_id=http_request.state.request_id,
        )
        return ImageResponse(
            image_url=image.url,
            image_base64=image.b64_json,
            revised_prompt=image.revised_prompt,
        )

    return router
