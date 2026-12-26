"""Cloud neural TTS (edge-tts, zero local models) and BGM audio mixing via FFmpeg."""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import aiohttp

from . import db

log = logging.getLogger("studio.tts")

DEFAULT_VOICE = "en-US-AndrewMultilingualNeural"
DEFAULT_CKEY_TTS_BASE = "https://api.xah.io/v1"
CKEY_VOICE_PRESETS: list[str] = ["onyx", "echo", "fable", "alloy", "nova", "coral", "shimmer", "sage", "ash"]
_CKEY_DROPDOWN_VOICES: list[str] = ["onyx", "echo", "fable", "alloy", "nova", "coral"]
_CKEY_VOICE_ROLES: dict[str, str] = {
    "onyx": "MC Trầm Ấm · Kể chuyện",
    "echo": "MC Nam · Lịch sử / Tài liệu",
    "fable": "Giọng Kể Chuyện · Biểu cảm",
    "alloy": "Trung tính · Giải thích",
    "nova": "MC Nữ · Cuốn hút",
    "coral": "Nữ Trẻ · Hiện đại",
}
_TTS_MODEL_RE = re.compile(
    r"tts|speech|elevenlabs|voice|audio|minimax|kokoro|playht|cartesia|fish|vieneu|speakvela",
    re.IGNORECASE,
)
_PREVIEW_DEFAULT_TEXT = "Bạn có biết... chỉ một thay đổi nhỏ mỗi ngày, sau một năm sẽ tạo ra khác biệt gấp ba mươi bảy lần?"

VOICE_OPTIONS: list[dict[str, str]] = [
    {"id": "en-US-AndrewMultilingualNeural", "label": "Adam Style · Nam trầm HD (Việt/Anh)", "lang": "multi"},
    {"id": "en-US-BrianMultilingualNeural", "label": "Brian · Nam quảng cáo HD (Việt/Anh)", "lang": "multi"},
    {"id": "en-US-AvaMultilingualNeural", "label": "Ava · Nữ TikTok HD (Việt/Anh)", "lang": "multi"},
    {"id": "en-US-EmmaMultilingualNeural", "label": "Emma · Nữ trẻ trung HD (Việt/Anh)", "lang": "multi"},
    {"id": "vieneu:default", "label": "VieNeu · Giọng Việt Tự Nhiên (cần VIENEU_API_KEY)", "lang": "vi"},
    {"id": "elevenlabs:pNInz6obpgDQGcFmaJgB", "label": "ElevenLabs · Adam (cần ELEVENLABS_API_KEY)", "lang": "multi"},
    {"id": "none", "label": "No voiceover", "lang": ""},
]

LEGACY_VOICE_MAP: dict[str, str] = {
    "vi-VN-HoaiMyNeural": "en-US-AvaMultilingualNeural",
    "vi-VN-NamMinhNeural": "en-US-AndrewMultilingualNeural",
    "en-US-JennyNeural": "en-US-AvaMultilingualNeural",
    "en-US-AndrewNeural": "en-US-AndrewMultilingualNeural",
}

BGM_OPTIONS: list[dict[str, str]] = [
    {"id": "upbeat", "label": "Upbeat Pop"},
    {"id": "ambient", "label": "Warm Studio"},
    {"id": "custom", "label": "Uploaded MP3"},
    {"id": "none", "label": "No music"},
]

VALID_VOICES: set[str] = {v["id"] for v in VOICE_OPTIONS} | set(LEGACY_VOICE_MAP.keys())
VALID_BGM: set[str] = {b["id"] for b in BGM_OPTIONS}
ALLOWED_AUDIO_EXTENSIONS: set[str] = {".mp3", ".wav", ".m4a", ".aac", ".ogg"}
_VOCAL_MASTER_CHAIN = (
    "aresample=44100,aformat=channel_layouts=stereo,"
    "highpass=f=75,"
    "equalizer=f=145:t=q:w=1.1:g=3.2,"
    "equalizer=f=420:t=q:w=1.4:g=-1.5,"
    "equalizer=f=3200:t=q:w=1.4:g=2.0,"
    "equalizer=f=6800:t=q:w=1.8:g=-1.2,"
    "acompressor=threshold=-16dB:ratio=3.0:attack=8:release=110,volume=1.22"
)


