#!/usr/bin/env python3
"""Test & benchmark GenZ image provider endpoints with KOL/product reference photos.

Reads GENZ_API_BASE / GENZ_API_KEY / GENZ_TEST_MODEL from .env.genz without ever printing the API key.

Usage:
  backend/.venv/bin/python scripts/test_genz_provider.py --list
  backend/.venv/bin/python scripts/test_genz_provider.py --model gpt-image-2.6 --image path/to/kol.jpg
  backend/.venv/bin/python scripts/test_genz_provider.py --benchmark --out-dir outputs/genz-benchmark --image path/to/kol.jpg
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env.genz"
OUTPUT_DIR = ROOT / "outputs"

GENZ_IMAGE_MODELS: list[str] = [
    "gpt-image-2",
    "gpt-image-2-4k",
    "gpt-image-2.5-flare",
    "gpt-image-2.5-flare-4k",
    "gpt-image-2.5-sunburst",
    "gpt-image-2.5-sunburst-4k",
    "gpt-image-2.6",
    "gpt-image-2.6-flare",
    "gpt-image-2.6-sunburst",
    "grok-imagine-image-2.0",
    "nano-banana-2",
    "nano-banana-2-2k",
    "nano-banana-2-4k",
]

DEFAULT_BENCHMARK_MODELS: list[str] = [
    "gpt-image-2",
    "gpt-image-2.5-flare",
    "gpt-image-2.5-sunburst",
    "gpt-image-2.6",
    "gpt-image-2.6-flare",
    "gpt-image-2.6-sunburst",
    "grok-imagine-image-2.0",
]

ASPECT_SIZES: dict[str, str] = {
    "1:1": "1024x1024",
    "16:9": "1536x1024",
    "9:16": "1024x1536",
    "4:5": "1024x1280",
    "3:4": "896x1184",
    "4:3": "1184x896",
}

DATA_URL_RE = re.compile(r"data:image/(?:png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=]+)")
URL_RE = re.compile(r"https://[^\s\"')\]>]+")


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def mask_key(key: str) -> str:
    if not key:
        return "(empty)"
    if len(key) <= 10:
        return "•••"
    return f"{key[:4]}•••{key[-4:]}"


def sanitize(text: str, secret: str) -> str:
    out = text.replace(secret, "***") if secret else text
    return out.strip().replace("\r", " ").replace("\n", " ")[:400]


def slug(text: str, limit: int = 40) -> str:
    return re.sub(r"[^a-z0-9.-]+", "-", text.lower()).strip("-")[:limit] or "model"


def normalize_image(path: Path) -> tuple[bytes, str]:
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGB")
        img.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90, optimize=True)
        return buf.getvalue(), "image/jpeg"


def base_candidates(api_base: str) -> list[str]:
    clean = api_base.rstrip("/")
    out = [clean]
    if clean.endswith("/v1"):
        out.append(clean[:-3])
    else:
        out.append(f"{clean}/v1")
    return out


async def probe_models(session: aiohttp.ClientSession, api_base: str, api_key: str) -> None:
    headers = {"Authorization": f"Bearer {api_key}", "x-api-key": api_key}
    for base in base_candidates(api_base):
        url = f"{base}/models"
        t0 = time.monotonic()
        try:
            async with session.get(url, headers=headers) as resp:
                elapsed = time.monotonic() - t0
                body = await resp.text()
                print(f"GET {url} -> HTTP {resp.status} ({elapsed:.2f}s)")
                if not 200 <= resp.status < 300:
                    print(f"  detail: {sanitize(body, api_key)}")
                    continue
                data = json.loads(body)
                items = data.get("data", data) if isinstance(data, dict) else data
                ids = sorted(
                    {
                        str(item.get("id") if isinstance(item, dict) else item).strip()
                        for item in (items if isinstance(items, list) else [])
                    }
                )
                print(f"  total models returned: {len(ids)}")
                matched = [m for m in GENZ_IMAGE_MODELS if m in ids]
                missing = [m for m in GENZ_IMAGE_MODELS if m not in ids]
                print(f"  matched GenZ image models ({len(matched)}/{len(GENZ_IMAGE_MODELS)}): {matched}")
                if missing:
                    print(f"  not listed (may still be callable): {missing}")
                return
        except Exception as err:
            print(f"GET {url} -> ERROR: {sanitize(str(err), api_key)}")


def extract_image_bytes_from_json(payload: Any) -> tuple[bytes | None, str | None]:
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, dict):
                if isinstance(first.get("b64_json"), str) and first["b64_json"]:
                    return base64.b64decode(first["b64_json"]), None
                if isinstance(first.get("url"), str) and first["url"]:
                    return None, first["url"]
        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message") if isinstance(choices[0], dict) else None
            content = msg.get("content") if isinstance(msg, dict) else None
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict):
                        if part.get("type") == "image_url":
                            u = (part.get("image_url") or {}).get("url", "")
                            if u.startswith("data:image/"):
                                m = DATA_URL_RE.search(u)
                                if m:
                                    return base64.b64decode(m.group(1)), None
                            elif u.startswith("https://"):
                                return None, u
            if isinstance(content, str):
                m = DATA_URL_RE.search(content)
                if m:
                    return base64.b64decode(m.group(1)), None
                um = URL_RE.search(content)
                if um:
                    return None, um.group(0)
    return None, None


async def download_image(session: aiohttp.ClientSession, url: str, api_key: str) -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise RuntimeError(f"Refusing non-HTTPS image URL: {sanitize(url, api_key)}")
    async with session.get(url) as resp:
        if not 200 <= resp.status < 300:
            raise RuntimeError(f"Image download failed: HTTP {resp.status}")
        return await resp.read()


def save_png(raw: bytes, model: str, route_tag: str, out_dir: Path | None) -> tuple[Path, int, int, int]:
    target_dir = out_dir or OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw)) as img:
        w, h = img.size
        if out_dir is not None:
            out = target_dir / f"{slug(model)}.png"
        else:
            ts = time.strftime("%Y%m%d-%H%M%S")
            out = target_dir / f"genz-test-{slug(model)}-{route_tag}-{ts}.png"
        img.save(out, format="PNG")
    kb = len(raw) // 1024
    print(f"  SAVED [{model}]: {out} ({w}x{h}, {kb} KB)")
    return out, w, h, kb


async def test_image_model(
    session: aiohttp.ClientSession,
    api_base: str,
    api_key: str,
    model: str,
    img_bytes: bytes,
    mime: str,
    prompt: str,
    aspect: str,
    out_dir: Path | None,
) -> dict[str, Any]:
    size = ASPECT_SIZES.get(aspect, "1024x1024")
    headers = {"Authorization": f"Bearer {api_key}"}

    # 1) Try /images/edits (multipart)
    edit_url = f"{api_base.rstrip('/')}/images/edits"
    form = aiohttp.FormData()
    form.add_field("model", model)
    form.add_field("prompt", prompt)
    form.add_field("size", size)
    form.add_field("n", "1")
    form.add_field("image", img_bytes, filename="kol-ref.jpg", content_type=mime)

    t0 = time.monotonic()
    last_status = 0
    last_error = ""
    try:
        async with session.post(edit_url, headers=headers, data=form) as resp:
            elapsed = round(time.monotonic() - t0, 2)
            last_status = resp.status
            body = await resp.text()
            print(f"POST /images/edits [{model}] -> HTTP {resp.status} ({elapsed:.2f}s)")
            if 200 <= resp.status < 300:
                payload = json.loads(body)
                raw, url = extract_image_bytes_from_json(payload)
                if raw is None and url:
                    raw = await download_image(session, url, api_key)
                if raw:
                    out, w, h, kb = save_png(raw, model, "edit", out_dir)
                    return {
                        "model": model,
                        "ok": True,
                        "route": "/images/edits",
                        "status": resp.status,
                        "elapsed_s": elapsed,
                        "width": w,
                        "height": h,
                        "kb": kb,
                        "file": str(out),
                        "error": None,
                    }
                last_error = f"No image data in response: {sanitize(body, api_key)}"
                print(f"  [{model}] {last_error}")
            else:
                last_error = sanitize(body, api_key)
                print(f"  [{model}] detail: {last_error}")
                if resp.status not in (404, 405):
                    return {
                        "model": model,
                        "ok": False,
                        "route": "/images/edits",
                        "status": resp.status,
                        "elapsed_s": elapsed,
                        "width": 0,
                        "height": 0,
                        "kb": 0,
                        "file": None,
                        "error": last_error,
                    }
    except Exception as err:
        elapsed = round(time.monotonic() - t0, 2)
        last_error = sanitize(str(err), api_key)
        print(f"POST /images/edits [{model}] -> ERROR ({elapsed:.2f}s): {last_error}")
        return {
            "model": model,
            "ok": False,
            "route": "/images/edits",
            "status": last_status,
            "elapsed_s": elapsed,
            "width": 0,
            "height": 0,
            "kb": 0,
            "file": None,
            "error": last_error,
        }

    # 2) Fallback probe: /chat/completions with multimodal image_url
    chat_url = f"{api_base.rstrip('/')}/chat/completions"
    data_url = f"data:{mime};base64,{base64.b64encode(img_bytes).decode('ascii')}"
    chat_body = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "stream": False,
    }
    t0 = time.monotonic()
    try:
        async with session.post(chat_url, headers={**headers, "Content-Type": "application/json"}, json=chat_body) as resp:
            elapsed = round(time.monotonic() - t0, 2)
            last_status = resp.status
            body = await resp.text()
            print(f"POST /chat/completions [{model}] -> HTTP {resp.status} ({elapsed:.2f}s)")
            if 200 <= resp.status < 300:
                payload = json.loads(body)
                raw, url = extract_image_bytes_from_json(payload)
                if raw is None and url:
                    raw = await download_image(session, url, api_key)
                if raw:
                    out, w, h, kb = save_png(raw, model, "chat", out_dir)
                    return {
                        "model": model,
                        "ok": True,
                        "route": "/chat/completions",
                        "status": resp.status,
                        "elapsed_s": elapsed,
                        "width": w,
                        "height": h,
                        "kb": kb,
                        "file": str(out),
                        "error": None,
                    }
                last_error = f"No image data in response: {sanitize(body, api_key)}"
                print(f"  [{model}] {last_error}")
            else:
                last_error = sanitize(body, api_key)
                print(f"  [{model}] detail: {last_error}")
    except Exception as err:
        elapsed = round(time.monotonic() - t0, 2)
        last_error = sanitize(str(err), api_key)
        print(f"POST /chat/completions [{model}] -> ERROR ({elapsed:.2f}s): {last_error}")

    return {
        "model": model,
        "ok": False,
        "route": "/chat/completions",
        "status": last_status,
        "elapsed_s": elapsed,
        "width": 0,
        "height": 0,
        "kb": 0,
        "file": None,
        "error": last_error,
    }


async def main() -> int:
    parser = argparse.ArgumentParser(description="Test & benchmark GenZ image provider with KOL reference photos.")
    parser.add_argument("--list", action="store_true", help="List available models and match against GenZ image catalog.")
    parser.add_argument("--benchmark", action="store_true", help="Run all 7 standard-tier GenZ image models side-by-side.")
    parser.add_argument("--models", help="Comma-separated list of model IDs to test.")
    parser.add_argument("--model", help="Single model id to test (defaults to GENZ_TEST_MODEL from .env.genz).")
    parser.add_argument("--out-dir", help="Save outputs directly into this directory as <model>.png + results.json.")
    parser.add_argument("--concurrency", type=int, default=3, help="Max concurrent model requests in benchmark mode.")
    parser.add_argument("--image", help="Path to KOL/product reference image.")
    parser.add_argument(
        "--prompt",
        default=(
            "Keep the exact same woman from the attached KOL reference photo (exact face, eyes, smile, dimple, hair). "
            "Clean commercial skincare portrait holding a minimalist frosted glass serum bottle in soft studio lighting, "
            "no text or watermarks."
        ),
        help="Prompt for the test edit/generation.",
    )
    parser.add_argument("--aspect", default="1:1", choices=sorted(ASPECT_SIZES.keys()), help="Target aspect ratio.")
    args = parser.parse_args()

    env = load_env(ENV_FILE)
    api_base = env.get("GENZ_API_BASE", "https://1gw.gwai.cloud/v1").rstrip("/")
    api_key = env.get("GENZ_API_KEY", "").strip()

    print(f"Provider base : {api_base}")
    print(f"API key       : {mask_key(api_key)}")
    print(f"Catalog count : {len(GENZ_IMAGE_MODELS)} GenZ image models")

    if not api_key:
        print(f"\nERROR: GENZ_API_KEY is empty in {ENV_FILE}. Paste your key and re-run.", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None
    timeout = aiohttp.ClientTimeout(total=240, sock_connect=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        if args.list:
            await probe_models(session, api_base, api_key)

        if args.image:
            img_path = Path(args.image).expanduser()
            if not img_path.is_file():
                print(f"ERROR: Image file not found: {img_path}", file=sys.stderr)
                return 2
            img_bytes, mime = normalize_image(img_path)

            if args.models:
                selected = [m.strip() for m in args.models.split(",") if m.strip()]
            elif args.benchmark:
                selected = list(DEFAULT_BENCHMARK_MODELS)
            else:
                selected = [(args.model or env.get("GENZ_TEST_MODEL") or "gpt-image-2.6").strip()]

            if out_dir is not None:
                out_dir.mkdir(parents=True, exist_ok=True)
                ref_copy = out_dir / "00-kol-reference.jpg"
                shutil.copy2(img_path, ref_copy)
                print(f"Saved reference: {ref_copy}")

            print(f"Running {len(selected)} model(s) (concurrency={max(1, args.concurrency)}): {selected}\n")
            sem = asyncio.Semaphore(max(1, args.concurrency))

            async def _run_one(model_id: str) -> dict[str, Any]:
                async with sem:
                    return await test_image_model(session, api_base, api_key, model_id, img_bytes, mime, args.prompt, args.aspect, out_dir)

            results = await asyncio.gather(*(_run_one(m) for m in selected))
            if out_dir is not None:
                report_path = out_dir / "results.json"
                report_path.write_text(json.dumps({"prompt": args.prompt, "aspect": args.aspect, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
                print(f"\nSaved report: {report_path}")

            ok_count = sum(1 for r in results if r["ok"])
            print(f"\nSUMMARY: {ok_count}/{len(results)} succeeded")
            return 0 if ok_count > 0 else 1

        if not args.list:
            await probe_models(session, api_base, api_key)
            print("\nTip: pass --benchmark --out-dir outputs/genz-benchmark --image <path-to-kol.jpg> to compare models.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
