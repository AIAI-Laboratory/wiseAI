from fastapi import APIRouter, Request

from wiseai.features.common import (
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.qa.schemas import AnswerResponse, QuestionRequest


def create_router(settings, llm) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/v1/qa",
        response_model=AnswerResponse,
        tags=["Hỏi đáp"],
        summary="Đặt câu hỏi cho mô hình văn bản",
        description=(
            "Gửi câu hỏi đến mô hình đã cấu hình. API không tìm trên web và "
            "không lưu lịch sử hội thoại."
        ),
        responses=provider_error_responses(),
    )
    async def answer_question(payload: QuestionRequest, http_request: Request):
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        answer = await provider_call(
            lambda: llm.ask(payload.question),
            operation_name="llm.ask",
            request_id=http_request.state.request_id,
        )
        return AnswerResponse(answer=answer)

    return router