def is_tts_available() -> bool:
    return importlib.util.find_spec("edge_tts") is not None


def _mask_key(key: str) -> str:
    clean = key.strip()
    if not clean:
        return ""
    if len(clean) <= 6:
        return "•••"
    prefix = "sk-" if clean.startswith("sk-") else ""
    return f"{prefix}•••{clean[-4:]}"


def _clean_ckey_base(raw: str | None) -> str:
    val = (raw or "").strip().rstrip("/")
    return val or DEFAULT_CKEY_TTS_BASE


def get_ckey_tts_secret_config() -> dict[str, Any]:
    """Load CKEY TTS credentials from SQLite with .env fallbacks. Never return directly to clients."""
    stored: dict[str, Any] = {}
    try:
        raw = db.get_setting("ckey_tts")
        if isinstance(raw, dict):
            stored = raw
    except Exception:
        stored = {}

    env_key = (os.environ.get("CKEY_TTS_API_KEY") or os.environ.get("CKEY_API_KEY") or "").strip()
    env_base = (os.environ.get("CKEY_TTS_BASE_URL") or os.environ.get("CKEY_API_BASE_URL") or "").strip()
    env_model = (os.environ.get("CKEY_TTS_MODEL") or "").strip()

    stored_key = str(stored.get("apiKey") or "").strip()
    api_key = stored_key or env_key
    has_base_key = "baseUrl" in stored
    raw_base = str(stored.get("baseUrl") or "").strip().rstrip("/") if has_base_key else env_base.rstrip("/")
    base_url = raw_base
    raw_mode = str(stored.get("providerMode") or "").strip().lower()
    if raw_mode not in ("auto", "openai", "gemini", "openrouter", "azure", "custom_openai"):
        raw_mode = "custom_openai" if base_url else "auto"
    model = str(stored.get("model") or env_model or "").strip()
    voice = str(stored.get("voice") or "onyx").strip() or "onyx"
    raw_models = stored.get("models")
    models = [str(m).strip() for m in raw_models if isinstance(m, str) and m.strip()] if isinstance(raw_models, list) else []
    if model and model not in models:
        models = [model, *models]
    return {
        "providerMode": raw_mode,
        "baseUrl": base_url,
        "apiKey": api_key,
        "hasStoredKey": bool(stored_key),
        "hasEnvKey": bool(env_key),
        "model": model,
        "voice": voice,
        "models": models[:60],
    }


def public_ckey_tts_config() -> dict[str, Any]:
    """Return non-secret TTS endpoint settings safe for API responses and the Web UI."""
    cfg = get_ckey_tts_secret_config()
    return {
        "providerMode": cfg["providerMode"],
        "baseUrl": cfg["baseUrl"],
        "configured": bool(cfg["apiKey"]),
        "hasStoredKey": bool(cfg["hasStoredKey"]),
        "hasEnvKey": bool(cfg["hasEnvKey"]),
        "apiKeyPreview": _mask_key(cfg["apiKey"]),
        "model": cfg["model"],
        "voice": cfg["voice"],
        "models": cfg["models"],
    }


def save_ckey_tts_config(
    *,
    provider_mode: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    voice: str | None = None,
    models: list[str] | None = None,
) -> dict[str, Any]:
    """Persist TTS endpoint settings in SQLite, merging omitted fields and supporting __CLEAR__ for api_key."""
    current: dict[str, Any] = {}
    try:
        raw = db.get_setting("ckey_tts")
        if isinstance(raw, dict):
            current = dict(raw)
    except Exception:
        current = {}

    if provider_mode is not None:
        norm_mode = provider_mode.strip().lower()
        if norm_mode in ("auto", "openai", "gemini", "openrouter", "azure", "custom_openai"):
            current["providerMode"] = norm_mode

    if base_url is not None:
        current["baseUrl"] = base_url.strip().rstrip("/")
    elif "baseUrl" not in current:
        current["baseUrl"] = str(get_ckey_tts_secret_config()["baseUrl"] or "").strip().rstrip("/")

    if api_key is not None:
        stripped = api_key.strip()
        if stripped == "__CLEAR__":
            current["apiKey"] = ""
        elif stripped:
            current["apiKey"] = stripped

    if model is not None:
        current["model"] = model.strip()[:160]
    if voice is not None:
        current["voice"] = voice.strip()[:80] or "alloy"
    if models is not None:
        deduped = list(dict.fromkeys(m.strip()[:160] for m in models if isinstance(m, str) and m.strip()))
        current["models"] = deduped[:60]

    db.set_setting("ckey_tts", current)
    return public_ckey_tts_config()


