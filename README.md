<p align="center">
  <img src="frontend/public/favicon.svg" width="72" alt="">
</p>

<h1 align="center">WiseAI Studio</h1>

<p align="center">
  A local-first image studio powered by your own <b>Custom API Key</b> via <b>LiteLLM</b>.<br>
  Create and edit images, chain steps on a workflow canvas, track runs, and browse local folders.<br>
  No local GPU or model downloads required.
</p>

## What it does

- **Create from a prompt.** Choose aspect ratio (including `4:5`), `1K`/`2K`, quality (`fast`/`standard`/`best`), up to 4 variations, transparency, and optional avoid notes.
- **Edit and combine images.** Attach up to 10 images by drag-and-drop, paste, or picker. Multiple references are combined into a single contact sheet by default (or sent directly when multi-image edit is enabled).
- **Remove background & Mark area.** Cut subjects out as transparent PNGs or paint regions to guide edits.
- **Improve prompts.** Rewrite short ideas into detailed prompts using any LiteLLM-supported text/vision model.
- **Workflows Canvas.** Connect **Image**, **Generate**, **Remove background**, and **Note** nodes into reusable DAG pipelines, with import/export and retry/resume.
- **Activity & Library.** Follow live run progress over SSE, inspect generated PNG metadata, and browse saved folders with 30-day Trash & Undo.
- **Multi-provider Custom API Key.** Powered by [LiteLLM](https://github.com/BerriAI/litellm): supports OpenAI, Google Gemini, OpenRouter, Azure OpenAI, LiteLLM Proxy, and custom OpenAI-compatible gateways.

## Configure your API key

You can configure your API provider in either place:

1. **In the Web UI (recommended):** click the status dot at the bottom-left of the rail → **Configure API…**, enter your **Provider mode**, optional **API Base URL**, **API Key**, and **Model IDs**, then click **Save & Test**. Keys are stored locally in SQLite on the backend and never sent back to the browser in plaintext.
2. **In `.env` (optional defaults):** copy `.env.example` to `.env` and fill in `STUDIO_API_KEY`, `STUDIO_API_BASE`, `STUDIO_IMAGE_MODEL`, `STUDIO_IMAGE_EDIT_MODEL`, and `STUDIO_TEXT_MODEL`. UI settings override `.env` defaults when set.

## Quick start

```sh
./studio setup
```

Then open **http://127.0.0.1:8989**.

## Commands

| Command | Action |
|---|---|
| `./studio setup` | Create optional `.env` from `.env.example`, build and start Docker app |
| `./studio start` | Rebuild and start the Docker app |
| `./studio stop` | Stop the app |
| `./studio status` | Check if the app is running and whether an API key is configured |
| `./studio logs` | Follow container logs |
| `./studio open` | Open `http://127.0.0.1:8989` in your browser |

## Security, storage & privacy

- The server binds to `127.0.0.1:8989`, enforces loopback `Host` headers, blocks cross-site mutations, and sets `frame-ancestors 'none'`.
- Default Docker storage is isolated inside the repository:
  - `outputs/` (`STUDIO_DEFAULT_FOLDER`) — saved generated images.
  - `data/runtime/` (`STUDIO_RUNTIME_DIR`) — SQLite database (`app/studio.db`), uploads (`app/uploads`), thumbnails (`app/thumbs`), and 30-day trash (`trash`).
- API keys stay on the backend (`SQLite` or `.env`) and are masked in all status/settings responses and SSE events.
- Prompts and attached reference images are sent to your configured API provider and may incur charges.

## Development checks

```sh
make setup-dev   # Install backend dev tools (ruff, mypy, httpx) and frontend deps
make check       # Run syntax, lint, typecheck, unit tests, and frontend build
```

Individual targets:

- `make format` — format backend Python code with `ruff format`
- `make check-syntax` — Python `compileall`, `bash -n studio`, JSON config syntax, and `docker compose config -q`
- `make lint-backend` — `ruff check` and `ruff format --check` on `backend/app` and `backend/tests`
- `make typecheck-backend` — `mypy` on `backend/app` and `backend/tests`
- `make test-backend` — `python -m unittest discover -s tests -v`
- `make typecheck-frontend` — `npm run typecheck` (`tsc --noEmit`)
- `make build-frontend` — `npm run build`

## License

AGPL-3.0-or-later. Based on [tamimKTH/image-studio](https://github.com/tamimKTH/image-studio).
