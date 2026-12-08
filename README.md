# WiseAI

[![GitHub stars](https://img.shields.io/github/stars/AIAI-Laboratory/wiseAI?style=flat)](https://github.com/AIAI-Laboratory/wiseAI/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/AIAI-Laboratory/wiseAI?style=flat)](https://github.com/AIAI-Laboratory/wiseAI/forks)
[![GitHub issues](https://img.shields.io/github/issues/AIAI-Laboratory/wiseAI?style=flat)](https://github.com/AIAI-Laboratory/wiseAI/issues)
[![License: PolyForm Strict 1.0.0](https://img.shields.io/badge/license-PolyForm%20Strict%201.0.0-lightgrey)](LICENSE)

WiseAI provides local Python clients and a FastAPI API for text Q&A, web search, research synthesis, image generation, and a synchronous three-phase content workflow. The same local server serves a browser Workbench for testing those routes; it is not a product-facing Studio. The current HTTP contract is in [docs/05-api.md](docs/05-api.md); POC behavior and limitations are documented in [docs/06-content-workflow-spec.md](docs/06-content-workflow-spec.md).

## Requirements

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)
- `make`
- `curl`
- `flock` (util-linux on Linux)

## Set up the Python environment

Install uv using the [official installation instructions](https://docs.astral.sh/uv/getting-started/installation/), then run:

```sh
make setup
```

Add runtime dependencies with `uv add <package>` and development dependencies with `uv add --dev <package>`. Commit both `pyproject.toml` and `uv.lock` so environments resolve from the same dependency lock.

## License

WiseAI is licensed under [PolyForm Strict 1.0.0](LICENSE), a source-available license that is not OSI-approved open source. It permits noncommercial purposes, including personal use and specified noncommercial organizations, but does not grant rights to distribute, modify, or create derivative works. Copyright (c) 2026 Ha Trong Nguyen.

## Brand assets

[`assets/brand/`](assets/brand/) contains the reusable WiseAI brand files:

- `wiseai-mark.svg`: standalone N mark.
- `favicon.svg` and `favicon.ico`: browser icons.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, checks, and pull request guidance. Report bugs or request changes through [GitHub Issues](https://github.com/AIAI-Laboratory/wiseAI/issues).

## Project guidance

- [`AGENTS.md`](AGENTS.md): instructions for AI coding agents.
- [`RULE.md`](RULE.md): project rules.
- [`docs/00-overview.md`](docs/00-overview.md): product overview and links to the design documents.
- [`docs/07-repository-layout.md`](docs/07-repository-layout.md): source, documentation, UX/UI kit, and local artifact directories.

## LLM, search, and image SDK

The project provides a local FastAPI app with interactive Swagger docs, plus asynchronous Python clients. Text Q&A and research synthesis use the LiteLLM Python SDK directly (not LiteLLM Proxy). Web search uses Tavily, and image generation has its own model and endpoint settings. See the [API reference](docs/05-api.md) for request and response contracts, validation, errors, logging, and provider settings.

### Configure providers

Run `make env` to create `.env` from `.env.example` if it is missing; an existing `.env` is left unchanged. Then set `LLM_API_KEY` and `SEARCH_API_KEY`. Text and image defaults use the XAH OpenAI-compatible endpoint at `https://api.xah.io/v1`, with models `deepseek-v4.1-flash` and `daongocson12022004/gpt-image-2`. The `openai/` prefix in `LLM_MODEL` and `IMAGE_MODEL` is LiteLLM routing syntax; LiteLLM resolves it to the model ID sent to XAH. Both calls use `LLM_API_KEY`; set `IMAGE_API_KEY` only if you need a separate image credential. `SEARCH_API_KEY` is a Tavily key.

`Settings.from_env()` reads process environment variables. For a local `.env`, run commands with `uv run --env-file .env ...`. Do not commit `.env` or put real credentials in `.env.example`.

### Run the API and open Swagger

```sh
make env
# Add provider keys to .env, then start the local server.
make start
```

Open <http://127.0.0.1:8000/> for the browser Workbench or <http://127.0.0.1:8000/docs> to try requests through Swagger UI. The Workbench calls same-origin API routes and asks for confirmation before provider calls; confirmation does not estimate or cap cost. Its run-history view stores run IDs in browser storage because the API has no run-list endpoint. Use `make status` to check the server, `make logs` to follow its log, `make restart` to restart it, and `make stop` to stop it. `Ctrl+C` exits the log viewer without stopping the API. Logs are stored under the ignored `.wiseai/` directory. The API also serves `/openapi.json` and `/redoc`. Request logs include route, status, duration, and request ID; provider failures include the operation and error type. Prompts, request bodies, and provider error messages are not logged. Match the response's `X-Request-ID` header to its log entry.

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Process health check |
| `POST /api/v1/qa` | Text-model question answering |
| `POST /api/v1/search` | Web search |
| `POST /api/v1/research` | Search and cited synthesis |
| `POST /api/v1/images` | Image generation |
| `POST /api/v1/content-runs` | Create and research a content run |
| `GET /api/v1/content-runs/{run_id}` | Retrieve run status and outputs |
| `POST /api/v1/content-runs/{run_id}/phase-2` | Create a reviewable creative plan |
| `POST /api/v1/content-runs/{run_id}/phase-3` | Generate approved copy and selected images |
| `GET /api/v1/content-runs/{run_id}/assets/{asset_id}` | Download a tracked run image |

This test API has no authentication, rate limiting, or cross-origin access. Keep it bound to `127.0.0.1`; do not expose it publicly. Provider calls can incur charges.

### Use the Python clients

```python
import asyncio

from wiseai import ImageGenerator, LLMClient, ResearchService, Settings, WebSearchClient


async def main() -> None:
    settings = Settings.from_env()
    llm = LLMClient(settings)

    answer = await llm.ask("Explain the difference between weather and climate.")
    print(answer)

    research = ResearchService(WebSearchClient(settings), llm)
    report = await research.research("Recent advances in battery recycling")
    print(report.answer)
    for source in report.sources:
        print(source.title, source.url)

    image = await ImageGenerator(settings).generate("A red fox in a snowy forest")
    print(image.url or "Image returned as base64 data")


asyncio.run(main())
```

Search excerpts are treated as untrusted reference data during synthesis. The image client returns the provider's URL or base64 payload; it does not download or store generated files. Calling these methods sends prompts or search queries to the configured providers and may incur charges.

### Checks

```sh
uv run pytest
uv run ruff check src/wiseai tests
uv build
```

Tests mock provider calls; they do not verify credentials, model availability, provider compatibility, or live billing behavior.