def is_valid_voice(voice: str) -> bool:
    clean = (voice or "").strip()
    if clean in VALID_VOICES:
        return True
    if clean.startswith("ckey:") and len(clean) <= 180 and "|" in clean[5:]:
        model, vname = clean[5:].split("|", 1)
        return bool(model.strip() and vname.strip())
    return False


def _short_model_label(model_id: str) -> str:
    tail = model_id.rsplit("/", 1)[-1]
    return tail[:28] if len(tail) > 28 else tail


def list_voice_options() -> list[dict[str, str]]:
    """Return dynamic CKEY TTS voice options (when configured) followed by built-in voices."""
    cfg = get_ckey_tts_secret_config()
    dynamic: list[dict[str, str]] = []
    seen: set[str] = set()
    if cfg["apiKey"]:
        active_model = cfg["model"] or (cfg["models"][0] if cfg["models"] else "")
        if active_model:
            short = _short_model_label(active_model)
            custom_voice = cfg["voice"] or "onyx"
            vlist = [custom_voice, *[v for v in _CKEY_DROPDOWN_VOICES if v != custom_voice]]
            for vname in vlist:
                vid = f"ckey:{active_model}|{vname}"
                if vid not in seen and len(vid) <= 180:
                    seen.add(vid)
                    role = _CKEY_VOICE_ROLES.get(vname.lower(), vname)
                    label = (
                        f"TTS API · {short} · {vname} ({role})" if vname.lower() in _CKEY_VOICE_ROLES else f"TTS API · {short} · {vname}"
                    )
                    dynamic.append({"id": vid, "label": label, "lang": "multi"})
        for alt_model in cfg["models"][:6]:
            if alt_model == active_model:
                continue
            vid = f"ckey:{alt_model}|onyx"
            if vid not in seen and len(vid) <= 180:
                seen.add(vid)
                dynamic.append(
                    {"id": vid, "label": f"TTS API · {_short_model_label(alt_model)} · onyx ({_CKEY_VOICE_ROLES['onyx']})", "lang": "multi"}
                )
    return [*dynamic, *VOICE_OPTIONS]


async def list_ckey_tts_models(*, base_url: str | None = None, api_key: str | None = None) -> dict[str, Any]:
    """Fetch available models from CKEY's OpenAI-compatible /models endpoint and store TTS models."""
    cfg = get_ckey_tts_secret_config()
    effective_base = _clean_ckey_base(base_url or cfg["baseUrl"])
    effective_key = (api_key or "").strip() or cfg["apiKey"]
    if not effective_key:
        raise RuntimeError("Vui lòng nhập CKEY API Key trước khi tải danh sách giọng.")

    candidates = [f"{effective_base}/models"]
    if not effective_base.endswith("/v1"):
        candidates.append(f"{effective_base}/v1/models")

    headers = {"Authorization": f"Bearer {effective_key}", "Accept": "application/json"}
    last_err = ""
    payload: Any = None
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        for url in candidates:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        payload = await resp.json(content_type=None)
                        break
                    detail = (await resp.text())[:220]
                    last_err = f"HTTP {resp.status}: {detail}"
            except Exception as exc:
                last_err = str(exc)

    if payload is None:
        raise RuntimeError(f"Không tải được danh sách model từ CKEY ({last_err or 'no response'}).")

    raw_items = payload.get("data") if isinstance(payload, dict) else payload
    items_list = raw_items if isinstance(raw_items, list) else []
    all_ids = sorted(
        {str(item.get("id") or "").strip() for item in items_list if isinstance(item, dict) and str(item.get("id") or "").strip()}
    )
    tts_models = [mid for mid in all_ids if _TTS_MODEL_RE.search(mid)]
    selected_list = tts_models if tts_models else all_ids
    next_model = cfg["model"] if cfg["model"] and cfg["model"] in selected_list else (selected_list[0] if selected_list else "")
    saved = save_ckey_tts_config(
        base_url=effective_base,
        api_key=effective_key if (api_key or "").strip() else None,
        model=next_model,
        models=selected_list,
    )
    return {"models": selected_list, "allModels": all_ids, "total": len(selected_list), "config": saved}


