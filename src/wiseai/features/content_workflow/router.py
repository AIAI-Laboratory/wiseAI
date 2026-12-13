from fastapi import APIRouter, Request

from wiseai.features.common import (
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.content_workflow.schemas import (
    ContentDraftRequest,
    ContentPlanRequest,
    CreativePlan,
    PostDraft,
)


def create_router(settings, content_workflow) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/v1/content/plan",
        response_model=CreativePlan,
        tags=["Quy trình bài đăng"],
        summary="Lập kế hoạch sáng tạo",
        description=(
            "Lập kế hoạch cho một nền tảng từ brief và nguồn đã duyệt. Kết quả không "
            "được lưu trên máy chủ; người dùng cần kiểm tra trước khi duyệt."
        ),
        responses=provider_error_responses(),
    )
    async def create_content_plan(
        payload: ContentPlanRequest, http_request: Request
    ) -> CreativePlan:
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        return await provider_call(
            lambda: content_workflow.create_plan(payload),
            operation_name="content.plan",
            request_id=http_request.state.request_id,
        )

    @router.post(
        "/api/v1/content/draft",
        response_model=PostDraft,
        tags=["Quy trình bài đăng"],
        summary="Soạn bản nháp bài đăng",
        description=(
            "Soạn caption và nội dung ảnh từ brief cùng kế hoạch do client gửi. "
            "Endpoint không đăng bài và không lưu trạng thái duyệt."
        ),
        responses=provider_error_responses(),
    )
    async def create_post_draft(
        payload: ContentDraftRequest, http_request: Request
    ) -> PostDraft:
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        return await provider_call(
            lambda: content_workflow.create_draft(payload),
            operation_name="content.draft",
            request_id=http_request.state.request_id,
        )

    return router
