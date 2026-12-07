import asyncio
import json
from datetime import UTC

import httpx
import pytest

from content_pipeline.adapters.research.client import WebSearchClient


def test_search_maps_exa_results_and_discards_unusable_entries() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.exa.ai/search"
        assert request.headers["x-api-key"] == "test-key"
        assert json.loads(request.content) == {
            "query": "a topic",
            "numResults": 5,
            "type": "lite",
            "contents": {"highlights": True},
        }
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "  Source one ",
                        "url": "https://example.test/one",
                        "highlights": [" A useful excerpt ", "Additional context"],
                    },
                    {
                        "title": "Missing URL",
                        "url": "javascript:alert(1)",
                        "highlights": ["Ignore"],
                    },
                    {
                        "title": "Malformed URL",
                        "url": "https://[::1",
                        "highlights": ["Ignore"],
                    },
                    {
                        "title": "Missing excerpt",
                        "url": "https://example.test/two",
                        "highlights": [],
                    },
                ]
            },
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            results = await WebSearchClient("test-key", http).search("a topic", 5)
        assert len(results) == 1
        assert results[0].title == "Source one"
        assert results[0].url == "https://example.test/one"
        assert results[0].excerpt == "A useful excerpt Additional context"
        assert results[0].source_id == "exa-1"
        assert results[0].retrieved_at.tzinfo == UTC

    asyncio.run(run())


def test_search_requires_key_without_sending_request() -> None:
    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: pytest.fail("request must not be sent without a key")
            )
        ) as http:
            with pytest.raises(ValueError, match="EXA_API_KEY must be configured"):
                await WebSearchClient("", http).search("topic", 5)

    asyncio.run(run())


@pytest.mark.parametrize("results", [[], "invalid"])
def test_search_fails_when_exa_returns_no_usable_sources(results: object) -> None:
    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"results": results})
            )
        ) as http:
            with pytest.raises(ValueError, match="no usable sources"):
                await WebSearchClient("test-key", http).search("topic", 5)

    asyncio.run(run())


def test_search_propagates_provider_failure() -> None:
    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, json={"error": "unavailable"})
            )
        ) as http:
            with pytest.raises(httpx.HTTPStatusError):
                await WebSearchClient("test-key", http).search("topic", 5)

    asyncio.run(run())


@pytest.mark.parametrize(("query", "limit"), [(" ", 5), ("topic", 0), ("topic", 21)])
def test_search_validates_query_and_result_limit(query: str, limit: int) -> None:
    with pytest.raises(ValueError):
        asyncio.run(WebSearchClient("test-key").search(query, limit))
