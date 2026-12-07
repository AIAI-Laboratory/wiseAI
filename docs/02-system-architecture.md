# System architecture

## Runtime

```mermaid
flowchart LR
    Caller[Local API caller] --> API[FastAPI application]
    API --> LLM[LLMClient]
    API --> Search[WebSearchClient]
    API --> Research[ResearchService]
    API --> Images[ImageGenerator]
    LLM --> LiteLLM[LiteLLM Python SDK]
    Images --> LiteLLM
    LiteLLM --> XAH[XAH-compatible endpoint]
    Search --> Tavily[Tavily API]
    Research --> Search
    Research --> LLM
```

`create_app()` builds the provider clients from `Settings` and registers the health, Q&A, search, research, and image routes. The API has no database or persistent workflow state.

## Modules

- `src/wiseai/api.py` defines the FastAPI app, request and response models, validation, provider error mapping, request IDs, and HTTP request logging.
- `src/wiseai/settings.py` reads provider URLs, models, API keys, image size, and timeouts from environment variables.
- `src/wiseai/llm.py` calls `litellm.acompletion` for non-streaming text responses.
- `src/wiseai/search.py` calls Tavily with basic search depth and filters malformed or non-HTTP(S) source URLs.
- `src/wiseai/research.py` calls search once, then asks the text model to answer from the returned excerpts. If no sources are found, it returns a fixed no-sources answer without calling the model.
- `src/wiseai/images.py` calls `litellm.aimage_generation` for one image and returns the provider URL, base64 data, and revised prompt when available.

LiteLLM is used as a Python library. The project does not run LiteLLM Proxy. Text and image requests use their configured model and URL; image credentials fall back to `LLM_API_KEY` when `IMAGE_API_KEY` is empty. Search uses the separate `SEARCH_API_KEY`.

## Local operation

`make start` launches Uvicorn on `127.0.0.1:8000`; `make stop`, `make restart`, `make status`, and `make logs` manage or inspect that process. The Makefile requires `uv`, `curl`, and `flock`. `make setup` runs `uv sync`; `make env` copies `.env.example` only when `.env` is absent.

The API serves Swagger UI at `/docs`, ReDoc at `/redoc`, and the OpenAPI schema at `/openapi.json`. The provider settings and exact routes are listed in the [API reference](05-api.md).

## Main flow status

The content-creation flow described in the product direction is not part of this runtime. There is no orchestration layer, persistence, run queue, or frontend. Those parts need a separate design and implementation.
