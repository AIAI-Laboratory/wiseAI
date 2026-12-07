<div align="center">

# wiseAI Content Pipeline

FastAPI backend and React Studio for platform-specific content and image generation.

<p align="center"><a href="https://www.python.org/"><img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&amp;logoColor=white&amp;style=flat-square"></a>&nbsp;&nbsp;<a href="https://fastapi.tiangolo.com/"><img alt="FastAPI backend" src="https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&amp;logoColor=white&amp;style=flat-square"></a>&nbsp;&nbsp;<a href="https://docs.docker.com/compose/"><img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&amp;logoColor=white&amp;style=flat-square"></a></p>

</div>

---

## Overview

The app supports automatic and manual runs, conversation-based chat and run creation, reference-image generation, platform profiles, and filesystem-backed artifacts. The React Studio at `/` presents a responsive workflow canvas backed by the existing pipeline and run-history APIs; Swagger remains at `/docs`.

## Pipeline

The workflow API represents six fixed nodes backed by eight pipeline steps:
`Idea` (`input`) → `Web research` (`research_web`) → `Approval` (`approve_research`) →
`Analysis` (`normalize_brief`, `optimize_input`) → `Post content` (`generate_posts`) →
`Related image` (`generate_image_prompts`, `generate_image`).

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
    Input --> Research["research_web<br/>Exa Search API + cited synthesis"]
    Research --> Gate["approve_research<br/>pause for current-version approval"]
    Gate -->|POST /research/approve| Normalize["normalize_brief"]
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

    Workflow["GET /studio/runs/{run_id}/workflow"] --> Canvas["Studio fixed workflow canvas"]
    Regenerate["POST /studio/runs/{run_id}/nodes/{node_id}/regenerate"] --> SingleNode["Run one visible node<br/>retain prior versions"]
    SingleNode -.-> Stale["Mark downstream results stale"]
    StepTest["POST /studio/step-tests<br/>create run for one selected step"] --> TestStep["Execute selected step only"]
    Startup["API startup"] -.-> Interrupted["Mark queued/running runs interrupted<br/>do not auto-resume"]
```

Automatic full runs pause in `awaiting_approval` after Research. The approval endpoint accepts only the latest successful research version, then queues the remaining steps; manual runs continue one step at a time through `/studio/runs/{run_id}/steps/next`. `GET /studio/runs/{run_id}/workflow` returns backend-owned node status, attempts, available versions, source metadata, and upstream references. Regeneration appends a version, preserves earlier outputs, and marks affected downstream results stale. The workflow dependencies remain fixed in the backend.

Platform copy generation and validation happen inside `generate_posts`, not as a separate pipeline step. A failed platform does not discard successful platform results. Resume starts at the first failed step; image retry targets one failed variant. Runs still queued or running at API startup become interrupted.

## Quick start

Requirements: Docker Engine, Docker Compose v2.17+, XAH API credentials, and an Exa API key for web research. Copy `.env.example` to `.env`, then set the secrets:

```sh
cp .env.example .env
# Set LITELLM_PROXY_API_KEY, XAH_API_KEY, and EXA_API_KEY in .env.
make up
docker compose ps
```

`make up` builds and starts the `litellm` proxy and `api`, then waits up to 180 seconds for their health checks. The Studio is available at `http://localhost:9910`; Swagger is at [`/docs`](http://localhost:9910/docs). Container health checks confirm service liveness, not upstream model access.

