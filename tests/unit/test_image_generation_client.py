import asyncio
import base64
from io import BytesIO
from types import SimpleNamespace
from typing import Any

from PIL import Image

from content_pipeline.adapters.images.client import LiteLLMImageClient


def test_image_generation_sends_reference_url_and_returns_valid_image() -> None:
    output = BytesIO()
    Image.new("RGB", (1024, 1024), "red").save(output, format="PNG")
    source = output.getvalue()
    calls = []

    async def generate(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return SimpleNamespace(
            data=[SimpleNamespace(b64_json=base64.b64encode(source).decode())]
        )

    client = LiteLLMImageClient(
        SimpleNamespace(images=SimpleNamespace(generate=generate))
    )
    result = asyncio.run(
        client.generate_from_reference(source, "image/png", "Create a red image")
    )

    assert calls[0]["model"] == "content-image"
    assert calls[0]["extra_body"]["image_url"] == (
        "data:image/png;base64," + base64.b64encode(source).decode()
    )
    assert calls[0]["prompt"] == (
        "Create a new image using the supplied image as a visual reference. "
        "Create a red image"
    )
    assert calls[0]["n"] == 1
    with Image.open(BytesIO(result)) as image:
        assert image.size == (1024, 1024)
