#!/usr/bin/env python3
"""Probe configured CKEY chat and image models (requests may be billed).

Examples:
  python scripts/test-ckey-models.py
  python scripts/test-ckey-models.py --text-only
  python scripts/test-ckey-models.py --image-only --save-image /tmp/ckey-test.png
  python scripts/test-ckey-models.py --image-model 'namespace/model-id' --text-only

Settings come from .env; exported environment variables take precedence. The
API key is never printed. Only standard-library modules are required.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
DEFAULT_PROMPT = "A simple studio photograph of one ripe red apple on a clean light-gray background."
MAX_OUTPUT_BYTES = 40 * 1024 * 1024


def load_env_file() -> None:
    if not ENV_FILE.is_file():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def post_json(url: str, api_key: str, payload: dict[str, Any], timeout: float) -> tuple[int, bytes, str]:
    encoded = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=encoded,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers.get("Content-Type", "")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"Network request failed: {str(error)[:300]}") from error


def safe_error(raw: bytes) -> str:
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return raw.decode("utf-8", errors="replace").strip().replace("\n", " ")[:500] or "empty response"
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("detail") or error
        else:
            message = error or data.get("message") or data.get("detail") or data
        return str(message).replace("\n", " ")[:500]
    return str(data)[:500]


def probe_text(base_url: str, api_key: str, model: str, timeout: float) -> bool:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with exactly: CKEY text test passed."}],
        "stream": False,
    }
    started = time.monotonic()
    try:
        status, raw, content_type = post_json(f"{base_url}/chat/completions", api_key, payload, timeout)
    except RuntimeError as error:
        print(f"TEXT {model}: FAIL · network error: {error}")
        return False
    elapsed = time.monotonic() - started
    if not 200 <= status < 300:
        print(f"TEXT {model}: FAIL · HTTP {status} · {safe_error(raw)}")
        return False
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        print(f"TEXT {model}: FAIL · HTTP {status} · response was not JSON ({content_type or 'unknown content type'})")
        return False
    choices = data.get("choices") if isinstance(data, dict) else None
    message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    if not isinstance(content, str) or not content.strip():
        print(f"TEXT {model}: FAIL · HTTP {status} · missing choices[0].message.content")
        return False
    print(f"TEXT {model}: OK · HTTP {status} · {elapsed:.1f}s · {content.strip()[:240]}")
    return True


def download_result(url: str, base_url: str, timeout: float) -> bytes:
    parsed = urlsplit(url)
    provider_host = (urlsplit(base_url).hostname or "").lower()
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("provider URL must use HTTPS without embedded credentials")
    try:
        port = parsed.port
    except ValueError as error:
        raise ValueError("provider URL has an invalid port") from error
    if parsed.hostname.lower() != provider_host or port not in (None, 443):
        raise ValueError("provider URL is outside the configured CKEY API host")
    request = urllib.request.Request(url, headers={"Accept": "image/png"}, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        if response.geturl() != url:
            raise ValueError("provider redirected the image URL")
        data = response.read(MAX_OUTPUT_BYTES + 1)
        if len(data) > MAX_OUTPUT_BYTES:
            raise ValueError("provider image exceeds 40 MiB")
        return data


def probe_image(base_url: str, api_key: str, model: str, prompt: str, timeout: float, output: Path | None) -> bool:
    payload = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "png",
        "background": "opaque",
    }
    started = time.monotonic()
    try:
        status, raw, content_type = post_json(f"{base_url}/images/generations", api_key, payload, timeout)
    except RuntimeError as error:
        print(f"IMAGE {model}: FAIL · network error: {error}")
        return False
    elapsed = time.monotonic() - started
    if not 200 <= status < 300:
        print(f"IMAGE {model}: FAIL · HTTP {status} · {safe_error(raw)}")
        return False
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        print(f"IMAGE {model}: FAIL · HTTP {status} · response was not JSON ({content_type or 'unknown content type'})")
        return False
    images = data.get("data") if isinstance(data, dict) else None
    item = images[0] if isinstance(images, list) and images and isinstance(images[0], dict) else None
    if not item:
        print(f"IMAGE {model}: FAIL · HTTP {status} · missing data[0]")
        return False
    encoded = item.get("b64_json")
    if isinstance(encoded, str) and encoded:
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            print(f"IMAGE {model}: FAIL · HTTP {status} · invalid b64_json")
            return False
        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            print(f"IMAGE {model}: FAIL · HTTP {status} · b64_json is not a PNG image")
            return False
        kind = "base64 PNG"
    elif isinstance(item.get("url"), str) and item["url"]:
        if not output:
            print(f"IMAGE {model}: OK · HTTP {status} · {elapsed:.1f}s · provider returned a URL (no download requested)")
            return True
        try:
            image_bytes = download_result(item["url"], base_url, timeout)
        except (ValueError, urllib.error.URLError, TimeoutError, OSError, asyncio.IncompleteReadError) as error:
            print(f"IMAGE {model}: FAIL · HTTP {status} · couldn't safely download provider image: {str(error)[:300]}")
            return False
        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            print(f"IMAGE {model}: FAIL · HTTP {status} · downloaded response is not a PNG image")
            return False
        kind = "downloaded PNG"
    else:
        print(f"IMAGE {model}: FAIL · HTTP {status} · data[0] has no b64_json or url")
        return False
    if not image_bytes:
        print(f"IMAGE {model}: FAIL · HTTP {status} · empty image bytes")
        return False
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(image_bytes)
        print(f"IMAGE {model}: OK · HTTP {status} · {elapsed:.1f}s · {len(image_bytes)} bytes · saved {output}")
    else:
        print(f"IMAGE {model}: OK · HTTP {status} · {elapsed:.1f}s · {len(image_bytes)} bytes · {kind}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--image-only", action="store_true", help="test only the configured image model (may be billed)")
    mode.add_argument("--text-only", action="store_true", help="test only the configured text model")
    parser.add_argument("--image-model", help="override CKEY_IMAGE_MODEL for this probe only")
    parser.add_argument("--text-model", help="override CKEY_TEXT_MODEL for this probe only")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, help="small prompt used for the image test")
    parser.add_argument("--timeout", type=float, default=180.0, help="per-request timeout in seconds")
    parser.add_argument("--save-image", type=Path, help="optionally save a returned PNG to this path")
    args = parser.parse_args()

    load_env_file()
    api_key = os.environ.get("CKEY_API_KEY", "").strip()
    if not api_key:
        print("CKEY_API_KEY is empty. Add it to .env; the key is never shown by this script.", file=sys.stderr)
        return 2
    base_url = os.environ.get("CKEY_API_BASE_URL", "https://api.xah.io/v1").strip().rstrip("/")
    if not base_url.startswith("https://"):
        print("CKEY_API_BASE_URL must use HTTPS.", file=sys.stderr)
        return 2
    image_model = (args.image_model or os.environ.get("CKEY_IMAGE_MODEL", "daongocson12022004/gpt-image-1.5")).strip()
    text_model = (args.text_model or os.environ.get("CKEY_TEXT_MODEL", "gpt-5.5")).strip()
    if not image_model or not text_model:
        print("CKEY_IMAGE_MODEL and CKEY_TEXT_MODEL must be non-empty.", file=sys.stderr)
        return 2

    print(f"CKEY endpoint: {base_url}")
    print(f"Image model: {image_model}")
    print(f"Text model: {text_model}")
    print("Provider requests may incur charges. No API key will be printed.")
    outcomes: list[bool] = []
    if not args.image_only:
        outcomes.append(probe_text(base_url, api_key, text_model, args.timeout))
    if not args.text_only:
        output = args.save_image.expanduser().resolve() if args.save_image else None
        outcomes.append(probe_image(base_url, api_key, image_model, args.prompt, args.timeout, output))
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
