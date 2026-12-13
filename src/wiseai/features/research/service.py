from dataclasses import dataclass

from wiseai.providers.search import SearchResult, WebSearchClient


@dataclass(frozen=True, slots=True)
class ResearchReport:
    answer: str
    sources: tuple[SearchResult, ...]


class ResearchService:
    def __init__(self, search: WebSearchClient):
        self._search = search

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        return await self._search.search(query, max_results=max_results)

    async def research(self, query: str, *, max_results: int = 5) -> ResearchReport:
        sources = await self.search(query, max_results=max_results)
        answer = (
            "Không tìm thấy nguồn tham khảo."
            if not sources
            else "Các trích đoạn tìm kiếm bên dưới được giữ nguyên từ nhà cung cấp. "
            "Hãy mở nguồn để đối chiếu; API không xác minh nội dung."
        )
        return ResearchReport(answer=answer, sources=tuple(sources))
