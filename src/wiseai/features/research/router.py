from fastapi import APIRouter, Request

from wiseai.features.common import (
    SearchResultResponse,
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.research.schemas import ResearchRequest, ResearchResponse


def create_router(settings, research) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/v1/research",
        response_model=ResearchResponse,
        tags=["Nghiên cứu"],
        summary="Tìm nguồn và tổng hợp câu trả lời",
        description=(
            "Tìm trên web rồi dùng mô hình văn bản để tổng hợp câu trả lời kèm nguồn. "
            "Trích dẫn do mô hình tạo ra chưa được kiểm chứng tự động."
        ),
        responses=provider_error_responses(),
    )
    async def research_question(payload: ResearchRequest, http_request: Request):
        require_provider_key(settings.search_api_key, "Web search", "SEARCH_API_KEY")
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        report = await provider_call(
            lambda: research.research(payload.query, max_results=payload.max_results),
            operation_name="research.research",
            request_id=http_request.state.request_id,
        )
        return ResearchResponse(
            answer=report.answer,
            sources=[
                SearchResultResponse(title=s.title, url=s.url, content=s.content)
                for s in report.sources
            ],
        )

    return router