Create an Exa account, then [create an API key in the dashboard](https://dashboard.exa.ai/api-keys). Save it in `.env` as `EXA_API_KEY=...`; keep it server-side and do not paste it into chat or frontend code. Exa currently lists a $10 monthly Starter credit without a payment method; Lite Search is $4 per 1,000 requests. [Check current pricing](https://exa.ai/pricing) before use. After changing `.env`, run `docker compose up -d --force-recreate api` so the API loads the key.

Useful operations:

```sh
docker compose logs --tail=100 api
# Follow per-platform copy failures by run trace ID

docker compose logs --follow --tail=100 api | grep "Platform copy attempt failed"
docker compose logs --tail=100 litellm
docker compose restart
docker compose down
```

The proxy dependencies are pinned in `docker/litellm/requirements.txt`. To update them, edit `docker/litellm/requirements.in`, regenerate the lock file, then rebuild:

```sh
uv pip compile docker/litellm/requirements.in --python-version 3.12 --no-emit-index-url -o docker/litellm/requirements.txt
make up
```

## Configuration

| Setting | Purpose |
| --- | --- |
| `LITELLM_PROXY_API_KEY` | Shared key used by the API to authenticate to LiteLLM and by LiteLLM to protect its proxy. Required by Compose. |
| `EXA_API_KEY` | Server-side Exa Search API credential; required to run web research. |
| `XAH_API_KEY` | LiteLLM credential for the XAH upstream provider. Required by Compose. |
| `LITELLM_PROXY_URL` | API's proxy URL; default `http://localhost:4000`. Compose sets `http://litellm:4000/v1`. |
| `STUDIO_DATABASE_URL` | Async SQLite URL; default `sqlite+aiosqlite:///./data/studio.db`. |
| `STUDIO_ARTIFACT_ROOT` | Artifact directory; default `data/artifacts`. Compose sets `/data/artifacts`. |
| `STUDIO_PLATFORM_CONFIG_PATH` | Platform-profile YAML path; default `config/platforms.yaml`. |

Platform profiles are in `config/platforms.yaml`; LiteLLM aliases are in `config/litellm_config.yaml`; prompt templates are in `prompts/`. Profiles define language, models, retries, timeouts, copy limits, and image sizes. Defaults, profile values, and run overrides are merged in that order.

Web research uses the official Exa Search API over HTTPS with a 10-second request timeout. It sends the key in the `x-api-key` header and never exposes it to the browser. Each research run sends the brief text to Exa as a search query; do not include credentials or sensitive information. The adapter uses Exa Lite Search with highlights, and missing credentials, provider errors, or unusable results fail the research step rather than substituting uncited model knowledge. It stores usable source titles, HTTP(S) URLs, excerpts, and retrieval timestamps; synthesis validates source IDs on cited findings and marks inference separately.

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
| Workflow | `GET /studio/runs/{run_id}/workflow`, `POST /studio/runs/{run_id}/research/approve`, `POST /studio/runs/{run_id}/nodes/{node_id}/regenerate` |
| Conversations | Conversation list/create, messages, events, runs, and image requests under `/studio/conversations`; `GET /studio/runs` lists runs |
| Media | `GET /studio/artifacts/{artifact_id}`, image generations under `/studio/image-generations` |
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

Automatic runs queue in the in-process coordinator; after `research_web`, they pause at the approval gate until the latest research version is explicitly approved. Manual runs advance through `/studio/runs/{run_id}/steps/next`. On API startup, queued or running runs become interrupted, not automatically restarted. The six workflow nodes and their internal step mapping are defined in `src/content_pipeline/domain/workflow.py` and `src/content_pipeline/application/steps/definitions.py`.

## Local development

Start the API as below, then run the frontend separately in another terminal; Vite proxies `/studio` and `/health` to the API on port 8000:

```sh
npm ci --prefix web
npm run dev --prefix web
```

The frontend opens at `http://127.0.0.1:5173`.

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
├── api/                         HTTP routes, including workflow actions
├── application/pipeline/        Run orchestration, approval, regeneration
├── application/steps/           Step definitions, implementations, registry
├── domain/                      Workflow dependencies and contracts
├── adapters/
│   ├── research/                Exa Search API integration
│   ├── llm/                     LiteLLM text client
│   ├── images/                  LiteLLM image client
│   └── artifacts/               Filesystem artifact I/O
└── infrastructure/persistence/ SQLite and repositories

web/         React/Vite Studio UI and workflow-canvas tests
alembic/     Database migrations
config/      Platform and model configuration
prompts/     Platform prompt templates
tests/       Unit and integration tests
```

SQLite and artifacts live in the `studio-data` Docker volume mounted at `/data`, separate from the host's `./data`. Existing host images are not imported into runs. `docker compose down` retains the volume; `docker compose down -v` deletes it and its contents.

For a consistent backup, stop the stack first, then archive the volume without starting the API:

```sh
docker compose down
docker compose run --rm --no-deps --entrypoint tar api -C /data -cf - . > studio-data-backup.tar
```

## Data and checks

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
npm test --prefix web -- --run
npm run build --prefix web
```
