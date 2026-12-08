from dataclasses import dataclass
from urllib.parse import urlsplit

from tavily import AsyncTavilyClient

from wiseai.settings import Settings


@dataclass(frozen=True, slots=True)
class SearchResult:
    title: str
    url: str
    content: str


class WebSearchClient:
    def __init__(self, settings: Settings):
        self._settings = settings

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        query = query.strip()
        if not query:
            raise ValueError("query must not be empty")
        if len(query) > 1000:
            raise ValueError("query must be at most 1000 characters")
        if not 1 <= max_results <= 10:
            raise ValueError("max_results must be between 1 and 10")
        if not self._settings.search_api_key:
            raise ValueError("SEARCH_API_KEY is required")

        client = AsyncTavilyClient(api_key=self._settings.search_api_key)
        try:
            response = await client.search(
                query,
                search_depth="basic",
                max_results=max_results,
                timeout=self._settings.search_timeout_seconds,
            )
        finally:
            await client.close()

        results = []
        for item in response.get("results", []):
            if not isinstance(item, dict):
                continue
            url = item.get("url", "")
            if not isinstance(url, str):
                continue
            parsed = urlsplit(url)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
            ):
                continue
            results.append(
                SearchResult(
                    title=str(item.get("title", ""))[:500],
                    url=url,
                    content=str(item.get("content", ""))[:4000],
                )
            )
        return results
