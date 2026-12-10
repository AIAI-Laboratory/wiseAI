from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from wiseai import llm
from wiseai.llm import LLMClient
from wiseai.settings import Settings


@pytest.mark.asyncio
async def test_ask_uses_configured_litellm_endpoint(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = AsyncMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="  answer  "))]
        )
    )
    monkeypatch.setattr(llm.litellm, "acompletion", call)

    answer = await LLMClient(settings).ask("question", system_prompt="system")

    assert answer == "answer"
    await_args = call.await_args
    assert await_args is not None
    assert await_args.kwargs["model"] == "openai/test-chat"
    assert await_args.kwargs["api_key"] == "test-llm-key"
    assert await_args.kwargs["base_url"] == "https://llm.test/v1"
    assert await_args.kwargs["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "question"},
    ]


@pytest.mark.asyncio
async def test_ask_with_image_sends_multimodal_content(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = AsyncMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="description"))]
        )
    )
    monkeypatch.setattr(llm.litellm, "acompletion", call)

    answer = await LLMClient(settings).ask_with_image(
        "Describe this", "data:image/png;base64,aGVsbG8=", system_prompt="system"
    )

    assert answer == "description"
    await_args = call.await_args
    assert await_args is not None
    assert await_args.kwargs["messages"] == [
        {"role": "system", "content": "system"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Describe this"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,aGVsbG8="},
                },
            ],
        },
    ]


@pytest.mark.asyncio
async def test_ask_requires_key_before_network_call(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = AsyncMock()
    monkeypatch.setattr(llm.litellm, "acompletion", call)

    with pytest.raises(ValueError, match="LLM_API_KEY is required"):
        await LLMClient(replace(settings, llm_api_key=None)).ask("question")

    call.assert_not_awaited()


@pytest.mark.asyncio
async def test_ask_rejects_blank_question(settings: Settings) -> None:
    with pytest.raises(ValueError, match="question must not be empty"):
        await LLMClient(settings).ask("  ")
