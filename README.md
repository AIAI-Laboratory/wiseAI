# Content pipeline

Python 3.12+ API and backend for a fixed, five-step content workflow. Local development without Docker requires [uv](https://docs.astral.sh/uv/).
 

## Docker Compose

Requires Docker Engine and Docker Compose. Create `.env` from `.env.example` only if it does not already exist, then set `LITELLM_PROXY_API_KEY` and `XAH_API_KEY`. Never place real keys in the example file.

```sh
test -f .env || cp .env.example .env
docker compose up --build -d
```

Compose starts the FastAPI backend and LiteLLM Proxy. The API applies Alembic migrations at startup; no frontend is included.

The proxy image installs the pinned `litellm[proxy]` dependencies from `docker/litellm/requirements.txt`. To update the proxy, edit `docker/litellm/requirements.in`, regenerate the lock with `uv pip compile docker/litellm/requirements.in --python-version 3.12 --no-emit-index-url -o docker/litellm/requirements.txt`, and rebuild.

The API runs image generation through the configured upstream model and may incur charges.

```sh
docker compose ps
docker compose logs --tail=100 api
docker compose logs --tail=100 litellm
docker compose restart
docker compose down
```

SQLite and Studio artifacts live in the `studio-data` Docker volume, separate from the host's `./data`. Existing host images are not imported or attached to a Studio run. `docker compose down` retains the volume; `docker compose down -v` deletes it and its contents.

For a consistent backup, stop the stack first, then archive the volume without starting the API:

```sh
docker compose down
docker compose run --rm --no-deps --entrypoint tar api -C /data -cf - . > studio-data-backup.tar
```

If startup fails, check that keys are set and `docker compose logs` shows successful migrations and proxy startup. A container healthcheck does not verify upstream model access.

## Local setup

```sh
uv sync
test -f .env || cp .env.example .env
```

```sh
set -a
. ./.env
set +a
uv tool run --from 'litellm[proxy]' litellm --config config/litellm_config.yaml --host 127.0.0.1 --port 4000
```

Apply database migrations before starting the backend:

```sh
mkdir -p data
uv run alembic upgrade head
```

The default SQLite database is `./data/studio.db`; artifacts are stored under `data/artifacts`.

Start the API:

```sh
uv run uvicorn content_pipeline.main:app --reload --host 127.0.0.1 --port 8000
```

The API provides `GET /health` and the routes below.

For LiteLLM diagnostics, `GET /health/llm` checks proxy access without invoking a model. `POST /health/llm/check` probes both model aliases by default; pass `{"models":["content-text"]}` or `{"models":["content-image"]}` to check one. Model probes make real upstream requests and may incur charges. Results report per-model status without returning model output or upstream error details.

```sh
curl -fsS http://localhost:9910/health/llm
curl -fsS -X POST http://localhost:9910/health/llm/check \
  -H 'Content-Type: application/json' \
  -d '{"models":["content-text","content-image"]}'
```

## Workflow and API

The fixed six-step sequence is `input` → `normalize_brief` → `optimize_input` → `generate_posts` → `generate_image_prompts` → `generate_image`. The Studio API exposes:

- `GET /studio/platforms`
- `GET /studio/pipeline`, `GET /studio/pipeline/config`, `PUT /studio/pipeline/config`
- `POST /studio/runs`, `GET /studio/runs/{run_id}`, `POST /studio/runs/{run_id}/resume`
- `POST /studio/step-tests`
- `GET /studio/artifacts/{artifact_id}`

The compact run request can select platform profiles and override safe fields:

```json
{
  "brief": "Ra mắt dòng cà phê cold brew",
  "platforms": ["facebook", "instagram"],
  "overrides": {
    "instagram": {"copy": {"max_chars": 1800}}
  }
}
```

Resolution order is `defaults < platform profile < run override`; the resolved configuration is snapshotted with the run. Copy length counts the rendered caption, CTA, hashtags and separators. A platform failure is retained separately from successful platform output and resume re-runs only failed branches.

Configuration endpoints exist, but all six steps currently use `EmptyConfig`; there are no editable per-step options yet. Runs execute asynchronously after being accepted as `queued`. Failed runs can be resumed from the first failed step; queued or running runs found at process startup are marked interrupted and are not automatically restarted.

To add or change steps, update the step definitions and their ordered IDs in `src/content_pipeline/application/steps/definitions.py`, implement matching executors in `src/content_pipeline/application/steps/implementations.py`, and register all executors with the default registry.

The test-only API preview app at `tests.support.studio_preview:app` uses deterministic injected adapters and isolated storage. It makes no model/provider requests and requires no real model credentials. Apply its migrations, then start the API:

```sh
mkdir -p data
STUDIO_DATABASE_URL=sqlite+aiosqlite:///./data/studio-preview.db uv run alembic upgrade head
LITELLM_PROXY_API_KEY=preview-placeholder STUDIO_DATABASE_URL=sqlite+aiosqlite:///./data/studio-preview.db uv run uvicorn tests.support.studio_preview:app --host 127.0.0.1 --port 8000
```

Preview data uses `./data/studio-preview.db` and `./data/studio-preview-artifacts`. Include `STUDIO_PREVIEW_FAIL` in a submitted brief to make `normalize_brief` fail deterministically.

## Backend quality commands

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```
