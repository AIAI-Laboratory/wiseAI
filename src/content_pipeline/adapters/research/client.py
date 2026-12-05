from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from content_pipeline.domain.contracts import ResearchSource


class WebSearchClient:
    def __init__(
        self, api_key: str, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._api_key = api_key.strip()
        self._http_client = http_client

    async def search(self, query: str, limit: int) -> Sequence[ResearchSource]:
        if not self._api_key:
            raise ValueError("BRAVE_SEARCH_API_KEY must be configured")
        if not query.strip():
            raise ValueError("research query must not be blank")
        if not 1 <= limit <= 20:
            raise ValueError("search limit must be between 1 and 20")

        params: dict[str, str | int] = {
            "q": query,
            "count": limit,
            "text_decorations": "false",
        }
        headers = {"X-Subscription-Token": self._api_key}
        if self._http_client is None:
            async with httpx.AsyncClient(
                base_url="https://api.search.brave.com",
                timeout=20.0,
            ) as client:
                response = await client.get(
                    "/res/v1/web/search", params=params, headers=headers
                )
        else:
            response = await self._http_client.get(
                "https://api.search.brave.com/res/v1/web/search",
                params=params,
                headers=headers,
            )
        response.raise_for_status()
        payload = response.json()
        web = payload.get("web") if isinstance(payload, dict) else None
        results = web.get("results", []) if isinstance(web, dict) else []
        retrieved_at = datetime.now(UTC)
        sources: list[ResearchSource] = []
        for index, entry in enumerate(results, start=1):
            source = self._map_result(entry, index, retrieved_at)
            if source is not None:
                sources.append(source)
        if not sources:
            raise ValueError("web search returned no usable sources")
        return sources

    @staticmethod
    def _map_result(
        entry: Any, index: int, retrieved_at: datetime
    ) -> ResearchSource | None:
        if not isinstance(entry, dict):
            return None
        title = entry.get("title")
        url = entry.get("url")
        excerpt = entry.get("description")
        if not isinstance(title, str) or not title.strip():
            return None
        if not isinstance(url, str) or not url.strip():
            return None
        if not isinstance(excerpt, str) or not excerpt.strip():
            return None
        try:
            parsed = urlsplit(url.strip())
            _ = parsed.port
        except ValueError:
            return None
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        try:
            return ResearchSource(
                source_id=f"brave-{index}",
                title=title.strip(),
                url=url.strip(),
                excerpt=excerpt.strip(),
                retrieved_at=retrieved_at,
            )
        except ValidationError:
            return None
