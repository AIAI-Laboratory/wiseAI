"""Multi-provider AI adapter powered by LiteLLM with UI-editable SQLite config."""

from __future__ import annotations

import asyncio
import base64
import html
import io
import json
import logging
import math
import os
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import config, db
from .image_requests import IMAGE_LIMIT, format_prompt, image_size, quality_level

log = logging.getLogger("studio.provider")

MAX_INPUT_EDGE = 2048
MAX_VISION_EDGE = 768
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_OUTPUT_BYTES = 40 * 1024 * 1024
MAX_MODELS_BYTES = 5 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 300
MAX_TRANSIENT_RETRIES = 2
TRANSIENT_RETRY_DELAYS = (2.0, 5.0)
TRANSIENT_STATUS_CODES = frozenset({429, 500, 502, 503, 504, 520, 521, 522, 523, 524})
MAX_DOWNLOAD_REDIRECTS = 3
_HTML_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_TRANSIENT_STATUS_RE = re.compile(r"\b(?:429|500|502|503|504|520|521|522|523|524)\b")
VISION_GROUNDING_INSTRUCTIONS = (
    "You are a precision visual prompt engineer. Preserve the user's exact prompt structure, headings, wording, "
    "and creative rules intact. Only enrich or anchor the subject and product details using concrete visual "
    "observations from the attached KOL / Product reference image(s) (face, hair, skin tone, outfit, packaging, "
    "colors, logo, label) without rewriting, summarizing, or contradicting the user's blueprint. "
    "Output ONLY the final prompt text with no explanations or markdown fences."
)

ProviderMode = Literal["auto", "openai", "gemini", "openrouter", "azure", "custom_openai"]
VALID_MODES: set[str] = {"auto", "openai", "gemini", "openrouter", "azure", "custom_openai"}

_IMAGE_MODEL_RE = re.compile(
    r"image|imagen|flux|dall|banana|seedream|ideogram|recraft|midjourney|sdxl|stable-diffusion|kling-image|kling-.*multi-image",
    re.IGNORECASE,
)
_NON_CHAT_RE = re.compile(r"embedding|tts|whisper|veo|sora|moderation|audio", re.IGNORECASE)


def classify_models(model_ids: list[str]) -> dict[str, Any]:
    """Deduplicate, sort, and categorize model IDs into image and text lists."""
    unique = sorted({mid.strip() for mid in model_ids if isinstance(mid, str) and mid.strip()})
    image_models = [mid for mid in unique if _IMAGE_MODEL_RE.search(mid) and not _NON_CHAT_RE.search(mid)]
    image_set = set(image_models)
    text_models = [mid for mid in unique if mid not in image_set and not _NON_CHAT_RE.search(mid)]
    return {
        "imageModels": image_models,
        "textModels": text_models,
        "allModels": unique,
        "total": len(unique),
    }


class ProviderError(Exception):
    """A safe, user-facing provider request or configuration error."""


@dataclass(frozen=True)
class ProviderConfig:
    provider_mode: ProviderMode
    api_base: str
    api_key: str
    image_model: str
    image_edit_model: str
    text_model: str
    multi_image_edit: bool
    max_concurrency: int = config.DEFAULT_MAX_CONCURRENCY
    has_stored_key: bool = False
    has_env_key: bool = False


def _import_litellm() -> Any:
    """Import litellm lazily with telemetry and noisy logging disabled."""
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    litellm.telemetry = False
    litellm.suppress_debug_info = True
    litellm.drop_params = True
    logging.getLogger("LiteLLM").setLevel(logging.WARNING)
    return litellm


def mask_api_key(key: str) -> str:
    """Return a non-reversible preview of a configured API key."""
    key = key.strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "••••"
    return f"{key[:3]}•••{key[-4:]}"


def _clean_error_body(text: str) -> str:
    """Extract a concise title or plain snippet when upstream returns an HTML error page (e.g. Cloudflare 524)."""
    low = text.lower()
    if "<html" in low or "<!doctype" in low or "<title" in low:
        match = _HTML_TITLE_RE.search(text)
        if match:
            title = " ".join(html.unescape(match.group(1)).split())
            if title:
                return title[:220]
        stripped = " ".join(html.unescape(_HTML_TAG_RE.sub(" ", text)).split())
        if stripped:
            return stripped[:220]
    return text


def _is_transient_status(status_code: int) -> bool:
    return status_code in TRANSIENT_STATUS_CODES


def _is_transient_exception(error: Exception) -> bool:
    name = type(error).__name__
    if name in ("CancelledError", "AuthenticationError", "PermissionDeniedError", "NotFoundError", "BadRequestError"):
        return False
    status_code = getattr(error, "status_code", None)
    if isinstance(status_code, int):
        if _is_transient_status(status_code):
            return True
        if 400 <= status_code < 500:
            return False
    if name in ("RateLimitError", "Timeout", "APIConnectionError", "ServiceUnavailableError", "InternalServerError", "TimeoutError"):
        return True
    low = str(error).lower()
    if _TRANSIENT_STATUS_RE.search(low):
        return True
    return any(
        tok in low
        for tok in (
            "rate limit",
            "too many requests",
            "timed out",
            "timeout",
            "bad gateway",
            "gateway time-out",
            "service unavailable",
            "temporarily unavailable",
            "overloaded",
            "connection reset",
            "server disconnected",
        )
    )


