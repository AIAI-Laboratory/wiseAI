# Contributing to WiseAI Studio

This guide covers running WiseAI Studio from source, checking changes, and keeping the codebase clean.

## Prerequisites

- Python 3.12+
- Node.js 20+ and npm
- Docker with Compose plugin (for running the packaged container on port `8989`)

## First-time dev setup

```bash
make setup-dev
```

This creates `backend/.venv`, installs backend + dev dependencies (`ruff`, `mypy`, `pytest`/`unittest`), and runs `npm ci` in `frontend/`.

## Running checks

Before finishing any change, run:

```bash
make format   # Auto-format backend with ruff format
make check    # Syntax, JSON/Compose validation, ruff lint+format, mypy, backend tests, tsc, vite build
```

Individual targets are available in `Makefile`: `check-syntax`, `lint-backend`, `typecheck-backend`, `test-backend`, `typecheck-frontend`, `build-frontend`.

## Running from source

Start the API server (port `4748` or `8989`):

```bash
cd backend
STUDIO_RUNTIME_DIR="$(pwd)/../data/runtime-dev" \
STUDIO_DEFAULT_FOLDER="$(pwd)/../outputs-dev" \
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 4748 --reload
```

Start the Vite dev server (port `5173`):

```bash
cd frontend
STUDIO_API=http://127.0.0.1:4748 npm run dev
```

Without `STUDIO_API`, the Vite proxy sends `/api` requests to the Docker app at `http://127.0.0.1:8989`.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `STUDIO_API_KEY` | `""` | Fallback API key when none is saved in the UI (**API** modal) |
| `STUDIO_API_BASE` | `""` | Fallback base URL (e.g. `https://api.openai.com/v1`) |
| `STUDIO_PROVIDER_MODE` | `auto` | `auto`, `openai`, `gemini`, `openrouter`, `azure`, or `custom_openai` |
| `STUDIO_IMAGE_MODEL` | `""` | Default model for image generation (`/images/generations`) |
| `STUDIO_IMAGE_EDIT_MODEL` | `""` | Optional edit model for `/images/edits` (blank = vision-grounded generation) |
| `STUDIO_TEXT_MODEL` | `""` | Default vision/text model for prompt improvement and `LLM Prompt` |
| `STUDIO_RUNTIME_DIR` | `~/.local/share/wiseai-studio` (Docker: `./data/runtime`) | SQLite DB, uploads, thumbnails, trash |
| `STUDIO_DEFAULT_FOLDER` | `~/Pictures/WiseAI Studio` (Docker: `./outputs`) | Default output directory |
| `STUDIO_PORT` | `8989` | Host port mapped by Docker Compose |
| `STUDIO_API` | `http://127.0.0.1:8989` | Proxy target for the Vite dev server |

## Where things go

| Area | Location |
|---|---|
| FastAPI routes & validation | `backend/app/api.py` |
| LiteLLM multi-provider client & model discovery | `backend/app/provider.py` |
| Pure image request / aspect mapping | `backend/app/image_requests.py` |
| DAG run scheduler & `promptPlan` executor | `backend/app/executor.py` |
| Starter workflows (`social_set`, `combine`, `cutout`, `blank`) | `backend/app/starters.py` |
| Backend unit tests | `backend/tests/` |
| Typed API client | `frontend/src/lib/api.ts` |
| Antigravity UI shell & API modal | `frontend/src/components/Shell.tsx`, `frontend/src/components/ProviderModal.tsx` |
| Workflow canvas, nodes, settings panel, graph helpers | `frontend/src/flow/` |
| Pages (`Create`, `Workflows`, `WorkflowEditor`, `Activity`, `RunView`, `Library`) | `frontend/src/pages/` |