def _rate_to_speed(rate: str) -> float:
    raw = (rate or "").strip().rstrip("%")
    try:
        pct = float(raw)
    except ValueError:
        return 1.06
    return round(max(0.75, min(1.35, 1.0 + pct / 100.0)), 2)


async def _synthesize_ckey(text: str, model: str, voice_name: str, rate: str, out_path: Path) -> None:
    cfg = get_ckey_tts_secret_config()
    api_key = cfg["apiKey"]
    if not api_key:
        raise RuntimeError("No TTS API key is configured. Open API → TTS to configure.")
    raw_base = str(cfg.get("baseUrl") or "").strip().rstrip("/")
    url = f"{raw_base}/audio/speech" if raw_base else "https://api.openai.com/v1/audio/speech"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Accept": "audio/mpeg"}
    payload = {
        "model": model,
        "input": text,
        "voice": voice_name or "alloy",
        "response_format": "mp3",
        "speed": _rate_to_speed(rate),
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45)) as session:
        async with session.post(url, json=payload, headers=headers) as resp:
            if resp.status != 200:
                detail = (await resp.text())[:240]
                raise RuntimeError(f"TTS API failed (HTTP {resp.status}): {detail}")
            audio_bytes = await resp.read()
            if not audio_bytes:
                raise RuntimeError("TTS API returned empty audio.")
            out_path.write_bytes(audio_bytes)


async def synthesize_preview(voice: str, rate: str = "+6%", text: str | None = None) -> bytes:
    """Synthesize a short MP3 sample so users can audition voices directly in Video Studio."""
    sample = (text or "").strip()[:260] or _PREVIEW_DEFAULT_TEXT
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "preview.mp3"
        await _synthesize_one(sample, voice, rate, out_path)
        if not out_path.is_file() or out_path.stat().st_size == 0:
            raise RuntimeError("Không tạo được file nghe thử giọng đọc.")
        return out_path.read_bytes()


def probe_audio_duration(path: Path) -> float:
    if not path.is_file() or not shutil.which("ffprobe"):
        return 0.0
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(path),
            ],
            timeout=20,
        )
        return max(0.0, float(out.decode("utf-8", errors="replace").strip() or 0.0))
    except Exception:
        return 0.0


def _chunk_tts_text(text: str, limit: int = 180) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    cur = ""
    for w in words:
        nxt = f"{cur} {w}".strip()
        if len(nxt) > limit and cur:
            chunks.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        chunks.append(cur)
    return chunks or [text[:limit]]


async def _synthesize_google_tts(text: str, lang: str, out_path: Path) -> None:
    parts: list[bytes] = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        for chunk in _chunk_tts_text(text, 180):
            qs = urlencode({"ie": "UTF-8", "client": "tw-ob", "tl": lang, "q": chunk})
            url = f"https://translate.google.com/translate_tts?{qs}"
            async with session.get(url, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"Google TTS HTTP {resp.status}")
                parts.append(await resp.read())
    out_path.write_bytes(b"".join(parts))


def trim_voice_silence(path: Path) -> float:
    """Strip leading/trailing and long mid-sentence dead air via FFmpeg (auto-editor pattern)."""
    orig_dur = probe_audio_duration(path)
    if not path.is_file() or not shutil.which("ffmpeg") or orig_dur <= 0.35:
        return orig_dur
    tmp = path.with_suffix(".trim.mp3")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(path),
        "-af",
        "silenceremove=start_periods=1:start_threshold=-44dB:stop_periods=-1:stop_duration=0.22:stop_threshold=-44dB",
        "-c:a",
        "libmp3lame",
        "-q:a",
        "3",
        str(tmp),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=45)
        if proc.returncode == 0:
            new_dur = probe_audio_duration(tmp)
            if new_dur > 0.25:
                tmp.replace(path)
                return new_dur
        tmp.unlink(missing_ok=True)
    except Exception:
        tmp.unlink(missing_ok=True)
    return orig_dur


