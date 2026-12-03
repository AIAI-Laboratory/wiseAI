# Project rules

## Scope and source of truth

This repository is the Python 3.12+ FastAPI backend. It does not currently contain a frontend application. Use the checked-out source tree and `README.md` for operational behavior; verify older architecture notes against code before relying on them. `pyproject.toml` is authoritative for Python tooling.

## Module layout

- `src/content_pipeline/main.py` composes the FastAPI application, adapters, persistence, services, and routers.
- `src/content_pipeline/api/` owns HTTP routes and request/response boundaries. Keep business orchestration in application services.
- `src/content_pipeline/application/pipeline/` owns pipeline coordination and run lifecycle; `application/steps/` owns step definitions, implementations, and registry.
- `src/content_pipeline/domain/` owns pipeline, run, platform, and API-independent contracts.
- `src/content_pipeline/adapters/` owns LLM, image, and artifact I/O.
- `src/content_pipeline/infrastructure/persistence/` owns database setup, ORM models, and repositories.
- `config/platforms.yaml` owns platform profiles; `config/litellm_config.yaml` owns LiteLLM model aliases; `prompts/` owns platform prompt templates.
- `alembic/versions/` contains database migrations. Add a new migration for schema changes; preserve migrations that may already have been applied.
- `tests/unit/`, `tests/integration/`, and `tests/support/` contain unit tests, API/persistence tests, and test-only helpers respectively.

Keep these boundaries when adding features. Reuse the existing module and dependency-injection patterns before introducing a new abstraction or dependency.

## Pipeline and API contracts

- Keep `STEP_IDS`, step definitions, executor mappings, and registry contents aligned.
- Preserve API request/response schemas, HTTP status behavior, run snapshots, per-platform failure isolation, and resume semantics unless a behavior change is explicitly intended.
- Keep platform defaults and prompts in their configuration files; do not hard-code platform-specific policy into unrelated layers.
- Keep provider credentials in environment variables. `.env.example` contains placeholders only; never commit live credentials, local databases, or generated artifacts.

## Python format and verification

Use `uv` for dependency and project commands. Follow `pyproject.toml`: Ruff line length 88, Python 3.12 target, lint rules `E`, `F`, `I`, `UP`, and strict mypy. Preserve async behavior at I/O boundaries and type public interfaces.

Run the focused tests for changed behavior, then the relevant backend checks:

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```

## Documentation

Update `README.md` when setup, API behavior, configuration, or operations change. Keep `docs/02-system-architecture.md` aligned with the actual backend modules and registered routes; do not document a frontend or service that is absent from the current Compose configuration.
