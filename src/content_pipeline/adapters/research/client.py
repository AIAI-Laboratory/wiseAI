from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from content_pipeline.domain.contracts import ResearchSource

_SEARCH_TIMEOUT_SECONDS = 10.0
_SEARCH_URL = "https://api.exa.ai/search"


class WebSearchClient:
    def __init__(
        self, api_key: str, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._api_key = api_key.strip()
        self._http_client = http_client

    async def search(self, query: str, limit: int) -> Sequence[ResearchSource]:
        if not self._api_key:
            raise ValueError("EXA_API_KEY must be configured")
        if not query.strip():
            raise ValueError("research query must not be blank")
        if not 1 <= limit <= 20:
            raise ValueError("search limit must be between 1 and 20")

        payload = {
            "query": query.strip(),
            "numResults": limit,
            "type": "lite",
            "contents": {"highlights": True},
        }
        headers = {"x-api-key": self._api_key}
        if self._http_client is None:
            async with httpx.AsyncClient(timeout=_SEARCH_TIMEOUT_SECONDS) as client:
                response = await client.post(_SEARCH_URL, json=payload, headers=headers)
        else:
            response = await self._http_client.post(
                _SEARCH_URL, json=payload, headers=headers
            )
        response.raise_for_status()
        response_payload = response.json()
        results = (
            response_payload.get("results", [])
            if isinstance(response_payload, dict)
            else []
        )
        if not isinstance(results, list):
            results = []
        retrieved_at = datetime.now(UTC)
        sources = [
            source
            for index, entry in enumerate(results, start=1)
            if (source := self._map_result(entry, index, retrieved_at)) is not None
        ]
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
        highlights = entry.get("highlights")
        excerpt = (
            " ".join(
                item.strip()
                for item in highlights
                if isinstance(item, str) and item.strip()
            )
            if isinstance(highlights, list)
            else ""
        )
        if not isinstance(title, str) or not title.strip():
            return None
        if not isinstance(url, str) or not url.strip():
            return None
        if not excerpt:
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
                source_id=f"exa-{index}",
                title=title.strip(),
                url=url.strip(),
                excerpt=excerpt.strip(),
                retrieved_at=retrieved_at,
            )
        except ValidationError:
            return None