def _standard_openai_size(aspect: str) -> str:
    if aspect in ("16:9", "3:2", "4:3"):
        return "1536x1024"
    if aspect in ("9:16", "2:3", "3:4", "4:5"):
        return "1024x1536"
    return "1024x1024"


def _is_size_rejection(error: Exception, secret: str) -> bool:
    status_code = getattr(error, "status_code", None)
    name = type(error).__name__
    if name != "BadRequestError" and status_code != 400:
        return False
    return "size" in _sanitize_error_message(str(error), secret).lower()


def _sanitize_error_message(message: str, secret: str) -> str:
    text = str(message or "").strip()
    if secret:
        text = text.replace(secret, "***")
    text = _clean_error_body(text)
    first_line = text.splitlines()[0].strip() if text else "Provider request failed"
    return first_line[:260]


def _validate_api_base(raw: str) -> str:
    base = raw.strip().rstrip("/")
    if not base:
        return ""
    parsed = urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ProviderError("API Base URL must be a valid http(s) URL without embedded credentials.")
    return base


def _stored_settings() -> dict[str, Any]:
    raw = db.get_setting("provider", {})
    return raw if isinstance(raw, dict) else {}


def load_provider_config() -> ProviderConfig:
    """Merge SQLite UI settings over optional environment defaults."""
    stored = _stored_settings()
    raw_mode = str(stored.get("providerMode") or config.DEFAULT_PROVIDER_MODE or "auto").strip().lower()
    provider_mode: ProviderMode = raw_mode if raw_mode in VALID_MODES else "auto"  # type: ignore[assignment]

    if "apiBase" in stored:
        api_base = str(stored.get("apiBase") or "").strip().rstrip("/")
    else:
        api_base = config.DEFAULT_API_BASE

    stored_key = str(stored.get("apiKey") or "").strip()
    env_key = config.DEFAULT_API_KEY
    api_key = stored_key or env_key

    image_model = str(stored.get("imageModel") or "").strip() or config.DEFAULT_IMAGE_MODEL
    if "imageEditModel" in stored:
        image_edit_model = str(stored.get("imageEditModel") or "").strip()
    else:
        image_edit_model = config.DEFAULT_IMAGE_EDIT_MODEL
    text_model = str(stored.get("textModel") or "").strip() or config.DEFAULT_TEXT_MODEL
    if "multiImageEdit" in stored:
        multi_image_edit = bool(stored.get("multiImageEdit"))
    else:
        multi_image_edit = config.DEFAULT_MULTI_IMAGE_EDIT

    raw_concurrency = stored.get("maxConcurrency")
    try:
        max_concurrency = max(1, min(12, int(raw_concurrency))) if raw_concurrency is not None else config.DEFAULT_MAX_CONCURRENCY
    except (TypeError, ValueError):
        max_concurrency = config.DEFAULT_MAX_CONCURRENCY

    return ProviderConfig(
        provider_mode=provider_mode,
        api_base=api_base,
        api_key=api_key,
        image_model=image_model,
        image_edit_model=image_edit_model,
        text_model=text_model,
        multi_image_edit=multi_image_edit,
        max_concurrency=max_concurrency,
        has_stored_key=bool(stored_key),
        has_env_key=bool(env_key),
    )


def save_provider_config(patch: dict[str, Any]) -> ProviderConfig:
    """Persist provider settings to SQLite without erasing stored key unless asked."""
    current = dict(_stored_settings())

    if "providerMode" in patch and patch["providerMode"] is not None:
        mode = str(patch["providerMode"]).strip().lower()
        if mode not in VALID_MODES:
            raise ProviderError(f"Unsupported provider mode: {mode}")
        current["providerMode"] = mode

    if "apiBase" in patch and patch["apiBase"] is not None:
        current["apiBase"] = _validate_api_base(str(patch["apiBase"]))

    if patch.get("clearApiKey"):
        current.pop("apiKey", None)
    elif "apiKey" in patch and patch["apiKey"] is not None:
        candidate = str(patch["apiKey"]).strip()
        if candidate:
            current["apiKey"] = candidate

    if "imageModel" in patch and patch["imageModel"] is not None:
        model = str(patch["imageModel"]).strip()
        if model:
            current["imageModel"] = model

    if "imageEditModel" in patch and patch["imageEditModel"] is not None:
        current["imageEditModel"] = str(patch["imageEditModel"]).strip()

    if "textModel" in patch and patch["textModel"] is not None:
        model = str(patch["textModel"]).strip()
        if model:
            current["textModel"] = model

    if "multiImageEdit" in patch and patch["multiImageEdit"] is not None:
        current["multiImageEdit"] = bool(patch["multiImageEdit"])

    if "maxConcurrency" in patch and patch["maxConcurrency"] is not None:
        try:
            current["maxConcurrency"] = max(1, min(12, int(patch["maxConcurrency"])))
        except (TypeError, ValueError) as error:
            raise ProviderError("Parallel tasks must be a number between 1 and 12.") from error

    db.set_setting("provider", current)
    return load_provider_config()


def public_status(cfg: ProviderConfig | None = None) -> dict[str, Any]:
    """Safe, non-secret status object suitable for API responses and SSE."""
    active = cfg or load_provider_config()
    return {
        "configured": bool(active.api_key),
        "hasStoredKey": active.has_stored_key,
        "hasEnvKey": active.has_env_key,
        "apiKeyPreview": mask_api_key(active.api_key),
        "providerMode": active.provider_mode,
        "apiBase": active.api_base,
        "imageModel": active.image_model,
        "imageEditModel": active.image_edit_model,
        "textModel": active.text_model,
        "multiImageEdit": active.multi_image_edit,
        "maxConcurrency": active.max_concurrency,
    }


