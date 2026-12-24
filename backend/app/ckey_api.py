"""Server-side CKEY OpenAI-compatible Images and Chat Completions client."""
import asyncio
import base64
import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from PIL import Image, ImageOps

from . import config
from .image_requests import IMAGE_LIMIT, build_chat_request, build_image_request, image_endpoint

MAX_INPUT_EDGE = 2048
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_OUTPUT_BYTES = 40 * 1024 * 1024


class CkeyAPIError(Exception):
    """A safe, user-facing CKEY request or configuration error."""


def _normalized_image(path: Path, flatten: bool) -> tuple[bytes, str]:
    """Normalize local inputs to bounded PNG/JPEG bytes accepted by CKEY."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.load()
        alpha = image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info)
        if alpha:
            image = image.convert("RGBA")
            if flatten:
                background = Image.new("RGBA", image.size, (255, 255, 255, 255))
                image = Image.alpha_composite(background, image).convert("RGB")
                alpha = False
        else:
            image = image.convert("RGB")
        image.thumbnail((MAX_INPUT_EDGE, MAX_INPUT_EDGE), Image.Resampling.LANCZOS)

        while True:
            buffer = io.BytesIO()
            if alpha:
                image.save(buffer, format="PNG", optimize=True)
                mime = "image/png"
            else:
                image.save(buffer, format="JPEG", quality=88, optimize=True)
                mime = "image/jpeg"
            data = buffer.getvalue()
            if len(data) <= MAX_IMAGE_BYTES:
                return data, mime
            if max(image.size) <= 512:
                raise CkeyAPIError("An input image is too large to send to CKEY.")
            image.thumbnail((int(image.width * 0.8), int(image.height * 0.8)), Image.Resampling.LANCZOS)


def _data_url(path: Path, flatten: bool) -> str:
    data, mime = _normalized_image(path, flatten)
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _decode_data_url(value: str) -> tuple[bytes, str]:
    header, encoded = value.split(",", 1)
    mime = header.removeprefix("data:").split(";", 1)[0]
    return base64.b64decode(encoded, validate=True), mime


class CkeyClient:
    def __init__(self) -> None:
        self.api_key = config.CKEY_API_KEY
        self.base_url = config.CKEY_API_BASE_URL.rstrip("/")
        self.image_model = config.CKEY_IMAGE_MODEL
        self.image_edit_model = config.CKEY_IMAGE_EDIT_MODEL
        self.text_model = config.CKEY_TEXT_MODEL
        self._session: aiohttp.ClientSession | None = None
        self._limit: asyncio.Semaphore | None = None

    def status(self) -> dict[str, Any]:
        return {
            "configured": bool(self.api_key),
            "imageModel": self.image_model,
            "imageEditModel": self.image_edit_model,
            "textModel": self.text_model,
        }

    async def start(self) -> None:
        if self._session is None:
            timeout = aiohttp.ClientTimeout(total=600, sock_connect=30)
            self._session = aiohttp.ClientSession(timeout=timeout)
            self._limit = asyncio.Semaphore(2)

    async def stop(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None
            self._limit = None

    async def _post(
        self, endpoint: str, *, body: dict[str, Any] | None = None, form: aiohttp.FormData | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise CkeyAPIError("CKEY API is not configured. Set CKEY_API_KEY in .env and restart the app.")
        base = urlsplit(self.base_url)
        if base.scheme != "https" or not base.hostname or base.username or base.password or base.query or base.fragment:
            raise CkeyAPIError("CKEY_API_BASE_URL must be a valid HTTPS URL without credentials or query parameters.")
        await self.start()
        assert self._session is not None and self._limit is not None
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            request = {"data": form} if form is not None else {"json": body}
            async with self._limit:
                async with self._session.post(url, headers=headers, allow_redirects=False, **request) as response:
                    payload = await response.json(content_type=None)
        except (aiohttp.ContentTypeError, json.JSONDecodeError) as error:
            raise CkeyAPIError("CKEY returned an unreadable response.") from error
        except asyncio.TimeoutError as error:
            raise CkeyAPIError("CKEY request timed out. The provider may be taking longer than usual; check CKEY status before retrying.") from error
        except aiohttp.ClientError as error:
            raise CkeyAPIError("Couldn't reach the CKEY API. Check the connection and try again.") from error

        if not 200 <= response.status < 300:
            if response.status == 401:
                message = "CKEY rejected the API key. Check CKEY_API_KEY."
            elif response.status == 429:
                message = "CKEY rate limit or account balance limit reached. Check your CKEY account."
            elif response.status == 403:
                message = "This CKEY key can't use the selected model. Check model access."
            else:
                error_payload = payload.get("error") if isinstance(payload, dict) else None
                details = error_payload.get("message", "") if isinstance(error_payload, dict) else error_payload or ""
                detail = str(details).strip().splitlines()[0][:240] if details else "no provider detail"
                if response.status in {404, 405}:
                    message = f"CKEY request to {endpoint} failed ({response.status}): {detail}"
                else:
                    message = f"CKEY request failed ({response.status}): {detail}"
            raise CkeyAPIError(message)
        if not isinstance(payload, dict):
            raise CkeyAPIError("CKEY returned an unexpected response.")
        return payload

    async def _download_result(self, url: str) -> bytes:
        """Fetch a temporary image URL from the configured CKEY host without forwarding credentials."""
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise CkeyAPIError("CKEY returned an unsafe image URL.")
        host = parsed.hostname.lower()
        provider_host = (urlsplit(self.base_url).hostname or "").lower()
        try:
            port = parsed.port
        except ValueError as error:
            raise CkeyAPIError("CKEY returned an invalid image URL.") from error
        if host != provider_host or port not in (None, 443):
            raise CkeyAPIError("CKEY returned an image URL outside its configured API host.")

        assert self._session is not None and self._limit is not None
        try:
            async with self._limit:
                async with self._session.get(url, allow_redirects=False) as response:
                    if not 200 <= response.status < 300:
                        raise CkeyAPIError(f"Couldn't download a generated image ({response.status}).")
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.content.iter_chunked(1024 * 1024):
                        total += len(chunk)
                        if total > MAX_OUTPUT_BYTES:
                            raise CkeyAPIError("CKEY returned an image that is too large to save.")
                        chunks.append(chunk)
                    return b"".join(chunks)
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise CkeyAPIError("Couldn't download the generated image from CKEY.") from error

    async def _image_bytes(self, item: Any) -> bytes | None:
        if not isinstance(item, dict):
            return None
        encoded = item.get("b64_json")
        if isinstance(encoded, str) and encoded:
            try:
                return base64.b64decode(encoded, validate=True)
            except (ValueError, TypeError) as error:
                raise CkeyAPIError("CKEY returned an invalid image payload.") from error
        url = item.get("url")
        if isinstance(url, str) and url:
            return await self._download_result(url)
        return None

    async def _generate_once(
        self, *, endpoint: str, image_paths: list[Path], prompt: str, aspect: str, size: str,
        quality: str, count: int, transparent: bool, avoid: str,
    ) -> list[bytes]:
        body = build_image_request(
            model=self.image_edit_model if image_paths else self.image_model,
            prompt=prompt,
            aspect=aspect,
            size=size,
            quality=quality,
            count=count,
            transparent=transparent,
            avoid=avoid,
            first_input_size=self._first_size(image_paths, aspect),
        )
        if endpoint == "/images/edits":
            # CKEY documents /images/edits as multipart/form-data with the file field named `image`.
            normalized = await asyncio.gather(*(
                asyncio.to_thread(_normalized_image, path, not transparent) for path in image_paths
            ))
            form = aiohttp.FormData()
            for key, value in body.items():
                form.add_field(key, str(value).lower() if isinstance(value, bool) else str(value))
            for index, (image, mime) in enumerate(normalized, start=1):
                extension = "png" if mime == "image/png" else "jpg"
                form.add_field("image", image, filename=f"reference-{index}.{extension}", content_type=mime)
            result = await self._post(endpoint, form=form)
        else:
            result = await self._post(endpoint, body=body)

        images = result.get("data")
        if not isinstance(images, list):
            raise CkeyAPIError("CKEY finished without returning an image.")
        outputs = await asyncio.gather(*(self._image_bytes(item) for item in images))
        return [image for image in outputs if image is not None]

    async def generate(
        self, *, prompt: str, image_paths: list[Path], aspect: str, size: str,
        quality: str, count: int, transparent: bool, avoid: str = "",
    ) -> list[bytes]:
        if not self.api_key:
            raise CkeyAPIError("CKEY API is not configured. Set CKEY_API_KEY in .env and restart the app.")
        try:
            endpoint = image_endpoint(len(image_paths), config.CKEY_IMAGE_EDIT_MULTI_IMAGE)
        except ValueError as error:
            raise CkeyAPIError(str(error)) from error

        batch = await self._generate_once(
            endpoint=endpoint,
            image_paths=image_paths,
            prompt=prompt,
            aspect=aspect,
            size=size,
            quality=quality,
            count=max(1, min(4, int(count))),
            transparent=transparent,
            avoid=avoid,
        )
        if not batch:
            raise CkeyAPIError("CKEY finished without returning image bytes or a downloadable URL.")
        return batch

    @staticmethod
    def _first_size(image_paths: list[Path], aspect: str) -> tuple[int, int] | None:
        if not image_paths or aspect != "auto":
            return None
        with Image.open(image_paths[0]) as image:
            return ImageOps.exif_transpose(image).size

    async def enhance(self, prompt: str, image_paths: list[Path], instructions: str) -> str:
        if not self.api_key:
            raise CkeyAPIError("CKEY API is not configured. Set CKEY_API_KEY in .env and restart the app.")
        if len(image_paths) > IMAGE_LIMIT:
            raise CkeyAPIError(f"Use at most {IMAGE_LIMIT} input images")
        image_urls = await asyncio.gather(*(
            asyncio.to_thread(_data_url, path, True) for path in image_paths
        ))
        body = build_chat_request(self.text_model, prompt, list(image_urls), instructions)
        result = await self._post("/chat/completions", body=body)
        choices = result.get("choices")
        message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
        answer = message.get("content") if isinstance(message, dict) else None
        if isinstance(answer, list):
            answer = "".join(
                part.get("text", "") for part in answer
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
        if not isinstance(answer, str) or not answer.strip():
            raise CkeyAPIError("CKEY finished without returning an improved prompt.")
        return answer.strip()


ckey_client = CkeyClient()
