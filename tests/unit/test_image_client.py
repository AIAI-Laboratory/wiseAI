import base64
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from content_pipeline.adapters.images.client import (
    ImageResponseError,
    LiteLLMImageClient,
)


def _png_bytes(size: tuple[int, int]) -> bytes:
    buffer = BytesIO()
    with Image.new("RGB", size, color="red") as image:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_generate_resizes_provider_image_to_requested_size() -> None:
    class Images:
        async def generate(self, **kwargs: Any) -> SimpleNamespace:
            self.kwargs = kwargs
            image = _png_bytes((1536, 1024))
            return SimpleNamespace(
                data=[SimpleNamespace(b64_json=base64.b64encode(image).decode())]
            )

    images = Images()
    client = LiteLLMImageClient(SimpleNamespace(images=images))
    generated = await client.generate("content-image", "prompt", 1, "1024x1024")
    with Image.open(BytesIO(generated[0].content)) as image:
        assert image.size == (1024, 1024)
        assert image.format == "PNG"
    assert generated[0].crop_applied
    assert images.kwargs == {
        "model": "content-image",
        "prompt": "prompt",
        "n": 1,
        "size": "1024x1024",
        "quality": "high",
    }


@pytest.mark.asyncio
async def test_generate_preserves_supported_custom_dimensions() -> None:
    class Images:
        async def generate(self, **kwargs: Any) -> SimpleNamespace:
            self.kwargs = kwargs
            image = _png_bytes((1536, 1024))
            return SimpleNamespace(
                data=[SimpleNamespace(b64_json=base64.b64encode(image).decode())]
            )

    images = Images()
    client = LiteLLMImageClient(SimpleNamespace(images=images))
    generated = await client.generate("content-image", "prompt", 1, "1280x800")
    with Image.open(BytesIO(generated[0].content)) as image:
        assert image.size == (1280, 800)
    assert images.kwargs["size"] == "1280x800"
    assert images.kwargs["quality"] == "high"


@pytest.mark.asyncio
async def test_generate_rejects_upscaling_below_requested_1440p() -> None:
    class Images:
        kwargs: dict[str, Any]

        async def generate(self, **kwargs: Any) -> SimpleNamespace:
            self.kwargs = kwargs
            image = _png_bytes((1536, 1024))
            return SimpleNamespace(
                data=[SimpleNamespace(b64_json=base64.b64encode(image).decode())]
            )

    images = Images()
    client = LiteLLMImageClient(SimpleNamespace(images=images))
    with pytest.raises(ImageResponseError, match="refusing to upscale"):
        await client.generate("content-image", "prompt", 1, "2560x1440")
    assert images.kwargs["size"] == "2560x1440"
    assert images.kwargs["quality"] == "high"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        [SimpleNamespace(b64_json=None)],
        [SimpleNamespace(b64_json="!!!")],
        [SimpleNamespace(b64_json=base64.b64encode(b"not an image").decode())],
    ],
)
async def test_invalid_image_response_fails(data: Any) -> None:
    client = LiteLLMImageClient(
        SimpleNamespace(images=SimpleNamespace(generate=lambda **_: _result(data)))
    )
    with pytest.raises(ImageResponseError):
        await client.generate("content-image", "prompt", 1, "1024x1024")


async def _result(data: Any) -> SimpleNamespace:
    return SimpleNamespace(data=data)
