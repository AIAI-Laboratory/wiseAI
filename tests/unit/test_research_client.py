import asyncio
from datetime import UTC

import httpx
import pytest

from content_pipeline.adapters.research.client import WebSearchClient


def test_search_maps_brave_results_and_discards_unusable_entries() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "a topic"
        assert request.url.params["count"] == "5"
        assert request.headers["X-Subscription-Token"] == "test-key"
        assert request.url.params["text_decorations"] == "false"
        return httpx.Response(
            200,
            json={
                "web": {
                    "results": [
                        {
                            "title": "  Source one ",
                            "url": "https://example.test/one",
                            "description": " A useful excerpt ",
                        },
                        {
                            "title": "Missing URL",
                            "url": "javascript:alert(1)",
                            "description": "Ignore",
                        },
                        {
                            "title": "Malformed URL",
                            "url": "https://[::1",
                            "description": "Ignore",
                        },
                        {
                            "title": "Missing excerpt",
                            "url": "https://example.test/two",
                            "description": " ",
                        },
                    ]
                }
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            results = await WebSearchClient("test-key", http).search("a topic", 5)
        assert len(results) == 1
        assert results[0].title == "Source one"
        assert results[0].url == "https://example.test/one"
        assert results[0].excerpt == "A useful excerpt"
        assert results[0].source_id
        assert results[0].retrieved_at.tzinfo == UTC

    asyncio.run(run())


def test_search_fails_when_brave_returns_no_usable_sources() -> None:
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"web": {"results": []}})
            )
        ) as http:
            with pytest.raises(ValueError, match="no usable sources"):
                await WebSearchClient("test-key", http).search("topic", 5)

    asyncio.run(run())


def test_search_propagates_provider_failure() -> None:
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, json={"error": "unavailable"})
            )
        ) as http:
            with pytest.raises(httpx.HTTPStatusError):
                await WebSearchClient("test-key", http).search("topic", 5)

    asyncio.run(run())
