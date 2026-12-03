import asyncio
import base64
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from content_pipeline.adapters.images.client import LiteLLMImageClient


@pytest.mark.parametrize("mode", ["reference", "edit"])
def test_image_edit_sends_source_and_returns_valid_image(mode):
    output = BytesIO()
    Image.new("RGB", (2, 2), "red").save(output, format="PNG")
    source = output.getvalue()
    calls = []

    async def edit(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            data=[SimpleNamespace(b64_json=base64.b64encode(source).decode())]
        )

    client = LiteLLMImageClient(SimpleNamespace(images=SimpleNamespace(edit=edit)))
    result = asyncio.run(client.edit_image(source, "image/png", "change it", mode))
    assert calls[0]["image"] == ("reference", source, "image/png")
    assert calls[0]["model"] == "content-image"
    assert calls[0]["prompt"].endswith("change it")
    with Image.open(BytesIO(result)) as image:
        assert image.size == (1024, 1024)
