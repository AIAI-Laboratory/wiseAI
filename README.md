<div align="center">

<img src="public/logo-mark.svg" alt="wiseAI N mark" width="40" height="40">

# wiseAI Content Pipeline

FastAPI backend and same-origin React/TypeScript Studio UI for platform-specific content and image generation.

<p align="center"><a href="https://www.python.org/"><img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&amp;logoColor=white&amp;style=flat-square"></a>&nbsp;&nbsp;<a href="https://fastapi.tiangolo.com/"><img alt="FastAPI backend" src="https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&amp;logoColor=white&amp;style=flat-square"></a>&nbsp;&nbsp;<a href="https://docs.docker.com/compose/"><img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&amp;logoColor=white&amp;style=flat-square"></a></p>

</div>

---

## Overview

The API supports automatic and manual runs, conversation-based chat and run creation, image requests and edits, platform profiles, and filesystem-backed artifacts. The bundled Studio at `/` connects to these existing APIs on the same host and port; side-effecting actions require explicit form submission.

## Pipeline

```mermaid
flowchart TD
    Request["POST /studio/runs<br/>brief + platforms / content options"] --> Resolve["Resolve platform profiles<br/>merge defaults → profile → overrides"]
    Resolve --> Snapshot["Persist configuration snapshot"]
    Snapshot --> Mode{"Execution mode"}

    Mode -->|automatic| Queue["Create queued run<br/>schedule in API process"]
    Queue --> Execute["Execute remaining pipeline steps"]
    Mode -->|manual| Ready["Create ready run"]
    Ready --> Next["POST /studio/runs/{run_id}/steps/next"]
    Next --> ManualStep["Execute only the next step"]
    ManualStep -->|repeat until complete| Next

    Execute --> Input["input"]
    Input --> Normalize["normalize_brief"]
    Normalize --> Optimize["optimize_input"]
    Optimize --> Posts["generate_posts<br/>generate each selected platform<br/>validate copy constraints"]
    Posts --> Prompts["generate_image_prompts<br/>for generated posts and image variants"]
    Prompts --> Images["generate_image<br/>generate variants"]
    Images --> Result{"Run result"}
    Result -->|succeeded| Done["Persist run results and artifacts"]
    Result -->|failed| Failed["Keep successful platform results<br/>record failed branches / variants"]
    Failed --> Resume["POST /studio/runs/{run_id}/resume"]
    Resume --> Execute
    Failed --> Retry["POST /studio/runs/{run_id}/image-variants/{variant_id}/retry"]
    Retry --> Images

    StepTest["POST /studio/step-tests<br/>create run for one selected step"] --> TestStep["Execute selected step only"]
    Startup["API startup"] -.-> Interrupted["Mark queued/running runs interrupted<br/>do not auto-resume"]
```

Manual runs advance one step at a time; automatic runs execute through the in-process coordinator. Platform copy generation and validation happen inside `generate_posts`, not as a separate pipeline step. A failed platform does not discard successful platform results. Resume starts at the first failed step; image retry targets one failed variant. Runs still queued or running at API startup become interrupted.

## Quick start

Requirements: Docker Engine, Docker Compose, and XAH API credentials. Copy `.env.example` to `.env`, then set both required secrets:

```sh
cp .env.example .env
# Set LITELLM_PROXY_API_KEY and XAH_API_KEY in .env.
docker compose up --build -d
docker compose ps
```

Compose starts the `litellm` proxy and `api`; the API waits for LiteLLM's health check. The API and Studio UI share `http://localhost:9910`; Swagger remains at [`/docs`](http://localhost:9910/docs). Studio uses the existing same-origin conversation, run, image and artifact routes. Loading the page performs read-only history/metadata requests; chat, run creation, image upload and lifecycle actions require explicit user submission. No second frontend service or public port is added. Container health checks confirm service liveness, not upstream model access.

Useful operations:

```sh
docker compose logs --tail=100 api
docker compose logs --tail=100 litellm
docker compose restart
docker compose down
```

For frontend-only development:

```sh
cd web
npm install
npm run dev
```

The Vite dev server proxies `/health` and `/studio` to `http://127.0.0.1:8000`; production Docker uses same-origin requests on port `9910`.

The proxy dependencies are pinned in `docker/litellm/requirements.txt`. To update them, edit `docker/litellm/requirements.in`, regenerate the lock file, then rebuild:

```sh
uv pip compile docker/litellm/requirements.in --python-version 3.12 --no-emit-index-url -o docker/litellm/requirements.txt
docker compose up --build -d
```

## Configuration

| Setting | Purpose |
| --- | --- |
| `LITELLM_PROXY_API_KEY` | Shared key used by the API to authenticate to LiteLLM and by LiteLLM to protect its proxy. Required by Compose. |
| `XAH_API_KEY` | LiteLLM credential for the XAH upstream provider. Required by Compose. |
| `LITELLM_PROXY_URL` | API's proxy URL; default `http://localhost:4000`. Compose sets `http://litellm:4000/v1`. |
| `STUDIO_DATABASE_URL` | Async SQLite URL; default `sqlite+aiosqlite:///./data/studio.db`. |
| `STUDIO_ARTIFACT_ROOT` | Artifact directory; default `data/artifacts`. Compose sets `/data/artifacts`. |
| `STUDIO_PLATFORM_CONFIG_PATH` | Platform-profile YAML path; default `config/platforms.yaml`. |

