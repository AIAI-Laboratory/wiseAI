from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import wiseai.providers.images as images_module
from wiseai.providers.images import ImageGenerator
from wiseai.settings import Settings


@pytest.mark.asyncio
async def test_generate_uses_image_model_and_returns_provider_output(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = AsyncMock(
        return_value=SimpleNamespace(
            data=[
                SimpleNamespace(
                    url="https://images.example/generated.png",
                    b64_json=None,
                    revised_prompt="revised",
                )
            ]
        )
    )
    monkeypatch.setattr(images_module.litellm, "aimage_generation", call)

    image = await ImageGenerator(settings).generate(" a cat ")

    assert image.url == "https://images.example/generated.png"
    assert image.revised_prompt == "revised"
    call_args = call.await_args
    assert call_args is not None
    assert call_args.kwargs["model"] == "openai/test-image"
    assert call_args.kwargs["api_key"] == "test-image-key"
    assert call_args.kwargs["api_base"] == "https://images.test/v1"
    assert call_args.kwargs["prompt"] == "a cat"


@pytest.mark.asyncio
async def test_generate_falls_back_to_llm_key(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = AsyncMock(
        return_value=SimpleNamespace(
            data=[
                SimpleNamespace(
                    url="https://images.example/out.png",
                    b64_json=None,
                    revised_prompt=None,
                )
            ]
        )
    )
    monkeypatch.setattr(images_module.litellm, "aimage_generation", call)

    await ImageGenerator(replace(settings, image_api_key=None)).generate("a cat")

    call_args = call.await_args
    assert call_args is not None
    assert call_args.kwargs["api_key"] == "test-llm-key"


@pytest.mark.asyncio
async def test_generate_requires_key(settings: Settings) -> None:
    settings = replace(settings, image_api_key=None, llm_api_key=None)
    with pytest.raises(ValueError, match="IMAGE_API_KEY or LLM_API_KEY"):
        await ImageGenerator(settings).generate("a cat")