async def _synthesize_vieneu(text: str, voice_name: str, out_path: Path) -> None:
    api_key = (os.environ.get("STUDIO_VIENEU_API_KEY") or os.environ.get("VIENEU_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("VieNeu TTS requires STUDIO_VIENEU_API_KEY or VIENEU_API_KEY in .env")
    base_url = (os.environ.get("STUDIO_VIENEU_BASE_URL") or os.environ.get("VIENEU_BASE_URL") or "https://api.vieneu.io/api/v1").rstrip("/")
    url = f"{base_url}/audio/speech"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Accept": "audio/mpeg"}
    payload = {
        "model": (os.environ.get("VIENEU_MODEL") or "vieneu-v4").strip(),
        "voice": voice_name or "default",
        "input": text,
        "response_format": "mp3",
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        async with session.post(url, json=payload, headers=headers) as resp:
            if resp.status != 200:
                detail = (await resp.text())[:240]
                raise RuntimeError(f"VieNeu API failed (HTTP {resp.status}): {detail}")
            out_path.write_bytes(await resp.read())


async def _synthesize_elevenlabs(text: str, voice_id: str, out_path: Path) -> None:
    api_key = (os.environ.get("STUDIO_ELEVENLABS_API_KEY") or os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("ElevenLabs Adam requires STUDIO_ELEVENLABS_API_KEY or ELEVENLABS_API_KEY in .env")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"}
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.82, "style": 0.35, "use_speaker_boost": True},
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        async with session.post(url, json=payload, headers=headers) as resp:
            if resp.status != 200:
                detail = (await resp.text())[:240]
                raise RuntimeError(f"ElevenLabs API failed (HTTP {resp.status}): {detail}")
            out_path.write_bytes(await resp.read())


def _detect_lang(text: str, voice: str) -> str:
    if voice.lower().startswith("vi"):
        return "vi"
    if any("\u00c0" <= ch <= "\u1ef9" for ch in text):
        return "vi"
    return "en"


async def _synthesize_one(text: str, voice: str, rate: str, out_path: Path) -> tuple[float, list[dict[str, Any]]]:
    safe_rate = rate.strip() if rate and rate.strip() else "+6%"
    if not safe_rate.startswith(("+", "-")):
        safe_rate = f"+{safe_rate}"
    if voice.startswith("ckey:"):
        if "|" not in voice[5:]:
            raise RuntimeError(f"Invalid CKEY voice ID: {voice}")
        model, voice_name = voice[5:].split("|", 1)
        await _synthesize_ckey(text, model.strip(), voice_name.strip(), safe_rate, out_path)
        return await asyncio.to_thread(trim_voice_silence, out_path), []
    if voice.startswith("vieneu:"):
        voice_name = voice.split(":", 1)[1].strip() or "default"
        await _synthesize_vieneu(text, voice_name, out_path)
        return await asyncio.to_thread(trim_voice_silence, out_path), []
    if voice.startswith("elevenlabs:"):
        voice_id = voice.split(":", 1)[1].strip() or "pNInz6obpgDQGcFmaJgB"
        await _synthesize_elevenlabs(text, voice_id, out_path)
        return await asyncio.to_thread(trim_voice_silence, out_path), []

    resolved = LEGACY_VOICE_MAP.get(voice, voice)
    candidates = [resolved] + ([DEFAULT_VOICE] if resolved != DEFAULT_VOICE else [])
    last_err: Exception | None = None
    for idx, candidate in enumerate(candidates):
        for attempt in range(2):
            try:
                import edge_tts

                kwargs: dict[str, Any] = {"text": text, "voice": candidate, "rate": safe_rate}
                if "boundary" in inspect.signature(edge_tts.Communicate.__init__).parameters:
                    kwargs["boundary"] = "WordBoundary"
                communicate = edge_tts.Communicate(**kwargs)
                audio_parts: list[bytes] = []
                words: list[dict[str, Any]] = []
                async for chunk in communicate.stream():
                    ctype = chunk.get("type")
                    if ctype == "audio":
                        data = chunk.get("data")
                        if isinstance(data, (bytes, bytearray)):
                            audio_parts.append(bytes(data))
                    elif ctype == "WordBoundary":
                        word_text = str(chunk.get("text") or "").strip()
                        if word_text:
                            offset_s = float(chunk.get("offset") or 0.0) / 1e7
                            dur_s = float(chunk.get("duration") or 0.0) / 1e7
                            words.append({"text": word_text, "start": round(offset_s, 3), "end": round(offset_s + dur_s, 3)})
                if not audio_parts:
                    raise RuntimeError("edge-tts returned no audio chunks")
                out_path.write_bytes(b"".join(audio_parts))
                orig_dur = await asyncio.to_thread(probe_audio_duration, out_path)
                trimmed_dur = await asyncio.to_thread(trim_voice_silence, out_path)
                if words and orig_dur > 0.1 and trimmed_dur > 0.1:
                    scale = trimmed_dur / orig_dur
                    for w in words:
                        w["start"] = round(max(0.0, min(trimmed_dur, float(w["start"]) * scale)), 3)
                        w["end"] = round(max(w["start"], min(trimmed_dur, float(w["end"]) * scale)), 3)
                return trimmed_dur, words
            except Exception as err:
                last_err = err
                if attempt == 0:
                    await asyncio.sleep(0.8)
                elif idx + 1 < len(candidates):
                    log.warning("edge-tts voice %s failed (%s); retrying with %s", candidate, err, candidates[idx + 1])

    lang = _detect_lang(text, voice)
    log.warning("edge-tts failed (%s); falling back to Google TTS (%s)", last_err, lang)
    await _synthesize_google_tts(text, lang, out_path)
    return await asyncio.to_thread(trim_voice_silence, out_path), []


def _concat_with_padding(clips: list[tuple[Path, float]], out_path: Path) -> Path:
    """Pad each scene clip to its exact target duration and concatenate cleanly into one MP3."""
    if not clips:
        raise ValueError("No voiceover clips to concatenate.")
    cmd: list[str] = ["ffmpeg", "-v", "error", "-y"]
    filter_parts: list[str] = []
    labels: list[str] = []
    for idx, (clip_path, target_dur) in enumerate(clips):
        dur = max(0.5, round(target_dur, 3))
        if clip_path.is_file() and probe_audio_duration(clip_path) > 0.05:
            cmd.extend(["-i", str(clip_path)])
            filter_parts.append(
                f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,apad=whole_dur={dur},atrim=0:{dur}[a{idx}]"
            )
        else:
            cmd.extend(["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=44100:cl=stereo"])
            filter_parts.append(f"[{idx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]")
        labels.append(f"[a{idx}]")
    filter_parts.append(f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[out]")
    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-c:a", "libmp3lame", "-q:a", "3", str(out_path)])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg voiceover concat failed: {proc.stderr[:300]}")
    return out_path


async def synthesize_storyboard_voiceover(
    scenes: list[dict[str, Any]],
    *,
    voice: str,
    rate: str,
    work_dir: Path,
    beat_pause: float = 0.15,
    min_scene_duration: float = 1.5,
) -> dict[str, Any]:
    """Synthesize per-scene cloud TTS clips in parallel and lock storyboard timings to actual speech."""
    if not voice or voice == "none":
        raise ValueError("Voiceover is disabled.")
    if not is_tts_available():
        raise RuntimeError("edge-tts is not installed in this runtime.")
    if not scenes:
        raise ValueError("Storyboard has no scenes for voiceover.")

    tts_dir = work_dir / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)

    texts: list[str] = []
    for scene in scenes:
        spoken = str(scene.get("voiceover") or scene.get("caption") or scene.get("title") or "").strip()
        texts.append(spoken)

    async def _gen_idx(idx: int, text: str) -> tuple[Path, float, list[dict[str, Any]]]:
        clip = tts_dir / f"scene_{idx + 1}.mp3"
        if not text:
            return clip, min_scene_duration, []
        dur, words = await _synthesize_one(text, voice, rate, clip)
        return clip, max(min_scene_duration, round(dur + beat_pause, 2)), words

    # Synthesize sequentially with a tiny gap to avoid Microsoft Edge-TTS burst 1006 throttling.
    results: list[tuple[Path, float, list[dict[str, Any]]]] = []
    for i, t in enumerate(texts):
        if i > 0:
            await asyncio.sleep(0.35)
        results.append(await _gen_idx(i, t))

    synced_scenes: list[dict[str, Any]] = []
    clips: list[tuple[Path, float]] = []
    cursor = 0.0
    for scene, (clip_path, target_dur, words) in zip(scenes, results, strict=True):
        start = round(cursor, 2)
        end = round(cursor + target_dur, 2)
        synced_scenes.append({**scene, "start": start, "end": end, "words": words})
        clips.append((clip_path, end - start))
        cursor = end

    voiceover_mp3 = work_dir / "voiceover.mp3"
    await asyncio.to_thread(_concat_with_padding, clips, voiceover_mp3)
    return {"audioPath": voiceover_mp3, "duration": round(cursor, 2), "scenes": synced_scenes}


def generate_builtin_bgm(mood: str, duration: float, out_path: Path) -> Path | None:
    """Synthesize a clean, copyright-free stereo backing track via FFmpeg aevalsrc."""
    if mood not in ("upbeat", "ambient") or not shutil.which("ffmpeg"):
        return None
    dur = max(2.0, round(float(duration), 2))
    fade_out = max(0.2, round(dur - 0.9, 2))
    if mood == "upbeat":
        # Warm, restrained 120 BPM editorial groove (soft low-pass so synths never sound harsh or chiptune).
        expr = (
            "0.22*sin(2*PI*(50+70*exp(-24*mod(t,0.5)))*mod(t,0.5))*exp(-8*mod(t,0.5))"
            "+0.025*sin(2*PI*3200*t)*exp(-48*mod(t+0.25,0.5))"
            "+0.11*(0.74+0.26*sin(2*PI*2.0*t))"
            "*(0.42*sin(2*PI*(if(lt(mod(t,8),2),261.63,if(lt(mod(t,8),4),293.66,if(lt(mod(t,8),6),246.94,329.63))))*t)"
            "+0.28*sin(2*PI*(if(lt(mod(t,8),2),329.63,if(lt(mod(t,8),4),392.00,if(lt(mod(t,8),6),329.63,392.00))))*t)"
            "+0.18*sin(2*PI*(if(lt(mod(t,8),2),392.00,if(lt(mod(t,8),4),440.00,if(lt(mod(t,8),6),392.00,493.88))))*t))"
        )
        af = f"lowpass=f=2600,aecho=0.8:0.65:150:0.18,afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out}:d=0.8"
    else:
        # Warm cinematic documentary underscore: deep cello-like fifth & octave drone with slow breathing swell.
        expr = (
            "0.22*(0.72+0.28*sin(2*PI*0.18*t))*(0.46*sin(2*PI*110*t)+0.30*sin(2*PI*164.81*t)+0.22*sin(2*PI*220*t)+0.12*sin(2*PI*261.63*t))"
        )
        af = f"lowpass=f=780,aecho=0.8:0.85:260:0.32,afade=t=in:st=0:d=0.9,afade=t=out:st={fade_out}:d=1.2"

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-t",
        str(dur),
        "-i",
        f"aevalsrc='{expr}|{expr}':s=44100",
        "-af",
        af,
        "-c:a",
        "libmp3lame",
        "-q:a",
        "4",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    if proc.returncode != 0:
        log.warning("Built-in BGM generation failed: %s", proc.stderr[:240])
        return None
    return out_path if out_path.is_file() else None


def generate_sfx_track(scenes: list[dict[str, Any]], duration: float, out_path: Path) -> Path | None:
    """Synthesize synced stereo sound effects (impact, whoosh, pop, tick, chime, finale ding) via FFmpeg lavfi."""
    if not scenes or not shutil.which("ffmpeg"):
        return None
    dur = max(2.0, round(float(duration), 2))
    events: list[tuple[int, str]] = []
    last_idx = len(scenes) - 1
    for i, sc in enumerate(scenes):
        start = max(0.0, float(sc.get("start") or 0.0))
        end = min(dur, max(start + 0.3, float(sc.get("end") or dur)))
        layout = str(sc.get("layout") or "").strip().lower()
        if i == 0:
            # Punchy opening hook impact so the very first second grabs attention.
            if dur > 0.35:
                events.append((40, "impact"))
        elif start < dur - 0.1:
            events.append((int(start * 1000), "whoosh"))
        pop_t = start + 0.14
        if pop_t < dur - 0.08:
            events.append((int(pop_t * 1000), "pop"))
        if layout in ("compare", "chart"):
            chime_t = start + 0.28
            if chime_t < end - 0.22:
                events.append((int(chime_t * 1000), "chime"))
        raw_items = sc.get("items")
        items = raw_items if isinstance(raw_items, list) else []
        if layout in ("architecture", "steps", "example", "chart", "proof") or len(items) >= 2:
            for offset in (0.22, 0.46, 0.70):
                tick_t = start + offset
                if tick_t < end - 0.18:
                    events.append((int(tick_t * 1000), "tick"))
        if i == last_idx:
            ding_t = min(end - 0.25, start + 0.45)
            if ding_t > 0.1:
                events.append((int(ding_t * 1000), "ding"))

    if not events:
        return None

    # Cap total SFX nodes to keep FFmpeg graph fast.
    events = events[:28]
    kind_specs: dict[str, tuple[str, float]] = {
        "impact": (
            "(0.34*sin(2*PI*(150-95*t/0.24)*t)*exp(-10*t)+0.16*sin(2*PI*987.77*t)*exp(-18*t))",
            0.24,
        ),
        "whoosh": (
            "0.22*sin(2*PI*(180+920*pow(t/0.18,1.5))*t)*sin(PI*t/0.18)",
            0.18,
        ),
        "pop": (
            "0.28*sin(2*PI*(520+360*t/0.09)*t)*exp(-24*t)",
            0.09,
        ),
        "tick": (
            "0.16*sin(2*PI*1240*t)*exp(-42*t)",
            0.055,
        ),
        "chime": (
            "(0.20*sin(2*PI*659.25*t)+0.16*sin(2*PI*880*t))*exp(-8.5*t)",
            0.26,
        ),
        "ding": (
            "(0.24*sin(2*PI*523.25*t)+0.20*sin(2*PI*659.25*t)+0.16*sin(2*PI*783.99*t))*exp(-5.2*t)",
            0.48,
        ),
    }

    inputs: list[str] = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=44100:cl=stereo"]
    filters: list[str] = []
    labels: list[str] = ["[0:a]"]
    for idx, (delay_ms, kind) in enumerate(events, start=1):
        expr, seg_dur = kind_specs[kind]
        inputs.extend(["-f", "lavfi", "-t", str(seg_dur), "-i", f"aevalsrc='{expr}|{expr}':s=44100"])
        filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},aformat=channel_layouts=stereo[s{idx}]")
        labels.append(f"[s{idx}]")

    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[aout]")
    cmd = [
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[aout]",
        "-c:a",
        "libmp3lame",
        "-q:a",
        "4",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    if proc.returncode != 0:
        log.warning("SFX track generation failed: %s", proc.stderr[:240])
        return None
    return out_path if out_path.is_file() else None


def mix_video_audio(
    video_mp4: Path,
    final_mp4: Path,
    *,
    voice_path: Path | None = None,
    bgm_path: Path | None = None,
    sfx_path: Path | None = None,
) -> None:
    """Mux voiceover, SFX, and auto-ducked BGM into MP4 with -16 LUFS loudness normalization."""
    has_voice = bool(voice_path and voice_path.is_file())
    has_bgm = bool(bgm_path and bgm_path.is_file())
    has_sfx = bool(sfx_path and sfx_path.is_file())
    if not has_voice and not has_bgm and not has_sfx:
        video_mp4.replace(final_mp4)
        return

    cmd: list[str] = ["ffmpeg", "-v", "error", "-y", "-i", str(video_mp4)]
    filters: list[str] = []
    mix_labels: list[str] = []
    next_idx = 1

    if has_voice and voice_path is not None:
        cmd.extend(["-i", str(voice_path)])
        filters.append(f"[{next_idx}:a]{_VOCAL_MASTER_CHAIN}[v]")
        mix_labels.append("[v]")
        next_idx += 1

    if has_sfx and sfx_path is not None:
        cmd.extend(["-i", str(sfx_path)])
        filters.append(f"[{next_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.30[fx]")
        mix_labels.append("[fx]")
        next_idx += 1

    if has_bgm and bgm_path is not None:
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        bgm_vol = "0.13" if has_voice else "0.42"
        filters.append(f"[{next_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_vol}[b]")
        mix_labels.append("[b]")
        next_idx += 1

    if len(mix_labels) == 1:
        filters.append(f"{mix_labels[0]}loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
    else:
        filters.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        )
    cmd.extend(["-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[aout]"])

    cmd.extend(
        [
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ]
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
    if proc.returncode != 0:
        log.warning("Audio mux failed (%s); keeping silent MP4", proc.stderr[:300])
        video_mp4.replace(final_mp4)
    else:
        video_mp4.unlink(missing_ok=True)
