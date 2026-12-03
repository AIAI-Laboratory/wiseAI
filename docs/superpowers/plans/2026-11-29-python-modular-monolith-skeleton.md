# Python Modular Monolith Skeleton Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish a runnable Python modular-monolith foundation using FastAPI, uv, and LiteLLM Proxy configuration without inventing business schemas or model providers.

**Architecture:** FastAPI is the HTTP entry point; application and domain packages remain separate from HTTP and SDK details. An LLM adapter calls LiteLLM Proxy through the OpenAI-compatible Python client. LiteLLM Proxy owns model aliases/provider routing in YAML; the initial config remains intentionally without provider entries until one is selected.

**Tech Stack:** Python 3.12 baseline, uv, FastAPI, Pydantic, pydantic-settings, OpenAI Python SDK, pytest, HTTPX, PyYAML, Ruff, mypy, LiteLLM Proxy.

**Spec:** `docs/superpowers/specs/2026-11-29-content-image-pipeline-design.md`

## Global Constraints

- Keep one Python application with modules divided by responsibility; do not create business microservices.
- FastAPI owns the HTTP layer; application/domain logic must not depend on FastAPI route handlers.
- LiteLLM Proxy owns model aliases and provider mapping in `config/litellm_config.yaml`.
- Provider credentials and proxy keys come from environment variables; never commit real secrets.
- Do not add a fake LLM provider/model, image-generation adapter, brief schema, database, queue, Docker, or workflow engine.
- The initial LiteLLM config is a syntactic scaffold and is not expected to generate images or make real model calls until a provider/model is selected.
- Use uv project metadata and lockfile; use `src/content_pipeline/` as the import package.
- Use Python 3.12 for the initial project baseline because the current workstation runtime is Python 3.12.16; adjust if the deployment target requires an older runtime.

## Review Focus

- **Missing proxy configuration:** app health must work without a running Proxy, but an LLM call must not silently proceed without proxy settings. Test the health endpoint without proxy access and settings validation at the adapter boundary.
- **Model alias drift:** the LLM adapter must send the requested alias unchanged to the Proxy. Test the outgoing request body with a local mock transport.
- **Provider invention:** the config must contain no made-up provider/model and explicitly signal that setup is incomplete. Parse the YAML and assert the model list is empty.
- **Secret leakage:** `.env` is covered by `.gitignore` and `.env.example` contains only non-secret examples. Verify both files without creating or exposing credentials.
- **Layer leakage:** HTTP models/routes must not construct SDK clients or embed provider configuration. Keep provider construction in the adapter and verify through the module/file review in Task 4.

---

## File Structure

- Create `.gitignore`: ignore `.env`, virtual environments, bytecode, test/type/lint caches, and build outputs.
- Create `.python-version`, `pyproject.toml`, `uv.lock`, and `README.md`: uv-managed Python package, baseline commands, and local setup notes.
- Create `.env.example`: names and non-secret examples for app-to-Proxy connection settings.
- Create `config/litellm_config.yaml`: empty model registry scaffold; populate only after a real provider/model is selected.
- Create `src/content_pipeline/main.py`: FastAPI application entry point and health route registration.
- Create `src/content_pipeline/settings.py`: typed settings loaded from environment and optional local `.env`.
- Create package markers under `src/content_pipeline/{api,application,domain,adapters/llm}/` to establish the agreed module boundaries without placeholder business classes.
- Create `src/content_pipeline/adapters/llm/client.py`: async OpenAI-compatible client adapter for LiteLLM Proxy.
- Create `tests/unit/` and `tests/integration/` tests for settings, Proxy config, LLM adapter, and health route.
- Update `docs/00-overview.md`, `docs/02-system-architecture.md`, `docs/03-workflow-and-data-contracts.md`, and `docs/04-decisions-and-open-questions.md` to match the approved stack and remaining open decisions.

## Tasks

### Task 1: Initialize the uv package

**Files:**
- Create: `.gitignore`
- Create: `.python-version`
- Create: `pyproject.toml`
- Create: `uv.lock`
- Create: `README.md`
- Create: `src/content_pipeline/__init__.py`

**Interfaces:**
- Consumes: current approved `docs/` and spec.
- Produces: installable `content-pipeline` project and import package `content_pipeline` managed by uv.

- [ ] **Step 1: Initialize the packaged uv project**

  Run `uv init --lib` in the existing project root, then set the project name to `content-pipeline` in `pyproject.toml` and set `.python-version` and `requires-python` to Python 3.12. Keep the existing `docs/` tree.

