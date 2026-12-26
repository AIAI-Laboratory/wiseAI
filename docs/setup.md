# Setup & Operations

WiseAI Studio runs as a single Docker container (`wiseai-studio`) serving both the React web app and the FastAPI backend at **`http://127.0.0.1:8989`**.

## 1. Configure `.env` (optional)

Copy `.env.example` to `.env` if you want fallback credentials before opening the UI:

```bash
cp .env.example .env
```

You can also skip `.env` and configure any provider directly inside the app via the **API** button on the left rail. Settings saved in the UI are stored in SQLite (`./data/runtime/app/studio.db`) and override `.env`.

## 2. Start WiseAI Studio

### Option A: Docker (recommended, capped for 8–16 GB RAM CPU hosts)

```bash
./studio start
```

Or build and start explicitly with Docker Compose using your host UID/GID so output files belong to your user:

```bash
STUDIO_UID="$(id -u)" STUDIO_GID="$(id -g)" docker compose up -d --build
```

Docker Compose defaults to `mem_limit: 3g`, `cpus: 4`, `shm_size: 256m`, `MALLOC_ARENA_MAX=2`, and `STUDIO_MAX_CONCURRENCY=4` so the app stays responsive on 8–16 GB RAM laptops without a GPU. Override via `STUDIO_MEM_LIMIT`, `STUDIO_CPUS`, or `STUDIO_FFMPEG_THREADS` in `.env`.

### Option B: Native low-RAM mode (no Docker overhead)

On an 8 GB RAM machine where Docker Desktop / daemon consumes extra memory, run FastAPI directly from `backend/.venv` against the built `frontend/dist`:

```bash
cd frontend && npm run build && cd ..
./studio local
```

Native mode runs in ~200–400 MB idle RAM on `http://127.0.0.1:8989` and reuses `./data/runtime` and `./outputs`.

### Lowest-cost stack (\$0 video/voice)

- **Voiceover**: Edge-TTS MultilingualNeural (`Andrew` / `Brian` / `Ava` / `Emma`) is **\$0** with exact `WordBoundary` captions and automatic FFmpeg silence trimming. For expressive studio narration, click **CKEY TTS** right inside **Video Studio** (from `https://ckey.vn/llm-api?kind=tts`, default base `https://api.xah.io/v1`), paste your key, click **Load giọng**, pick an ElevenLabs/TTS model & voice ID, and audition with **Nghe thử** (or set `CKEY_TTS_API_KEY` / `VIENEU_API_KEY` / `ELEVENLABS_API_KEY` in `.env`).
- **SFX, BGM & Video render**: **\$0** local CPU — Stickman Whiteboard uses pure 2D SVG (no WebGL/SwiftShader overhead) with `--disable-gpu`, single renderer process, and capped FFmpeg H.264 threads.
- **Script LLM**: Use any inexpensive text model (e.g., `claude-haiku`, `gpt-4o-mini`, or `deepseek-chat`).

Check health:

```bash
./studio status
```

Then open **http://127.0.0.1:8989**.

## 3. Connect Providers (3 Tabs: LLM · Image · TTS)

1. Click **API** at the bottom of the left rail.
2. Configure each tab independently (**LLM**, **Image**, **TTS**) — each has its own **API Base URL**, **API Key**, and **Model ID** (with 1-click **Copy URL & Key** from either other tab if they share a gateway):
   - **LLM** — Text/vision model for prompt planning, script generation, and safety audits.
   - **Image** — Image generation model, optional edit model, and **Parallel tasks** (`STUDIO_MAX_CONCURRENCY`, default `4` in Docker Compose).
   - **TTS** — Provider mode, Base URL, API Key, TTS model ID, and Voice ID for any OpenAI-compatible `/audio/speech` endpoint.
3. Click **Load models** on any tab to probe `/models` (with `/v1/models` fallback) and assign models in 1 click.
4. Click **Test LLM** / **Test Image** / **Test TTS** (plays audio preview), then **Save all**.

## 4. Data & Storage

All persistent data stays inside the workspace by default when running in Docker:

- `./data/runtime/` — SQLite database (`app/studio.db`), uploaded reference assets, thumbnails, and 30-day trash.
- `./outputs/` — generated PNG images (pinned automatically in **Library**).

## 5. Updating & Restarting

Before restarting, check `http://127.0.0.1:8989/api/runs` to ensure no run is currently `queued` or `running`:

```bash
STUDIO_UID="$(id -u)" STUDIO_GID="$(id -g)" docker compose up -d --build
```

## 6. Stopping & Troubleshooting

- Stop container: `./studio stop`
- Inspect recent logs: `docker logs --tail 100 wiseai-studio`
- **API key rejected / 401**: reopen **API**, confirm the key and base URL, and click **Load models**.
- **Provider does not support `/images/edits`**: leave **Edit model** blank so WiseAI Studio grounds reference images with your vision/text model and calls `/images/generations` instead (it also falls back automatically if an edit model rejects `/images/edits`).
- **Library shows "Missing on disk"**: verify `./outputs` exists and is writable by your UID/GID.
- **Uninstalling**: run `./studio stop`, then remove `./data/runtime` and `./outputs` only after backing up any images you want to keep.
