# Setup & Operations

WiseAI Studio runs as a single Docker container (`wiseai-studio`) serving both the React web app and the FastAPI backend at **`http://127.0.0.1:8989`**.

## 1. Configure `.env` (optional)

Copy `.env.example` to `.env` if you want fallback credentials before opening the UI:

```bash
cp .env.example .env
```

You can also skip `.env` and configure any provider directly inside the app via the **API** button on the left rail. Settings saved in the UI are stored in SQLite (`./data/runtime/app/studio.db`) and override `.env`.

## 2. Start WiseAI Studio

```bash
./studio start
```

Or build and start explicitly with Docker Compose using your host UID/GID so output files belong to your user:

```bash
STUDIO_UID="$(id -u)" STUDIO_GID="$(id -g)" docker compose up -d --build
```

Check health:

```bash
./studio status
```

Then open **http://127.0.0.1:8989**.

## 3. Connect a Provider & Auto-load Models

1. Click **API** at the bottom of the left rail.
2. Select a **Provider mode** (`Auto / OpenAI-compatible`, `OpenAI`, `Gemini`, `OpenRouter`, `Azure`, or `Custom OpenAI`).
3. Enter your **API Base URL** (optional for official OpenAI/Gemini/OpenRouter endpoints; required for custom gateways such as `https://1gw.gwai.cloud/v1` or `http://localhost:4000/v1`).
4. Paste your **API Key** (use the eye icon to toggle visibility).
5. Click **Load models** — WiseAI Studio probes `/models` (with automatic `/v1/models` fallback) and categorizes available image and text/vision models into searchable pickers.
6. Choose:
   - **Image model** — used for `/images/generations`.
   - **Edit model** *(optional)* — leave blank to keep all generations on `/images/generations` with automatic vision grounding when reference images are attached.
   - **Text / Prompt-improve model** — used by **Improve**, **Auto-improve**, and **Prompt** nodes.
   - **Parallel tasks** — defaults to `6` (override via `STUDIO_MAX_CONCURRENCY` in `.env`, clamped `1–12`). Increase for faster multi-image workflow batches if your provider gateway allows higher concurrency.
7. Use **Test text** or **Test image** to verify connectivity, then click **Save**.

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