- [ ] **Step 2: Add runtime and development dependencies**

  Add runtime dependencies `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, and `openai`. Add development group dependencies `pytest`, `httpx`, `PyYAML`, `ruff`, and `mypy`. Configure Ruff and mypy in `pyproject.toml`; keep test and lint commands documented in `README.md`.

- [ ] **Step 3: Add project ignore rules and resolve the lockfile**

  Ignore `.env`, `.venv/`, Python bytecode, test/lint/type caches, and build outputs. Run `uv lock` and `uv sync --locked`.

- [ ] **Step 4: Verify the package environment**

  Run: `uv run python -c "import content_pipeline"`
  Expected: exits 0 using the uv-managed environment.

### Task 2: Add settings and a minimal FastAPI entry point

**Files:**
- Create: `src/content_pipeline/settings.py`
- Create: `src/content_pipeline/main.py`
- Create: `src/content_pipeline/api/__init__.py`
- Create: `src/content_pipeline/api/health.py`
- Create: `src/content_pipeline/application/__init__.py`
- Create: `src/content_pipeline/domain/__init__.py`
- Create: `src/content_pipeline/adapters/__init__.py`
- Create: `tests/unit/test_settings.py`
- Create: `tests/integration/test_health.py`
- Modify: `pyproject.toml` only if test configuration is needed.

**Interfaces:**
- Consumes: `content_pipeline` package and dependencies from Task 1.
- Produces: `Settings` for Proxy URL/key and `GET /health` returning `{"status": "ok"}`. The health route must not call or require LiteLLM Proxy.

- [ ] **Step 1: Write tests first**

  Add `test_settings_reads_proxy_connection_from_environment` for Proxy URL/key and `test_health_returns_ok_without_proxy_connection` for the HTTP health route.

- [ ] **Step 2: Run the tests and verify the expected failures**

  Run: `uv run pytest tests/unit/test_settings.py tests/integration/test_health.py -q`
  Expected: FAIL because the settings, app, and route do not exist yet.

- [ ] **Step 3: Implement settings and the health route**

  Use `pydantic-settings` for environment configuration. Keep app startup independent of a live Proxy. Register the health route through the FastAPI app; do not add a business endpoint or fake workflow.

- [ ] **Step 4: Run the focused tests**

  Run: `uv run pytest tests/unit/test_settings.py tests/integration/test_health.py -q`
  Expected: PASS.

### Task 3: Add LiteLLM Proxy configuration and its client adapter

**Files:**
- Create: `config/litellm_config.yaml`
- Create: `.env.example`
- Create: `src/content_pipeline/adapters/llm/__init__.py`
- Create: `src/content_pipeline/adapters/llm/client.py`
- Create: `tests/unit/test_litellm_config.py`
- Create: `tests/unit/test_litellm_client.py`
- Modify: `src/content_pipeline/settings.py`

**Interfaces:**
- Consumes: `Settings` from Task 2.
- Produces: `LiteLLMProxyClient.complete(model_alias, messages)` using an injected `openai.AsyncOpenAI` client configured with the Proxy base URL and app-to-Proxy key.

- [ ] **Step 1: Write configuration and adapter tests first**

  Add `test_proxy_config_has_no_unselected_model` to parse the YAML and assert `model_list == []`. Add `test_complete_sends_model_alias_to_proxy` using an HTTPX mock transport to assert the outgoing chat-completions request carries the exact alias and returns the decoded SDK response.

- [ ] **Step 2: Run the tests and verify the expected failures**

  Run: `uv run pytest tests/unit/test_litellm_config.py tests/unit/test_litellm_client.py -q`
  Expected: FAIL because the config and adapter do not exist yet.

- [ ] **Step 3: Implement the Proxy config and client adapter**

  Keep model list empty until the user selects a provider/model. Read the Proxy URL/key from `Settings`; accept the model alias as a call argument. Do not embed provider names, API keys, prompts, or brief schema in the adapter.

- [ ] **Step 4: Run the focused tests**

  Run: `uv run pytest tests/unit/test_litellm_config.py tests/unit/test_litellm_client.py -q`
  Expected: PASS without external network calls.

### Task 4: Align architecture docs and run the project quality gate

**Files:**
- Modify: `docs/00-overview.md`
- Modify: `docs/02-system-architecture.md`
- Modify: `docs/03-workflow-and-data-contracts.md`
- Modify: `docs/04-decisions-and-open-questions.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: implementation choices from Tasks 1–3 and the approved spec.
- Produces: documentation consistent with the actual skeleton and exact local verification commands.

- [ ] **Step 1: Update docs and README**

  Document FastAPI, Pydantic settings, uv, LiteLLM Proxy, the OpenAI-compatible client, the empty/unconfigured model list, and the remaining provider/image/schema decisions. Keep claims about running models out until a provider is configured.

- [ ] **Step 2: Run the full focused project checks**

  Run: `uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy src`
  Expected: all tests pass, Ruff reports no issues or formatting changes, and mypy reports no errors.

- [ ] **Step 3: Verify documentation links and secret handling**

  Verify all numbered `docs/00`–`docs/04` links resolve; review `.gitignore` and `.env.example` to confirm `.env` is ignored and the example contains no credentials. Expected: links resolve, and no secret values are present.

## Self-Review

- **Spec coverage:** modular monolith and package structure → Tasks 1–2; FastAPI/Pydantic and environment settings → Task 2; LiteLLM Proxy config/client and secrets → Task 3; uv/lockfile and quality tools → Task 1; docs synchronization and verification → Task 4.
- **Step clarity:** each implementation task starts with named tests and expected failures, then the smallest implementation and focused verification.
- **Interface consistency:** `Settings` is produced by Task 2 and consumed by Task 3; `LiteLLMProxyClient.complete` accepts an alias and messages and returns the SDK chat completion.
- **Review Focus:** the five risks are checked by health/settings tests, adapter mock-transport tests, YAML parsing, secret-ignore verification, and final module review.
- **Proportion:** four tasks create only the approved skeleton; no image workflow, model/provider setup, persistence, queue, deployment, or frontend is added.