Platform profiles are in `config/platforms.yaml`; LiteLLM aliases are in `config/litellm_config.yaml`; prompt templates are in `prompts/`. Profiles define language, models, retries, timeouts, copy limits, and image sizes. Defaults, profile values, and run overrides are merged in that order.

| Platform | Max characters | Image aspect |
| --- | ---: | --- |
| Facebook | 1,200 | 1:1 |
| Instagram | 1,800 | 1:1 |
| TikTok | 300 | 9:16 |
| LinkedIn | 1,800 | 16:9 |

`.env.example` contains placeholders only; keep real credentials in `.env`.

## API

Swagger at `/docs` is the interactive API reference.

| Area | Routes |
| --- | --- |
| Health | `GET /health`, `GET /health/llm`, `POST /health/llm/check` |
| Studio | `GET /studio/platforms`, `GET /studio/pipeline`, `GET/PUT /studio/pipeline/config`, run creation and lifecycle under `/studio/runs`, `POST /studio/step-tests` |
| Conversations | Conversation list/create, messages, events, runs, and image requests under `/studio/conversations`; `GET /studio/runs` lists runs |
| Media | `GET /studio/artifacts/{artifact_id}`, image edits under `/studio/image-edits` |
Permanent conversation deletion requires explicit confirmation. It removes the conversation and its linked runs, results, messages, image requests, and related images. Deletion is refused with `409 Conflict` while a linked run is queued or running, or chat/image work is pending; wait for that work to finish before trying again. A deleted or unknown conversation ID returns `404 Not Found`. Artifact cleanup can be retried, and artifacts shared with other records are preserved.
In Studio, permanent deletion requires explicit confirmation; the DELETE API route has no confirmation contract. It removes the conversation and its linked runs, results, messages, image requests, and related images. Deletion is refused with `409 Conflict` while a linked run is queued or running, or chat/image work is pending; wait for that work to finish before trying again. A deleted or unknown conversation ID returns `404 Not Found`. Artifact cleanup can be retried, and artifacts shared with other records are preserved.

`GET /health/llm` checks the proxy without calling a model. `POST /health/llm/check` makes real requests to both configured model aliases and may incur provider charges. Conversation image requests use multipart upload; uploaded source images are limited to 10 MiB.

Example `POST /studio/runs`:

```json
{
  "brief": "Ra mắt dòng cà phê cold brew",
  "platforms": ["facebook", "instagram"],
  "overrides": {
    "instagram": {
      "copy": {
        "max_chars": 1800
      }
    }
  }
}
```

Automatic runs are queued and executed asynchronously by an in-process coordinator. Manual runs start `ready` and advance through `/studio/runs/{run_id}/steps/next`. On API startup, queued or running runs are marked interrupted; they are not automatically restarted. Pipeline configuration endpoints exist, but all six steps currently use `EmptyConfig`.

## Local development

```sh
uv sync
test -f .env || cp .env.example .env
set -a
. ./.env
set +a
uv tool run --from 'litellm[proxy]' litellm \
  --config config/litellm_config.yaml \
  --host 127.0.0.1 \
  --port 4000
```

In another terminal, load `.env`, run migrations, and start the API:

```sh
set -a
. ./.env
set +a
mkdir -p data
uv run alembic upgrade head
uv run uvicorn content_pipeline.main:app --reload --host 127.0.0.1 --port 8000
```

## Project structure

```text
src/content_pipeline/
├── api/                         HTTP routes
├── application/pipeline/        Run orchestration
├── application/steps/           Step definitions and executors
├── domain/                      Pipeline and run contracts
├── adapters/                    LiteLLM and artifact I/O
└── infrastructure/persistence/  SQLite and repositories

alembic/     Database migrations
config/      Platform and model configuration
prompts/     Platform prompt templates
tests/       Unit and integration tests
public/      README logo
```

SQLite and artifacts live in the `studio-data` Docker volume mounted at `/data`, separate from the host's `./data`. Existing host images are not imported into runs. `docker compose down` retains the volume; `docker compose down -v` deletes it and its contents.

For a consistent backup, stop the stack first, then archive the volume without starting the API:

```sh
docker compose down
docker compose run --rm --no-deps --entrypoint tar api -C /data -cf - . > studio-data-backup.tar
```

The test-only API preview app at `tests.support.studio_preview:app` uses deterministic adapters and isolated storage. It makes no provider requests:

```sh
mkdir -p data
STUDIO_DATABASE_URL=sqlite+aiosqlite:///./data/studio-preview.db uv run alembic upgrade head
LITELLM_PROXY_API_KEY=preview-placeholder STUDIO_DATABASE_URL=sqlite+aiosqlite:///./data/studio-preview.db uv run uvicorn tests.support.studio_preview:app --host 127.0.0.1 --port 8000
```

Preview data uses `./data/studio-preview.db` and `./data/studio-preview-artifacts`. Include `STUDIO_PREVIEW_FAIL` in a brief to make `normalize_brief` fail deterministically.

## Data and checks

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```
