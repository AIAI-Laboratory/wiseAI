from fastapi import APIRouter, Request

from wiseai.features.common import (
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.search.schemas import (
    SearchRequest,
    SearchResponse,
    SearchResultResponse,
)


def create_router(settings, search) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/v1/search",
        response_model=SearchResponse,
        tags=["Tìm kiếm web"],
        summary="Tìm thông tin trên web",
        description=(
            "Trả về các trích đoạn kết quả tìm kiếm, không tải toàn bộ trang web."
        ),
        responses=provider_error_responses(),
    )
    async def search_web(payload: SearchRequest, http_request: Request):
        require_provider_key(settings.search_api_key, "Web search", "SEARCH_API_KEY")
        results = await provider_call(
            lambda: search.search(payload.query, max_results=payload.max_results),
            operation_name="search.search",
            request_id=http_request.state.request_id,
        )
        return SearchResponse(
            results=[
                SearchResultResponse(
                    title=item.title, url=item.url, content=item.content
                )
                for item in results
            ]
        )

    return router
