import asyncio
import json

import httpx
import pytest
from openai import AsyncOpenAI

from content_pipeline.adapters.llm.client import LiteLLMProxyClient
from content_pipeline.settings import Settings


def test_from_settings_rejects_missing_or_blank_api_key() -> None:
    for api_key in ("", "   "):
        with pytest.raises(
            ValueError, match="LiteLLM Proxy API key must be configured"
        ):
            LiteLLMProxyClient.from_settings(Settings(proxy_api_key=api_key))


def test_from_settings_uses_configured_proxy_url_and_key(monkeypatch) -> None:
    configured: dict[str, object] = {}

    class RecordingAsyncOpenAI:
        def __init__(self, *, base_url: str, api_key: str) -> None:
            configured["base_url"] = base_url
            configured["api_key"] = api_key

    monkeypatch.setattr(
        "content_pipeline.adapters.llm.client.AsyncOpenAI", RecordingAsyncOpenAI
    )

    LiteLLMProxyClient.from_settings(
        Settings(
            proxy_url="http://proxy.example.test/v1",
            proxy_api_key="configured-key",
        )
    )

    assert configured == {
        "base_url": "http://proxy.example.test/v1",
        "api_key": "configured-key",
    }


def test_complete_sends_model_alias_to_proxy() -> None:
    request_details: dict[str, object] = {}
    response_body = {
        "object": "chat.completion",
        "created": 1,
        "model": "alias-from-proxy",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "local result"},
                "finish_reason": "stop",
            }
        ],
    }

    def handle_request(request: httpx.Request) -> httpx.Response:
        request_details["path"] = request.url.path
        request_details["body"] = json.loads(request.content)
        return httpx.Response(200, json=response_body)

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle_request)
        ) as http_client:
            async with AsyncOpenAI(
                api_key="test-only",
                base_url="http://proxy.test/v1",
                http_client=http_client,
            ) as openai_client:
                adapter = LiteLLMProxyClient(openai_client)
                result = await adapter.complete(
                    "alias-from-proxy",
                    [{"role": "user", "content": "hello"}],
                )

        assert request_details["path"] == "/v1/chat/completions"
        assert request_details["body"]["model"] == "alias-from-proxy"
        assert request_details["body"]["response_format"] == {"type": "json_object"}
        assert result.choices[0].message.content == "local result"
        assert result.model == "alias-from-proxy"

    asyncio.run(run())


def test_check_proxy_lists_models() -> None:
    request_path: str | None = None

    def handle_request(request: httpx.Request) -> httpx.Response:
        nonlocal request_path
        request_path = request.url.path
        return httpx.Response(200, json={"object": "list", "data": []})

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle_request)
        ) as http_client:
            async with AsyncOpenAI(
                api_key="test-only",
                base_url="http://proxy.test/v1",
                http_client=http_client,
            ) as openai_client:
                await LiteLLMProxyClient(openai_client).check_proxy()

    asyncio.run(run())
    assert request_path == "/v1/models"