def build_litellm_kwargs(cfg: ProviderConfig, model: str) -> dict[str, Any]:
    """Build common LiteLLM request arguments including custom_llm_provider routing."""
    kwargs: dict[str, Any] = {
        "model": model,
        "api_key": cfg.api_key,
        "drop_params": True,
        "timeout": REQUEST_TIMEOUT_SECONDS,
    }
    if cfg.api_base:
        kwargs["api_base"] = cfg.api_base

    if cfg.provider_mode == "custom_openai" or (cfg.provider_mode == "auto" and cfg.api_base):
        kwargs["custom_llm_provider"] = "openai"
    elif cfg.provider_mode in {"openai", "gemini", "openrouter", "azure"}:
        kwargs["custom_llm_provider"] = cfg.provider_mode
    return kwargs


@lru_cache(maxsize=32)
def _normalized_image_cached(
    path_str: str,
    _mtime_ns: int,
    _size_bytes: int,
    flatten: bool,
    max_edge: int = MAX_INPUT_EDGE,
) -> tuple[bytes, str]:
    with Image.open(path_str) as source:
        image = ImageOps.exif_transpose(source)
        image.load()
        alpha = image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info)
        if alpha:
            image = image.convert("RGBA")
            if flatten:
                bg = Image.new("RGBA", image.size, (255, 255, 255, 255))
                image = Image.alpha_composite(bg, image).convert("RGB")
                alpha = False
        else:
            image = image.convert("RGB")
        image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)

        while True:
            buffer = io.BytesIO()
            if alpha:
                image.save(buffer, format="PNG", compress_level=1)
                mime = "image/png"
            else:
                image.save(buffer, format="JPEG", quality=88, optimize=True)
                mime = "image/jpeg"
            data = buffer.getvalue()
            if len(data) <= MAX_IMAGE_BYTES:
                return data, mime
            if max(image.size) <= 512:
                raise ProviderError("An input image is too large to send to the API provider.")
            image.thumbnail((int(image.width * 0.8), int(image.height * 0.8)), Image.Resampling.LANCZOS)


def _normalized_image(path: Path, flatten: bool, max_edge: int = MAX_INPUT_EDGE) -> tuple[bytes, str]:
    st = path.stat()
    return _normalized_image_cached(str(path.resolve()), st.st_mtime_ns, st.st_size, flatten, max_edge)


def _data_url(path: Path, flatten: bool = True, max_edge: int = MAX_VISION_EDGE) -> str:
    data, mime = _normalized_image(path, flatten, max_edge=max_edge)
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


