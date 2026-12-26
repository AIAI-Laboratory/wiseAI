# Architecture

WiseAI Studio is a single-container local web app that connects a React workflow studio to any AI image and vision/text provider via [LiteLLM](https://docs.litellm.ai/).

```mermaid
flowchart LR
    UI["React SPA (Vite build)<br/>Antigravity UI"] --> API["FastAPI Server<br/>127.0.0.1:8989"]
    API --> DB[("SQLite<br/>./data/runtime/app/studio.db")]
    API --> FS["Files & Outputs<br/>./outputs & ./data/runtime"]
    API --> EXEC["DAG Executor<br/>promptPlan · generate · removeBackground"]
    EXEC --> PROV["LiteLLM Provider Client<br/>/models · acompletion · aimage_generation · aimage_edit"]
    PROV --> EXT["Any Configured Provider<br/>OpenAI · Gemini · OpenRouter · Azure · Custom Gateway"]
```

## Key Components

- **Web App (`frontend/`)**: React + TypeScript + React Flow (`@xyflow/react`), built with Vite into static assets served directly by FastAPI on `http://127.0.0.1:8989`.
- **API Server (`backend/app/api.py`)**: Typed REST routes for provider configuration, model discovery, uploads, folders, Create, Workflows, Runs, and Server-Sent Events (`/api/events`).
- **Provider Adapter (`backend/app/provider.py`)**:
  - Reads UI-saved SQLite provider settings first, falling back to `.env`.
  - Masks API keys (`apiKeyPreview`) on every response and never returns plaintext keys.
  - Supports **auto model discovery** (`POST /api/provider/models`) with `/models` → `/v1/models` fallback and regex classification into `imageModels` and `textModels`.
  - **Smart multi-reference generation (3–5+ photos)**: whenever reference images (`KOL`, `Product`, `Image`) are attached, `ProviderClient.generate()` tries `aimage_edit` first (sending either a native array when `multiImageEdit` is enabled or a clearly labeled `KOL 1` / `PRODUCT 1..N` PNG grid). If the selected model rejects `/images/edits`, it automatically falls back to structure-preserving vision grounding (`acompletion`) + `aimage_generation`.
  - **Resilience hardening**: extracts concise HTML `<title>` messages from upstream error pages (e.g. Cloudflare `524`), retries transient HTTP/network failures (`429`, `5xx`, `520`–`524`, timeouts) with bounded backoff (`2s`, `5s`), falls back to standard OpenAI sizes (`1536x1024`, `1024x1536`, `1024x1024`) when a provider rejects non-standard dimensions, and follows up to 3 HTTPS-only redirects when downloading generated image URLs.
  - **Parallel execution & caching**: separate `asyncio.Semaphore` pools for images (`maxConcurrency`, default `6`, configurable `1–12` via UI or `STUDIO_MAX_CONCURRENCY`) and text/LLM (`max(4, maxConcurrency)`) so prompt planning never waits behind image generation. Pooled `aiohttp.TCPConnector`, parallel image URL downloads, bounded LRU caches for normalized inputs & labeled reference sheets, concurrent multi-variation fan-out (`count > 1`), concurrent multi-file uploads, `compress_level=1` PNG saves with pre-warmed thumbnails, and tuned SQLite WAL pragmas (`synchronous=NORMAL`, `temp_store=MEMORY`, `busy_timeout=5000`).
- **Code-Driven 3D Video Engine (`backend/app/video3d.py` + `backend/app/tts.py`)**:
  - Uses the existing LiteLLM/GenZ `ProviderClient` (zero video-generation or local AI models) to turn an idea + optional reference images into an editable Hook→Value→Showcase→CTA storyboard (`generate_script` with `voiceover` & `visualPrompt`), then builds either the director-grade **`social_reel`** 3D showcase stage or LLM-generated procedural Three.js code (`studio_3d`, `toon_3d`, `kinetic_3d`, `cyber_3d`) with auto-repair (up to 2 attempts).
  - Composites a pixel-perfect HTML/CSS **2D Social HUD** (progress bar, active scene pill, bold word-highlight TikTok/CapCut kinetic captions in the `bottom: 14%` safe zone) directly over the WebGL canvas via Playwright Chromium (`page.screenshot`).
  - Synthesizes Vietnamese/English neural voiceover via **`edge-tts` cloud API** (`backend/app/tts.py`, zero local weights) synced to scene timings, generates or accepts custom MP3 BGM, mixes auto-ducked audio at `-16 LUFS` (`aac 192k`) with `ffmpeg`, and verifies streams via `ffprobe`.
- **DAG Executor (`backend/app/executor.py`)**:
  - Runs workflow nodes topologically with persisted state in SQLite (`runs`, `run_nodes`) and live SSE updates (`broker`).
  - `node_units()` counts **only output images** (`generate` = `count`, `removeBackground` = `1`, `promptPlan` = `0`).
  - `kol` and `product` multi-reference nodes are optional when empty and supply all uploaded assets (`KOL 1..3`, `PRODUCT 1..5`) plus notes to **Prompt**, which **implicitly forwards** them to every downstream **Generate** node (7 crisp edges instead of 17 crossing wires). Any extra direct image wires connected to a generator are merged without duplicates.
  - **Prompt** (`promptPlan`) preserves the user's original prompt structure (~75–85%+ verbatim), adapts slot framing (`TARGET OUTPUT SLOTS`), trims extra `<prompt>` blocks cleanly when more than expected are returned, and performs 1 automatic format-correction retry if output parsing fails.
- **Storage Layout**:
  - `./data/runtime/app/studio.db` — settings, workflows, assets, folders, runs, and `run_nodes`.
  - `./data/runtime/uploads/`, `./data/runtime/thumbs/`, `./data/runtime/trash/` — uploaded inputs, cached thumbnails, and 30-day soft-deleted images.
  - `./outputs/` — default folder for generated PNGs.

## Security Model

WiseAI Studio is designed for single-user local use:

- Docker binds port `8989` to `127.0.0.1` only.
- API keys are stored server-side in SQLite or `.env` and masked in all API responses and SSE events.
- File browsing and output routes validate paths against allowed roots and reject path traversal, hidden directories, and unsafe schemes.
- Downloaded image URLs must use HTTPS without embedded credentials and respect a 40 MB output cap.

## Code Map

| File | Responsibility |
|---|---|
| `backend/app/main.py` | FastAPI lifespan, startup recovery, default folder pinning, static SPA serving |
| `backend/app/api.py` | All HTTP & SSE routes |
| `backend/app/provider.py` | LiteLLM client, UI/env config merging, model listing, vision grounding, edit→generate fallback |
| `backend/app/image_requests.py` | Aspect ratio → pixel size mapping, quality mapping, prompt formatting |
| `backend/app/executor.py` | DAG validator, topological scheduler, `promptPlan` slot-aware prompt generator, retry/cancel |
| `backend/app/video3d.py` | Procedural 3D video engine: AI storyboard, director-grade `social_reel` & LLM Three.js codegen, Kinetic HUD, Chromium + FFmpeg MP4 export |
| `backend/app/tts.py` | Cloud neural TTS (`edge-tts`), built-in/custom BGM generation, FFmpeg auto-ducking & `-16 LUFS` mixer |
| `backend/app/starters.py` | Starter workflow builders (`social_set`, `video_3d`, `combine`, `cutout`, `blank`) |
| `backend/app/db.py` | SQLite schema, safe column migrations, helpers |
| `backend/app/files.py` | Safe file I/O, PNG saving, metadata, thumbnails, 30-day trash |
| `backend/app/events.py` | In-process SSE broker |
| `frontend/src/lib/api.ts` | Typed HTTP client and shared TypeScript interfaces |
| `frontend/src/components/ProviderModal.tsx` | Wide 2-column API provider settings modal with live model browser |
| `frontend/src/flow/` | React Flow canvas, custom nodes (`image`, `promptPlan`, `generate`, `removeBackground`, `note`), `NodePanel`, `useGraph`, `graph.ts`, `transfer.ts` |
| `frontend/src/pages/` | `Create`, `CreateRun`, `Workflows`, `WorkflowEditor`, `Video3D`, `Activity`, `RunView`, `Library` |
