import base64
import binascii
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from openai import AsyncOpenAI, NotFoundError
from PIL import Image, ImageOps

from content_pipeline.settings import Settings


class ImageResponseError(ValueError):
    """The proxy returned an unusable image response."""


class ImageEditUnavailableError(ImageResponseError):
    """The proxy or selected model does not expose image editing."""


@dataclass(frozen=True)
class GeneratedImage:
    content: bytes
    crop_applied: bool


def _source_size(size: str) -> str:
    try:
        width, height = (int(value) for value in size.split("x"))
    except ValueError as exc:
        raise ImageResponseError("Requested image size must use WIDTHxHEIGHT") from exc
    if width <= 0 or height <= 0:
        raise ImageResponseError("Requested image dimensions must be positive")
    pixels = width * height
    ratio = max(width, height) / min(width, height)
    if (
        width % 16 == 0
        and height % 16 == 0
        and ratio <= 3
        and 655_360 <= pixels <= 8_294_400
    ):
        return size
    target_ratio = width / height
    return min(
        ("1024x1024", "1536x1024", "1024x1536"),
        key=lambda candidate: abs(
            target_ratio - int(candidate.split("x")[0]) / int(candidate.split("x")[1])
        ),
    )


def _fit_image_size(image_bytes: bytes, size: str) -> tuple[bytes, bool]:
    try:
        width, height = (int(value) for value in size.split("x"))
    except ValueError as exc:
        raise ImageResponseError("Requested image size must use WIDTHxHEIGHT") from exc
    if width <= 0 or height <= 0:
        raise ImageResponseError("Requested image dimensions must be positive")

    target_size = (width, height)
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            crop_applied = image.width * height != image.height * width
            if image.format == "PNG" and image.size == target_size:
                return image_bytes, False

            fitted = ImageOps.fit(
                image,
                target_size,
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
            try:
                output = BytesIO()
                fitted.save(output, format="PNG")
                return output.getvalue(), crop_applied
            finally:
                fitted.close()
    except (OSError, ValueError) as exc:
        raise ImageResponseError("Image response contains invalid image data") from exc


class LiteLLMImageClient:
    def __init__(self, client: Any) -> None:
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> "LiteLLMImageClient":
        api_key = settings.proxy_api_key.strip()
        if not api_key:
            raise ValueError("LiteLLM Proxy API key must be configured")
        return cls(AsyncOpenAI(base_url=settings.proxy_url, api_key=api_key))

    async def generate(
        self, model_alias: str, prompt: str, n: int, size: str
    ) -> Sequence[GeneratedImage]:
        response = await self._client.images.generate(
            model=model_alias, prompt=prompt, n=n, size=_source_size(size)
        )
        data = getattr(response, "data", None)
        if not data:
            raise ImageResponseError("Image response contains no data")
        decoded: list[GeneratedImage] = []
        for item in data:
            value = getattr(item, "b64_json", None)
            if not isinstance(value, str) or not value:
                raise ImageResponseError("Image response is missing b64_json")
            try:
                image_bytes = base64.b64decode(value, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ImageResponseError(
                    "Image response contains invalid base64"
                ) from exc
            fitted, crop_applied = _fit_image_size(image_bytes, size)
            decoded.append(GeneratedImage(fitted, crop_applied))
        return decoded

    async def edit_image(
        self, image: bytes, media_type: str, prompt: str, mode: str
    ) -> bytes:
        instruction = (
            "Create a new image using the supplied image as a visual reference. "
            if mode == "reference"
            else "Edit the supplied image according to the following instruction. "
        )
        try:
            response = await self._client.images.edit(
                model="content-image",
                image=("reference", image, media_type),
                prompt=instruction + prompt,
                n=1,
                size="1024x1024",
            )
        except NotFoundError as exc:
            raise ImageEditUnavailableError("Image editing is unavailable") from exc
        data = getattr(response, "data", None)
        if not data:
            raise ImageResponseError("Image response contains no data")
        value = getattr(data[0], "b64_json", None)
        if not isinstance(value, str) or not value:
            raise ImageResponseError("Image response is missing b64_json")
        try:
            image_bytes = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ImageResponseError("Image response contains invalid base64") from exc
        return _fit_image_size(image_bytes, "1024x1024")[0]
