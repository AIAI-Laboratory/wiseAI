# Setup

Image Studio runs its frontend and FastAPI backend in Docker on the local computer. Image generation, image edits and prompt improvement use CKEY's OpenAI-compatible API gateway. The app does not download or run local models. See the complete [CKEY provider contract](provider-ckey.md) and [local HTTP API reference](api.md).

## Requirements

- Docker Desktop (or Docker Engine with Compose)
- A CKEY API key with access to the configured models
- Network access to the configured CKEY API base URL (default `https://api.xah.io/v1`)

No Apple GPU, ComfyUI, model weights or 95 GB model disk allocation are required. Provider usage may be billed to your CKEY account.

## Install and start

From the repository root:

```sh
./studio setup
```

On first run, this creates a private `.env` from `.env.example` and exits without calling CKEY. Add your key to `.env`:

```dotenv
CKEY_API_KEY=your-ckey-api-key
```

Then run setup again:

```sh
./studio setup
```

Open `http://127.0.0.1:4747`. Startup only checks whether a key is configured; it does not call the provider.

Do not commit `.env`, paste the key into frontend code, or send it in chat. `.env` is gitignored. The backend sends the bearer key only to the configured CKEY API base URL.

The default save location is this repository's `outputs/` directory. Compose mounts the home directory, grants the backend filesystem access to the project root, and mounts `data/kol` read-only for the local KOL references. The container runs as the current host UID/GID (set by `./studio`) so generated files remain owned by your account; for direct `docker compose` usage, override `STUDIO_UID` and `STUDIO_GID` if your IDs are not 1000. Outside normal home locations, the backend permits paths only inside `STUDIO_ALLOWED_ROOTS` (Compose explicitly configures this project root).

## Endpoint and models

The [CKEY API documentation](https://ckey.vn/docs) describes an OpenAI-compatible inference endpoint at:

```text
https://api.xah.io/v1
```

The app uses:

- `POST /images/generations` for text-to-image
- `POST /images/edits` with a multipart `image` file field for image-to-image (multiple local references are combined into one contact sheet)
- `POST /chat/completions` for Improve and Auto-improve, including image context when attached

Current defaults. Text and text-to-image routes were exercised with the current CKEY account; `/images/edits` has not yet been verified for this model:

```dotenv
CKEY_API_BASE_URL=https://api.xah.io/v1
CKEY_IMAGE_MODEL=daongocson12022004/gpt-image-1.5
CKEY_IMAGE_EDIT_MODEL=
CKEY_IMAGE_EDIT_MULTI_IMAGE=false
CKEY_TEXT_MODEL=gpt-5.5
```

An empty `CKEY_IMAGE_EDIT_MODEL` uses `CKEY_IMAGE_MODEL`. You can use separate model IDs shown in your CKEY account. CKEY documents model-specific request contracts; verify that the selected edit model supports `/images/edits` and the settings you use. The current model has been verified for text-to-image only; image editing/background removal have not been verified. Multi-image edits are disabled by default because the public docs do not guarantee repeated image fields. Set `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` only when the selected model's contract confirms that support; the app will then send repeated multipart fields named `image`.

After changing `.env`, restart the app:

```sh
./studio start
```

The app status is configuration-only: startup does not call CKEY or validate model access. Use the real-request probe in [`docs/ckey-model-test.md`](ckey-model-test.md) when necessary; it may incur charges. A request can fail if the key, account balance, model access or selected model contract is invalid.

## Everyday commands

| Command | What it does |
|---|---|
| `./studio setup` | Creates `.env` if missing, then builds and starts the app |
| `./studio start` | Rebuilds and starts the app |
| `./studio stop` | Stops the app |
| `./studio status` | Shows whether the local app and CKEY key are configured; no provider call |
| `./studio logs` | Follows the Docker app logs |
| `./studio open` | Opens the local app in a browser (requires a desktop browser launcher) |

## Run from source

For frontend work:

```sh
cd frontend
npm ci
npm run dev
```

Vite proxies `/api` to `http://127.0.0.1:4747` by default. Do not make a real generation or Improve request during development unless the user explicitly approves the potentially billable CKEY call.

For backend work, install requirements and run a separate local API server. Set `CKEY_API_KEY` in your shell using your usual secret-management method; do not place it in frontend variables or source files. These dev-only variables keep writes inside project outputs and the dev DB separate.

```sh
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
STUDIO_APP_DIR=/tmp/image-studio-dev \
STUDIO_DEFAULT_FOLDER="$(cd .. && pwd)/outputs" \
STUDIO_ALLOWED_ROOTS="$(cd .. && pwd)" \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 4748 --reload
```

In a second terminal:

```sh
cd frontend
STUDIO_API=http://127.0.0.1:4748 npm run dev
```

Keep the dev database isolated with `STUDIO_APP_DIR`. Never put the CKEY key in Vite variables or frontend source.

## Data preservation

Setup and start do not remove old files from `~/ComfyUI-Shared/models` or `~/Library/Application Support/ImageStudio`. This provider migration does not delete SQLite history, uploads, trash or generated images. Any old local model files are no longer used by the app and can be removed separately only after reviewing the exact paths.

## Troubleshooting

| Problem | What to check |
|---|---|
| `CKEY_API_KEY is empty` | Add a key in `.env` and rerun `./studio setup` |
| CKEY rejects the key | Check that the key is active in your CKEY account |
| Rate limit or account balance error | Check CKEY usage limits and balance; image requests are not retried automatically |
| Model access error | Check the exact model ID and access in your CKEY account |
| Image edit request rejected | Check that the selected edit model supports `/images/edits` and the multipart fields in its CKEY model contract |
| Connection to CKEY failed | Check internet access and the configured `CKEY_API_BASE_URL` |
| App does not start | Check Docker, then run `./studio logs` |
| Image folder is unavailable | Check that the destination is writable and inside the home directory or a configured `STUDIO_ALLOWED_ROOTS` path |
