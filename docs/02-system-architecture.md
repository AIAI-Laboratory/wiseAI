# System architecture

## Runtime

```mermaid
flowchart LR
    Browser[Local browser] -->|GET / and static files| API[FastAPI application]
    Browser -->|same-origin API calls| API
    API --> Workbench[web/index.html and assets]
    API --> LLM[LLMClient]
    API --> Search[WebSearchClient]
    API --> Research[ResearchService]
    API --> Images[ImageGenerator]
    API --> Content[Content workflow]
    Content --> RunStore[Local run store]
    LLM --> LiteLLM[LiteLLM Python SDK]
    Images --> LiteLLM
    LiteLLM --> XAH[XAH-compatible endpoint]
    Search --> Tavily[Tavily API]
    Research --> Search
    Research --> LLM
```

`create_app()` builds provider clients from `Settings` and registers health, Q&A, search, research, image, and content-workflow routes. It also serves the Workbench and static files from the repository. Content runs and artifacts are persisted under `.wiseai/runs/`; there is no database.

## Modules

- `src/wiseai/api.py` defines the FastAPI app, request and response models, validation, provider error mapping, request IDs, and HTTP request logging.
- `src/wiseai/settings.py` reads provider URLs, models, API keys, image size, and timeouts from environment variables.
- `src/wiseai/llm.py` calls `litellm.acompletion` for non-streaming text responses.
- `src/wiseai/search.py` calls Tavily with basic search depth and filters malformed or non-HTTP(S) source URLs.
- `src/wiseai/research.py` calls search once, then asks the text model to answer from the returned excerpts. If no sources are found, it returns a fixed no-sources answer without calling the model.
- `src/wiseai/images.py` calls `litellm.aimage_generation` for one image and returns the provider URL, base64 data, and revised prompt when available.
- `src/wiseai/content_runs.py` validates run briefs, persists run manifests and artifacts, validates uploaded/generated images, enforces retention, and serves only tracked assets through the API.
- `src/wiseai/content_workflow.py` defines bounded plan/copy schemas, prompts, and provider-response parsing. The API gates phase transitions and provider calls.
- `web/index.html` and `web/assets/` contain the vanilla HTML, CSS, and JavaScript for the local testing Workbench. The UI calls the same-origin `/api/v1` routes and does not add a separate frontend server.

LiteLLM is used as a Python library. The project does not run LiteLLM Proxy. Text and image requests use their configured model and URL; image credentials fall back to `LLM_API_KEY` when `IMAGE_API_KEY` is empty. Search uses the separate `SEARCH_API_KEY`.

## Local operation

`make start` launches Uvicorn on `127.0.0.1:8000`; `make stop`, `make restart`, `make status`, and `make logs` manage or inspect that process. The Makefile requires `uv`, `curl`, and `flock`. `make setup` runs `uv sync`; `make env` copies `.env.example` only when `.env` is absent.

The API serves the Workbench at `/`, its files under `/assets/`, and brand files under `/brand/`. It also serves Swagger UI at `/docs`, ReDoc at `/redoc`, and the OpenAPI schema at `/openapi.json`. The provider settings and exact routes are listed in the [API reference](05-api.md).

## Main flow status

The synchronous local content POC supports Phase 1 intake and search, Phase 2 creative planning, and Phase 3 copy/image generation. It has filesystem persistence but no run queue. The local Workbench is a testing surface, not a product-facing Studio. Consent fields record caller intent only; they are not authentication. The flow does not publish, fetch arbitrary URLs, or send uploaded reference photos to the image provider.