@lru_cache(maxsize=32)
def _compose_reference_sheet_cached(entries: tuple[tuple[str, str, int, int], ...]) -> tuple[bytes, str]:
    """Combine multiple reference images into one labeled PNG grid for single-image edit endpoints."""
    tile = 1024
    bar_h = 40
    cols = 2 if len(entries) <= 4 else 3
    rows = math.ceil(len(entries) / cols)
    canvas = Image.new("RGB", (cols * tile, rows * tile), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    for index, (label, path_str, _mtime_ns, _size_bytes) in enumerate(entries):
        with Image.open(path_str) as source:
            img = ImageOps.exif_transpose(source).convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        flat = Image.alpha_composite(bg, img).convert("RGB")
        flat.thumbnail((tile - 24, tile - bar_h - 24), Image.Resampling.LANCZOS)
        col, row = index % cols, index // cols
        cell_x, cell_y = col * tile, row * tile
        draw.rectangle([cell_x + 8, cell_y + 8, cell_x + tile - 8, cell_y + bar_h + 4], fill=(17, 24, 39))
        draw.text((cell_x + 20, cell_y + 18), label, fill=(255, 255, 255), font=font)
        x = cell_x + (tile - flat.width) // 2
        y = cell_y + bar_h + 8 + (tile - bar_h - 16 - flat.height) // 2
        canvas.paste(flat, (x, y))
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG", compress_level=1)
    return buffer.getvalue(), "image/png"


def _compose_reference_sheet(labeled_paths: list[tuple[str, Path]]) -> tuple[bytes, str]:
    entries = tuple((label, str(path.resolve()), path.stat().st_mtime_ns, path.stat().st_size) for label, path in labeled_paths)
    return _compose_reference_sheet_cached(entries)


def _anthropic_messages_url(api_base: str) -> str:
    base = api_base.rstrip("/")
    return f"{base}/messages" if base.endswith("/v1") else f"{base}/v1/messages"


def _parse_anthropic_sse(raw_text: str, secret: str = "") -> str:
    """Parse Anthropic Messages SSE stream text, falling back to plain JSON responses."""
    stripped = raw_text.lstrip()
    if stripped.startswith("{"):
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as error:
            raise ProviderError("Provider returned unreadable JSON from /messages.") from error
        if isinstance(payload, dict) and payload.get("type") == "error":
            err = payload.get("error")
            msg = err.get("message") if isinstance(err, dict) else str(err or payload)
            raise ProviderError(f"Provider /messages error: {_sanitize_error_message(str(msg), secret)}")
        blocks = payload.get("content") if isinstance(payload, dict) else None
        text_parts = [
            block.get("text", "")
            for block in (blocks if isinstance(blocks, list) else [])
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "".join(text_parts).strip()

    chunks: list[str] = []
    for line in raw_text.splitlines():
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if not data_str or data_str == "[DONE]":
            continue
        try:
            event = json.loads(data_str)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        event_type = event.get("type")
        if event_type == "error":
            err = event.get("error")
            msg = err.get("message") if isinstance(err, dict) else str(err or event)
            raise ProviderError(f"Provider /messages stream error: {_sanitize_error_message(str(msg), secret)}")
        if event_type == "content_block_delta":
            delta = event.get("delta")
            if isinstance(delta, dict) and delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
                chunks.append(delta["text"])
        elif event_type == "message" and not chunks:
            blocks = event.get("content")
            if isinstance(blocks, list):
                for block in blocks:
                    if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                        chunks.append(block["text"])
    return "".join(chunks).strip()


def _looks_like_image_error(text: str) -> bool:
    low = text.lower()
    return any(tok in low for tok in ("image", "vision", "multimodal", "unsupported content"))


def _looks_like_chat_route_blocked(text: str) -> bool:
    low = text.lower()
    return (
        "chat/completions" in low and any(tok in low for tok in ("blocked", "not found", "not allowed", "unsupported", "403", "404", "405"))
    ) or any(tok in low for tok in ("403", "404", "405", "permissiondeniederror", "notfounderror"))


def _named_bytes_io(data: bytes, filename: str) -> io.BytesIO:
    stream = io.BytesIO(data)
    stream.name = filename
    return stream


def _extract_attr_or_key(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


class ProviderClient:
    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None
        self._image_limit: asyncio.Semaphore | None = None
        self._image_limit_cap = 0
        self._text_limit: asyncio.Semaphore | None = None
        self._text_limit_cap = 0

    def status(self) -> dict[str, Any]:
        return public_status()

    def _get_image_limit(self, cap: int) -> asyncio.Semaphore:
        target = max(1, min(12, int(cap)))
        if self._image_limit is None or self._image_limit_cap != target:
            self._image_limit = asyncio.Semaphore(target)
            self._image_limit_cap = target
        return self._image_limit

    def _get_text_limit(self, cap: int) -> asyncio.Semaphore:
        target = max(4, min(16, int(cap)))
        if self._text_limit is None or self._text_limit_cap != target:
            self._text_limit = asyncio.Semaphore(target)
            self._text_limit_cap = target
        return self._text_limit

    async def start(self) -> None:
        if self._session is None:
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS, sock_connect=30)
            connector = aiohttp.TCPConnector(limit=32, limit_per_host=16, ttl_dns_cache=300)
            self._session = aiohttp.ClientSession(timeout=timeout, connector=connector)

    async def stop(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None
            self._image_limit = None
            self._image_limit_cap = 0
            self._text_limit = None
            self._text_limit_cap = 0

    def _require_config(self) -> ProviderConfig:
        cfg = load_provider_config()
        if not cfg.api_key:
            raise ProviderError("No API key is configured. Open Provider settings or set STUDIO_API_KEY in .env.")
        return cfg

    def _map_exception(self, error: Exception, secret: str) -> ProviderError:
        name = type(error).__name__
        detail = _sanitize_error_message(str(error), secret)
        low = detail.lower()
        if name == "ContentPolicyViolationError" or "contentpolicyviolation" in low or "content safety policy" in low:
            return ProviderError("Blocked by the provider's content safety policy — revise the prompt and retry.")
        if name == "AuthenticationError":
            return ProviderError(f"API key rejected by provider: {detail}")
        if name == "PermissionDeniedError":
            return ProviderError(f"Access denied for this model or key: {detail}")
        if name == "RateLimitError":
            return ProviderError(f"Provider rate limit or quota exceeded: {detail}")
        if name == "NotFoundError":
            return ProviderError(f"Model or endpoint not found: {detail}")
        if name == "Timeout":
            return ProviderError("The provider request timed out. Please try again.")
        if name == "APIConnectionError":
            return ProviderError(f"Couldn't reach the provider API: {detail}")
        if name == "BadRequestError":
            return ProviderError(f"Provider rejected the request: {detail}")
        return ProviderError(f"Provider error: {detail}")

    async def _download_result(self, url: str) -> bytes:
        await self.start()
        assert self._session is not None
        current_url = url
        try:
            for redirect_count in range(MAX_DOWNLOAD_REDIRECTS + 1):
                parsed = urlsplit(current_url)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                    raise ProviderError("Provider returned an unsafe image URL.")
                async with self._session.get(current_url, allow_redirects=False) as response:
                    if response.status in (301, 302, 303, 307, 308):
                        location = response.headers.get("Location")
                        if not location or redirect_count >= MAX_DOWNLOAD_REDIRECTS:
                            raise ProviderError(f"Couldn't download generated image (too many redirects, HTTP {response.status}).")
                        current_url = urljoin(current_url, location)
                        continue
                    if not 200 <= response.status < 300:
                        raise ProviderError(f"Couldn't download generated image (HTTP {response.status}).")
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.content.iter_chunked(1024 * 1024):
                        total += len(chunk)
                        if total > MAX_OUTPUT_BYTES:
                            raise ProviderError("Provider returned an image that exceeds the 40 MB limit.")
                        chunks.append(chunk)
                    return b"".join(chunks)
            raise ProviderError("Couldn't download generated image (too many redirects).")
        except ProviderError:
            raise
        except (TimeoutError, aiohttp.ClientError) as error:
            raise ProviderError("Couldn't download the generated image from the provider.") from error

    async def _extract_images(self, response: Any) -> list[bytes]:
        items = _extract_attr_or_key(response, "data")
        if not isinstance(items, list) or not items:
            raise ProviderError("Provider finished without returning any images.")

        async def _resolve(item: Any) -> bytes | None:
            b64_data = _extract_attr_or_key(item, "b64_json")
            if isinstance(b64_data, str) and b64_data:
                try:
                    return base64.b64decode(b64_data, validate=True)
                except (ValueError, TypeError) as error:
                    raise ProviderError("Provider returned invalid base64 image data.") from error
            url = _extract_attr_or_key(item, "url")
            if isinstance(url, str) and url:
                return await self._download_result(url)
            return None

        resolved = await asyncio.gather(*(_resolve(item) for item in items))
        results = [img for img in resolved if img is not None]
        if not results:
            raise ProviderError("Provider finished without returning image bytes or a URL.")
        return results

    @staticmethod
    def _first_size(image_paths: list[Path], aspect: str) -> tuple[int, int] | None:
        if not image_paths or aspect != "auto":
            return None
        with Image.open(image_paths[0]) as image:
            return ImageOps.exif_transpose(image).size

    async def generate(
        self,
        *,
        prompt: str,
        image_paths: list[Path],
        aspect: str,
        size: str,
        quality: str,
        count: int,
        transparent: bool,
        avoid: str = "",
        prompt_grounded: bool = False,
        image_labels: list[str] | None = None,
    ) -> list[bytes]:
        cfg = self._require_config()
        if len(image_paths) > IMAGE_LIMIT:
            raise ProviderError(f"Use at most {IMAGE_LIMIT} input images.")
        await self.start()
        image_limit = self._get_image_limit(cfg.max_concurrency)
        litellm = _import_litellm()

        text = format_prompt(prompt, avoid)
        first_size = await asyncio.to_thread(self._first_size, image_paths, aspect) if image_paths else None
        mapped_size = image_size(aspect, size, first_size)
        mapped_quality = quality_level(quality)
        n = max(1, min(4, int(count)))

        labels = (
            [str(lbl).strip() or f"REFERENCE {i + 1}" for i, lbl in enumerate(image_labels)]
            if image_labels and len(image_labels) == len(image_paths)
            else [f"REFERENCE {i + 1}" for i in range(len(image_paths))]
        )
        legend = ""
        if labels:
            kol_labels = [lbl for lbl in labels if lbl.upper().startswith("KOL")]
            prod_labels = [lbl for lbl in labels if lbl.upper().startswith("PRODUCT")]
            parts: list[str] = []
            if kol_labels:
                parts.append(f"{', '.join(kol_labels)} (strict face, hair & identity lock)")
            if prod_labels:
                parts.append(f"{', '.join(prod_labels)} (strict product packaging, logo & label lock)")
            other_labels = [lbl for lbl in labels if lbl not in kol_labels and lbl not in prod_labels]
            if other_labels:
                parts.append(f"{', '.join(other_labels)} (visual reference)")
            legend = f"Attached reference images: {'; '.join(parts)}. Preserve KOL identity and exact product details faithfully."

        fallback_to_generate = False
        current_size = mapped_size
        std_size = _standard_openai_size(aspect)
        if image_paths:
            model = cfg.image_edit_model or cfg.image_model
            try:
                kwargs = build_litellm_kwargs(cfg, model)
                if len(image_paths) > 1 and not cfg.multi_image_edit:
                    sheet_bytes, _ = await asyncio.to_thread(_compose_reference_sheet, list(zip(labels, image_paths, strict=True)))
                    sheet_note = (
                        f"The single reference sheet combines {', '.join(labels)} in a labeled grid (left-to-right, top-to-bottom)."
                    )
                    edit_text = f"{legend}\n{sheet_note}\n\n{text}" if legend else f"{sheet_note}\n\n{text}"
                    edit_streams: list[tuple[bytes, str]] = [(sheet_bytes, "reference-sheet.png")]
                else:
                    edit_text = f"{legend}\n\n{text}" if legend else text
                    normalized = await asyncio.gather(
                        *(asyncio.to_thread(_normalized_image, path, not transparent) for path in image_paths)
                    )
                    edit_streams = [
                        (data, f"reference-{i + 1}.{'png' if mime == 'image/png' else 'jpg'}") for i, (data, mime) in enumerate(normalized)
                    ]

                transient_attempt = 0
                tried_std_size = False
                while True:
                    streams = [_named_bytes_io(data, name) for data, name in edit_streams]
                    edit_images: Any = streams[0] if len(streams) == 1 else streams
                    try:
                        async with image_limit:
                            response = await litellm.aimage_edit(
                                image=edit_images,
                                prompt=edit_text,
                                n=n,
                                size=current_size,
                                quality=mapped_quality,
                                output_format="png",
                                background="transparent" if transparent else "opaque",
                                **kwargs,
                            )
                        return await self._extract_images(response)
                    except asyncio.CancelledError:
                        raise
                    except Exception as edit_error:
                        sanitized_edit = _sanitize_error_message(str(edit_error), cfg.api_key).lower()
                        if "images/edits" in sanitized_edit and not _is_transient_exception(edit_error):
                            log.info("Edit route unsupported for %s; falling back to /images/generations", model)
                            fallback_to_generate = True
                            break
                        if not tried_std_size and current_size != std_size and _is_size_rejection(edit_error, cfg.api_key):
                            log.info("Provider rejected size %s for %s; retrying with %s", current_size, model, std_size)
                            current_size = std_size
                            tried_std_size = True
                            continue
                        if transient_attempt < MAX_TRANSIENT_RETRIES and _is_transient_exception(edit_error):
                            delay = TRANSIENT_RETRY_DELAYS[transient_attempt]
                            transient_attempt += 1
                            log.warning(
                                "Transient image edit error on %s (%s); retry %d/%d in %.1fs",
                                model,
                                _sanitize_error_message(str(edit_error), cfg.api_key),
                                transient_attempt,
                                MAX_TRANSIENT_RETRIES,
                                delay,
                            )
                            await asyncio.sleep(delay)
                            continue
                        raise
            except ProviderError:
                raise
            except Exception as error:
                raise self._map_exception(error, cfg.api_key) from error

        if not image_paths or fallback_to_generate:
            if image_paths and not prompt_grounded and cfg.text_model:
                ground_input = f"{legend}\n\n{text}" if legend else text
                text = await self.enhance(ground_input, image_paths, VISION_GROUNDING_INSTRUCTIONS)
            try:
                kwargs = build_litellm_kwargs(cfg, cfg.image_model)
                transient_attempt = 0
                tried_std_size = current_size == std_size
                while True:
                    try:
                        async with image_limit:
                            response = await litellm.aimage_generation(
                                prompt=text,
                                n=n,
                                size=current_size,
                                quality=mapped_quality,
                                output_format="png",
                                background="transparent" if transparent else "opaque",
                                **kwargs,
                            )
                        return await self._extract_images(response)
                    except asyncio.CancelledError:
                        raise
                    except Exception as gen_error:
                        if not tried_std_size and current_size != std_size and _is_size_rejection(gen_error, cfg.api_key):
                            log.info("Provider rejected size %s for %s; retrying with %s", current_size, cfg.image_model, std_size)
                            current_size = std_size
                            tried_std_size = True
                            continue
                        if transient_attempt < MAX_TRANSIENT_RETRIES and _is_transient_exception(gen_error):
                            delay = TRANSIENT_RETRY_DELAYS[transient_attempt]
                            transient_attempt += 1
                            log.warning(
                                "Transient image generation error on %s (%s); retry %d/%d in %.1fs",
                                cfg.image_model,
                                _sanitize_error_message(str(gen_error), cfg.api_key),
                                transient_attempt,
                                MAX_TRANSIENT_RETRIES,
                                delay,
                            )
                            await asyncio.sleep(delay)
                            continue
                        raise
            except ProviderError:
                raise
            except Exception as error:
                raise self._map_exception(error, cfg.api_key) from error

        raise ProviderError("Couldn't generate image.")

    async def _enhance_anthropic_messages(
        self,
        cfg: ProviderConfig,
        prompt: str,
        image_paths: list[Path],
        instructions: str,
        *,
        max_tokens: int = 4096,
    ) -> str:
        await self.start()
        assert self._session is not None
        session = self._session
        limit = self._get_text_limit(cfg.max_concurrency)
        token_budget = max(512, min(12000, int(max_tokens)))
        t0 = time.monotonic()
        url = _anthropic_messages_url(cfg.api_base)
        headers = {
            "x-api-key": cfg.api_key,
            "Authorization": f"Bearer {cfg.api_key}",
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        content: list[dict[str, Any]] = []
        if image_paths:
            normalized = await asyncio.gather(
                *(asyncio.to_thread(_normalized_image, path, True, max_edge=MAX_VISION_EDGE) for path in image_paths)
            )
            for raw, mime in normalized:
                content.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime,
                            "data": base64.b64encode(raw).decode("ascii"),
                        },
                    }
                )
        content.append({"type": "text", "text": prompt.strip()})

        post_timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS, sock_connect=30, sock_read=90)

        async def _post(user_content: Any) -> tuple[int, str]:
            body: dict[str, Any] = {
                "model": cfg.text_model,
                "max_tokens": token_budget,
                "stream": True,
                "messages": [{"role": "user", "content": user_content}],
            }
            if instructions.strip():
                body["system"] = instructions.strip()
            async with limit:
                async with session.post(url, headers=headers, json=body, timeout=post_timeout) as response:
                    parts: list[bytes] = []
                    async for chunk in response.content.iter_chunked(16384):
                        parts.append(chunk)
                    return response.status, b"".join(parts).decode("utf-8", errors="replace")

        async def _post_with_retry(user_content: Any) -> tuple[int, str]:
            attempt = 0
            while True:
                try:
                    status_code, raw_text = await _post(user_content)
                except asyncio.CancelledError:
                    raise
                except (TimeoutError, aiohttp.ClientError) as error:
                    if attempt < MAX_TRANSIENT_RETRIES:
                        delay = TRANSIENT_RETRY_DELAYS[attempt]
                        attempt += 1
                        log.warning("Transient /v1/messages error (%s); retry %d/%d in %.1fs", error, attempt, MAX_TRANSIENT_RETRIES, delay)
                        await asyncio.sleep(delay)
                        continue
                    raise
                if _is_transient_status(status_code) and attempt < MAX_TRANSIENT_RETRIES:
                    delay = TRANSIENT_RETRY_DELAYS[attempt]
                    attempt += 1
                    log.warning("Transient /v1/messages HTTP %d; retry %d/%d in %.1fs", status_code, attempt, MAX_TRANSIENT_RETRIES, delay)
                    await asyncio.sleep(delay)
                    continue
                return status_code, raw_text

        try:
            status_code, raw_text = await _post_with_retry(content)
            if status_code == 400 and image_paths and _looks_like_image_error(raw_text):
                log.info("Model %s rejected image input on /v1/messages; retrying text-only", cfg.text_model)
                status_code, raw_text = await _post_with_retry(prompt.strip())
        except (TimeoutError, aiohttp.ClientError) as error:
            raise ProviderError(
                f"Couldn't reach provider /messages endpoint: {_sanitize_error_message(str(error), cfg.api_key)}"
            ) from error

        if not 200 <= status_code < 300:
            detail = _sanitize_error_message(raw_text, cfg.api_key)
            raise ProviderError(f"Provider /messages failed (HTTP {status_code}): {detail}")

        answer = _parse_anthropic_sse(raw_text, cfg.api_key)
        if not answer:
            raise ProviderError("Provider finished without returning an improved prompt.")
        log.info(
            "/v1/messages model=%s completed in %.1fs (%d chars, max_tokens=%d)",
            cfg.text_model,
            time.monotonic() - t0,
            len(answer),
            token_budget,
        )
        return answer

    async def enhance(self, prompt: str, image_paths: list[Path], instructions: str, *, max_tokens: int = 4096) -> str:
        cfg = self._require_config()
        if len(image_paths) > IMAGE_LIMIT:
            raise ProviderError(f"Use at most {IMAGE_LIMIT} input images.")
        await self.start()
        text_limit = self._get_text_limit(cfg.max_concurrency)
        token_budget = max(512, min(12000, int(max_tokens)))

        if cfg.api_base and cfg.text_model.lower().startswith("claude"):
            try:
                return await self._enhance_anthropic_messages(cfg, prompt, image_paths, instructions, max_tokens=token_budget)
            except ProviderError as error:
                if "HTTP 404" not in str(error) and "HTTP 405" not in str(error):
                    raise
                log.info("Anthropic /messages route unavailable on %s; trying /chat/completions", cfg.api_base)

        litellm = _import_litellm()
        image_urls = await asyncio.gather(*(asyncio.to_thread(_data_url, path, True) for path in image_paths))
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt.strip()}]
        content.extend({"type": "image_url", "image_url": {"url": url}} for url in image_urls)
        kwargs = build_litellm_kwargs(cfg, cfg.text_model)

        async def _acompletion_with_retry(messages: list[dict[str, Any]]) -> Any:
            attempt = 0
            while True:
                try:
                    async with text_limit:
                        return await litellm.acompletion(
                            messages=messages,
                            max_tokens=token_budget,
                            stream=False,
                            **kwargs,
                        )
                except asyncio.CancelledError:
                    raise
                except Exception as err:
                    if attempt < MAX_TRANSIENT_RETRIES and _is_transient_exception(err):
                        delay = TRANSIENT_RETRY_DELAYS[attempt]
                        attempt += 1
                        log.warning(
                            "Transient /chat/completions error (%s); retry %d/%d in %.1fs",
                            _sanitize_error_message(str(err), cfg.api_key),
                            attempt,
                            MAX_TRANSIENT_RETRIES,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise

        try:
            response = await _acompletion_with_retry(
                [
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": content},
                ]
            )
        except ProviderError:
            raise
        except Exception as error:
            sanitized = _sanitize_error_message(str(error), cfg.api_key)
            if cfg.api_base and _looks_like_chat_route_blocked(sanitized):
                log.info("Chat completions unavailable/blocked for %s; falling back to /v1/messages", cfg.text_model)
                return await self._enhance_anthropic_messages(cfg, prompt, image_paths, instructions)
            if image_paths and _looks_like_image_error(sanitized):
                log.info("Model %s rejected image input on /chat/completions; retrying text-only", cfg.text_model)
                try:
                    response = await _acompletion_with_retry(
                        [
                            {"role": "system", "content": instructions},
                            {"role": "user", "content": prompt.strip()},
                        ]
                    )
                except Exception as retry_error:
                    raise self._map_exception(retry_error, cfg.api_key) from retry_error
            else:
                raise self._map_exception(error, cfg.api_key) from error

        choices = _extract_attr_or_key(response, "choices")
        message = _extract_attr_or_key(choices[0], "message") if isinstance(choices, list) and choices else None
        answer = _extract_attr_or_key(message, "content") if message is not None else None
        if isinstance(answer, list):
            answer = "".join(part.get("text", "") for part in answer if isinstance(part, dict) and isinstance(part.get("text"), str))
        if not isinstance(answer, str) or not answer.strip():
            raise ProviderError("Provider finished without returning an improved prompt.")
        return answer.strip()

    async def list_models(self, override: dict[str, Any] | None = None) -> dict[str, Any]:
        base_cfg = load_provider_config()
        override = override or {}

        raw_mode = override.get("providerMode")
        mode: ProviderMode = base_cfg.provider_mode
        if raw_mode is not None:
            candidate_mode = str(raw_mode).strip().lower()
            if candidate_mode not in VALID_MODES:
                raise ProviderError(f"Unsupported provider mode: {candidate_mode}")
            mode = candidate_mode  # type: ignore[assignment]

        if "apiBase" in override and override["apiBase"] is not None:
            api_base = _validate_api_base(str(override["apiBase"]))
        else:
            api_base = base_cfg.api_base

        override_key = str(override.get("apiKey") or "").strip() if override.get("apiKey") is not None else ""
        api_key = override_key or base_cfg.api_key
        if not api_key:
            raise ProviderError("No API key is configured. Enter an API key or set STUDIO_API_KEY in .env.")

        is_gemini_native = False
        candidates: list[tuple[str, dict[str, str]]] = []
        if api_base:
            if mode == "azure":
                candidates.append((f"{api_base}/openai/models?api-version=2024-06-01", {"api-key": api_key}))
                candidates.append((f"{api_base}/models", {"Authorization": f"Bearer {api_key}", "api-key": api_key}))
            elif mode == "gemini":
                candidates.append((f"{api_base}/models", {"x-goog-api-key": api_key}))
                candidates.append((f"{api_base}/models", {"Authorization": f"Bearer {api_key}"}))
            else:
                candidates.append((f"{api_base}/models", {"Authorization": f"Bearer {api_key}"}))
                if not urlsplit(api_base).path.rstrip("/").endswith("/v1"):
                    candidates.append((f"{api_base}/v1/models", {"Authorization": f"Bearer {api_key}"}))
        elif mode == "openrouter":
            candidates.append(("https://openrouter.ai/api/v1/models", {"Authorization": f"Bearer {api_key}"}))
        elif mode == "gemini":
            candidates.append(("https://generativelanguage.googleapis.com/v1beta/models", {"x-goog-api-key": api_key}))
            is_gemini_native = True
        elif mode == "azure":
            raise ProviderError("Azure OpenAI requires an API Base URL.")
        else:
            candidates.append(("https://api.openai.com/v1/models", {"Authorization": f"Bearer {api_key}"}))

        await self.start()
        assert self._session is not None

        payload: Any = None
        used_endpoint = ""
        last_error: ProviderError | None = None
        for idx, (url, headers) in enumerate(candidates):
            try:
                async with self._session.get(
                    url, headers=headers, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=30, sock_connect=15)
                ) as response:
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.content.iter_chunked(256 * 1024):
                        total += len(chunk)
                        if total > MAX_MODELS_BYTES:
                            raise ProviderError("The provider's /models response is too large.")
                        chunks.append(chunk)
                    raw = b"".join(chunks).decode("utf-8", errors="replace")
                    status_code = response.status
            except ProviderError:
                raise
            except (TimeoutError, aiohttp.ClientError) as error:
                last_error = ProviderError(f"Couldn't fetch models from provider: {_sanitize_error_message(str(error), api_key)}")
                if idx + 1 < len(candidates):
                    continue
                raise last_error from error

            if status_code in (401, 403, 404, 405) and idx + 1 < len(candidates):
                last_error = ProviderError(f"Provider /models failed (HTTP {status_code}).")
                continue

            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as error:
                if not 200 <= status_code < 300:
                    last_error = ProviderError(f"Provider /models failed (HTTP {status_code}).")
                    if idx + 1 < len(candidates):
                        continue
                    raise last_error from error
                raise ProviderError("Provider returned unreadable JSON from /models.") from error

            if not 200 <= status_code < 300:
                detail = _sanitize_error_message(
                    str(
                        (parsed.get("error") or {}).get("message")
                        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict)
                        else parsed
                    ),
                    api_key,
                )
                raise ProviderError(f"Provider /models failed (HTTP {status_code}): {detail}")

            payload = parsed
            split_url = urlsplit(url)
            used_endpoint = f"{split_url.scheme}://{split_url.netloc}{split_url.path}"
            break

        if payload is None:
            raise last_error or ProviderError("Couldn't fetch models from provider.")

        ids: list[str] = []
        if isinstance(payload, dict):
            data = payload.get("data")
            models_list = payload.get("models")
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and isinstance(item.get("id"), str):
                        ids.append(item["id"])
                    elif isinstance(item, str):
                        ids.append(item)
            elif isinstance(models_list, list):
                for item in models_list:
                    if isinstance(item, dict):
                        if isinstance(item.get("id"), str):
                            ids.append(item["id"])
                        elif isinstance(item.get("name"), str):
                            name = item["name"].removeprefix("models/")
                            ids.append(f"gemini/{name}" if is_gemini_native else name)
                    elif isinstance(item, str):
                        ids.append(item)
        elif isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    if isinstance(item.get("id"), str):
                        ids.append(item["id"])
                    elif isinstance(item.get("name"), str):
                        ids.append(item["name"])
                elif isinstance(item, str):
                    ids.append(item)

        result = classify_models(ids)
        result["endpoint"] = used_endpoint
        return result

    async def test_connection(self, kind: Literal["text", "image"] = "text") -> dict[str, Any]:
        cfg = self._require_config()
        if kind == "image":
            images = await self.generate(
                prompt="A simple red circle on a white background",
                image_paths=[],
                aspect="1:1",
                size="1k",
                quality="fast",
                count=1,
                transparent=False,
            )
            return {"ok": True, "kind": "image", "model": cfg.image_model, "bytes": len(images[0])}

        await self.enhance("Reply with OK", [], "Reply briefly with OK.")
        return {"ok": True, "kind": "text", "model": cfg.text_model}


provider_client = ProviderClient()
