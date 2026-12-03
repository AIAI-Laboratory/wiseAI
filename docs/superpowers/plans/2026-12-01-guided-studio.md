# Guided Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an internal React/TypeScript stepper studio that executes the fixed content-to-image pipeline through a Python/FastAPI modular monolith, with inspectable step state, SQLite persistence, and local artifacts.

**Architecture:** FastAPI exposes pipeline metadata and run controls. A backend step registry owns versioned contracts and a sequential in-process executor; model calls remain behind LiteLLM Proxy adapters. SQLite stores run/step state and JSON payloads, while a filesystem artifact store holds generated image bytes. React/TypeScript renders the backend-declared steps and polls run state; it never receives provider credentials or calls LiteLLM directly.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy 2.x async with `aiosqlite`, Alembic, OpenAI Python SDK, LiteLLM Proxy, uv, React 19, TypeScript, Vite 7, Vitest, npm.

**Spec:** `docs/superpowers/specs/2026-11-29-content-image-pipeline-design.md`

## Global Constraints

- Keep one Python modular-monolith application; do not create business microservices.
- UI uses a fixed backend-defined step order; users cannot connect, reorder, or execute arbitrary code.
- Browser calls FastAPI only; credentials and provider mappings stay server-side.
- LiteLLM Proxy owns model aliases and provider routing in `config/litellm_config.yaml`.
- Use `content-text` for text steps and `content-image` for image generation; do not duplicate provider mappings in application code.
- Persist after every step; failed runs stop later steps and preserve completed outputs.
- Runner is sequential and in-process; a process restart may interrupt a run and is not auto-resumed in this iteration.
- JSON payloads contain small structured data; images/files are local artifact references, never base64 in run JSON.
- Default tests must not call paid/live models; live smoke tests are explicit and separate.
- Never commit credentials or expose `XAH_API_KEY`/`LITELLM_PROXY_API_KEY` to the frontend.

## Review Focus

- **Invalid structured LLM output:** a malformed or schema-invalid response must fail the owning step and must not reach image generation. Test in Task 3 and Task 5.
- **Step ordering and partial failure:** a failure at step N must leave prior steps succeeded, later steps skipped, and allow retry from N. Test in Task 5.
- **Artifact integrity:** missing/invalid image bytes or an unsafe artifact ID must fail safely without filesystem escape. Test in Task 4 and Task 6.
- **Run concurrency:** separate runs may progress concurrently; the same run cannot execute twice concurrently. Test both conditions in Task 5.
- **Secret and model-boundary leakage:** UI/API responses contain aliases and metadata only, not API keys or upstream provider configuration. Test in Task 6 and Task 7.

---

## File Structure

- Modify `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`, `src/content_pipeline/settings.py`: add persistence dependencies, `StudioSettings`, and ignore local database/artifact/build outputs.
- Create `src/content_pipeline/domain/pipeline.py`, `src/content_pipeline/domain/runs.py`, `src/content_pipeline/domain/contracts.py`: framework-independent step, run, artifact, and fixed-pipeline types.
- Create `src/content_pipeline/application/steps/base.py`, `registry.py`, `definitions.py`: versioned step protocol, registry, schemas, and initial step definitions.
- Create `src/content_pipeline/application/pipeline/executor.py`, `service.py`: sequential execution and run commands.
- Create `src/content_pipeline/adapters/images/client.py`, `src/content_pipeline/adapters/artifacts/filesystem.py`: image-generation and local artifact ports.
- Create `src/content_pipeline/infrastructure/persistence/database.py`, `models.py`, `repositories.py`, and root `alembic/versions/`: SQLite engine, schema, and repositories.
- Create/modify `src/content_pipeline/api/studio.py`, `src/content_pipeline/api/artifacts.py`, `src/content_pipeline/api/dependencies.py`, `src/content_pipeline/main.py`: metadata, config, run, step-test, artifact routes and app wiring.
- Create `tests/unit/test_step_registry.py`, `test_step_contracts.py`, `test_image_client.py`, `test_artifact_store.py`, `test_executor.py`, `tests/integration/test_studio_api.py`, and `tests/support/studio_preview.py`.
- Create `web/package.json`, `web/tsconfig*.json`, `web/vite.config.ts`, `web/index.html`, `web/src/main.tsx`, `web/src/App.tsx`, `web/src/api/client.ts`, `web/src/features/studio/*`, `web/src/styles.css`, and frontend tests under `web/src/**/*.test.tsx`.
- Modify `docs/00-overview.md`, `docs/01-goals-and-scope.md`, `docs/02-system-architecture.md`, `docs/03-workflow-and-data-contracts.md`, `docs/04-decisions-and-open-questions.md`, and `README.md` after implementation reflects reality.

## API and Domain Contract

Use these stable names throughout implementation:

```text
GET  /studio/pipeline
GET  /studio/pipeline/config
PUT  /studio/pipeline/config
POST /studio/runs
GET  /studio/runs/{run_id}
POST /studio/runs/{run_id}/resume
POST /studio/step-tests
GET  /studio/artifacts/{artifact_id}
```

`GET /studio/pipeline` returns a versioned pipeline definition. Each step exposes `id`, `type`, `version`, display label, ordered position, input schema, config schema, output schema, and supported UI field descriptors (`text`, `textarea`, `number`, `select`). Schemas are metadata for the UI; execution validation remains Pydantic/server-side.

The initial fixed definition is:

```text
input
normalize_brief
optimize_input
generate_image_prompts
generate_image
```

`qa_export` is not implemented until its contract is defined; do not add a fake step.

The first concrete contracts are:

- `input`: `{brief: str}` → `{brief: str}`; brief must be non-empty and bounded to 20,000 characters.
- `normalize_brief@1`: `{brief: str}` → `{topic: str, audience: str, objective: str, key_message: str, visual_direction: str, constraints: list[str]}`; required strings are non-empty after validation.
- `optimize_input@1`: normalized brief → same fields plus `optimized_brief: str`; deterministic transformation, no model call.
- `generate_image_prompts@1`: optimized brief → `{prompts: list[str]}`; list length 1–4 and each prompt non-empty/bounded.
- `generate_image@1`: `{prompt: str, size: Literal["1024x1024"], n: Literal[1]}` → one `ArtifactRef`; call alias `content-image`, decode returned `b64_json`, and persist bytes.
- In full runs and upstream-backed step tests, map the first generated prompt (`prompts[0]`) into `GenerateImageInput(prompt=..., size="1024x1024", n=1)`; v1 generates one artifact and does not fan out.

LLM steps use the existing chat adapter and a strict JSON contract: extract assistant text, parse JSON, validate with the step's Pydantic output model, and fail closed on parse/validation errors. No silent repair or fallback values.

`GET/PUT /studio/pipeline/config` read/save editable step configuration; aliases remain fixed server-side. `POST /studio/runs` accepts the initial brief and optional config overrides, snapshots pipeline version/config, creates a full run, and returns `{run_id, status}`. `POST /studio/step-tests` runs one registered step without mutating a source run; it accepts either an explicit `input_override` or `source_run_id` plus `step_id` to resolve the preceding successful output. It returns the step-test `run_id`. `POST /studio/runs/{run_id}/resume` retries the failed step and continues only that run. `GET /studio/runs/{run_id}` returns run kind/status and ordered step attempts with safe input/output, error code/message, timestamps, and artifact references.

## Tasks

### Task 1: Extend project foundation and frontend scaffold

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`, `src/content_pipeline/settings.py`
- Create: `web/package.json`, `web/package-lock.json`, `web/tsconfig.json`, `web/tsconfig.node.json`, `web/vite.config.ts`, `web/index.html`, `web/src/main.tsx`, `web/src/App.tsx`, `web/src/styles.css`, `web/src/vite-env.d.ts`
- Test: `tests/unit/test_settings.py`, `web/src/App.test.tsx`

**Interfaces:**
- Produces `StudioSettings.database_url`, `artifact_root`, and `frontend_origin` from `STUDIO_DATABASE_URL`, `STUDIO_ARTIFACT_ROOT`, and `STUDIO_FRONTEND_ORIGIN`; retain the existing LiteLLM `Settings` and `LITELLM_` prefix unchanged.
- Produces a buildable React/TypeScript app with `npm run dev`, `npm run build`, `npm run typecheck`, and `npm run test`.

- [ ] **Step 1: Create the Vite React/TypeScript baseline**
  - Run `npm create vite@latest web -- --template react-ts`, then `cd web && npm install`.
  - Add Vitest, jsdom, and React Testing Library as development dependencies; expose `test`, `typecheck`, and `build` scripts.
- [ ] **Step 2: Write failing settings and shell tests**
  - Assert explicit `STUDIO_*` settings load and defaults resolve to local SQLite/artifact paths.
  - Assert the React shell renders its title and a loading/error-safe empty state.
- [ ] **Step 3: Run focused tests and verify failure**
  - Run `uv run pytest tests/unit/test_settings.py -q`; expected failure for missing `StudioSettings`.
  - Run `cd web && npm test -- --run`; expected failure for the new shell assertion.
- [ ] **Step 4: Implement settings and project configuration**
  - Keep frontend env limited to public `VITE_API_BASE_URL`; no secret variable is allowed.
  - Add dependencies: `sqlalchemy[asyncio]`, `aiosqlite`, `alembic`; add `pytest-asyncio` to the development group.
  - Ignore `data/`, `web/node_modules/`, and `web/dist/`.
- [ ] **Step 5: Run focused checks**
  - Run `uv run pytest tests/unit/test_settings.py -q && cd web && npm test -- --run && npm run typecheck && npm run build`; expected PASS.

### Task 2: Implement domain contracts and fixed step registry

**Files:**
- Create: `src/content_pipeline/domain/contracts.py`, `pipeline.py`, `runs.py`
- Create: `src/content_pipeline/application/steps/base.py`, `registry.py`, `definitions.py`
- Test: `tests/unit/test_step_contracts.py`, `tests/unit/test_step_registry.py`

**Interfaces:**

- `StepField(name: str, label: str, kind: Literal["text", "textarea", "number", "select"], required: bool, default: object | None, options: tuple[str, ...] = ())`.
- `StepExecutor.__call__(input_data: BaseModel, config: BaseModel, context: StepContext) -> Awaitable[BaseModel]`.
- `ArtifactWriter` application port: `save(run_id: str, content: bytes, media_type: str) -> ArtifactRef`; the Task 4 filesystem adapter implements it.
- `build_default_registry(executors: Mapping[str, StepExecutor]) -> StepRegistry`; definitions require injected executors and never register fake/no-op callables.
- `StepDefinition(step_id: str, label: str, position: int, step_type: str, version: int, input_model: type[BaseModel], output_model: type[BaseModel], config_model: type[BaseModel], fields: tuple[StepField, ...], execute: StepExecutor)`.
- Define `StepExecutor` and `StepDefinition` in `domain/pipeline.py`; re-export from `application/steps/base.py`, which also defines the `ArtifactWriter` application port. Avoid a domain-to-application import.
- `StepRegistry.register(definition)`, `.get(step_id)`, `.pipeline() -> PipelineDefinition`.
- `PipelineDefinition(version: str, steps: tuple[StepDefinition, ...])`.
- `StepContext(run_id: str, step_id: str, upstream_outputs: Mapping[str, object], config: Mapping[str, object])`.

- [ ] **Step 1: Write contract tests**
  - Valid input models accept the exact fields above.
  - Empty brief, overlong brief, empty normalized fields, zero prompts, and more than four prompts are rejected.
  - Registry returns the five typed steps in exact order with explicit labels and 1-based positions, and rejects duplicate IDs.
  - Registry metadata contains only declared schemas/fields, never credentials or callable details.
- [ ] **Step 2: Run tests and verify failure**
  - Run `uv run pytest tests/unit/test_step_contracts.py tests/unit/test_step_registry.py -q`; expected failure because contracts do not exist.
- [ ] **Step 3: Implement models and registry**
  - `build_default_registry(executors)` requires one executor per fixed step ID and binds it to the corresponding typed definition; no placeholder/no-op callables.
  - Metadata projection includes explicit display labels and 1-based positions as well as IDs, types, versions, schemas, and field descriptors; it excludes execution callables and secrets.
  - Labels/positions are `Input` (1), `Normalize brief` (2), `Optimize input` (3), `Generate image prompts` (4), and `Generate image` (5).
  - Keep Pydantic at the application/domain boundary; step execution receives typed models and returns typed models or artifact refs.
  - Implement `input`, `normalize_brief`, `optimize_input`, `generate_image_prompts`, and `generate_image` metadata; adapters are injected later.
- [ ] **Step 4: Run focused tests**
  - Expected PASS with exact order and validation behavior.

### Task 3: Add model ports and concrete LLM/image step behavior

**Files:**
- Modify: `src/content_pipeline/adapters/llm/client.py`
- Create: `src/content_pipeline/adapters/images/client.py`, `src/content_pipeline/application/steps/implementations.py`
- Test: `tests/unit/test_image_client.py`, `tests/unit/test_step_implementations.py`

**Interfaces:**
- `LiteLLMProxyClient.complete(model_alias, messages) -> ChatCompletion` remains the text port.
- `LiteLLMImageClient.generate(model_alias: str, prompt: str, n: int, size: str) -> Sequence[bytes]` decodes only valid base64 image payloads.
- `StepImplementations` receives injected text client, image client, and `ArtifactWriter`; `.executors() -> Mapping[str, StepExecutor]` returns callables keyed by the five fixed step IDs.

- [ ] **Step 1: Write mocked adapter/step tests**
  - Assert image calls exact alias `content-image`, prompt, `n=1`, and `size="1024x1024"`.
  - Assert missing `data`, missing `b64_json`, and invalid base64 raise typed adapter errors.
  - Assert normalize/generate-prompt steps reject malformed JSON and invalid Pydantic output without invoking later steps.
  - Assert optimize step deterministically joins `Topic`, `Audience`, `Objective`, `Key message`, `Visual direction`, then ordered `Constraints` lines; same input yields byte-identical output.
- [ ] **Step 2: Run focused tests and verify failure**
  - Run `uv run pytest tests/unit/test_image_client.py tests/unit/test_step_implementations.py -q`; expected failure before implementation.
- [ ] **Step 3: Implement adapters and step functions**
  - Use the OpenAI-compatible `images.generate` surface already supported by the proxy; keep provider model IDs out of application code.
  - Inject `ArtifactWriter` to persist validated image bytes; use `StepImplementations.executors()` to provide the five concrete registry callables.
  - Convert model output to typed Pydantic models; do not retry or invent fallback content here.
- [ ] **Step 4: Run focused tests**
  - Expected PASS with no external network.

### Task 4: Add SQLite persistence and filesystem artifacts

**Files:**
- Create: `src/content_pipeline/infrastructure/persistence/database.py`, `models.py`, `repositories.py`
- Create: `src/content_pipeline/adapters/artifacts/filesystem.py`
- Create: `alembic.ini`, `alembic/env.py`, `alembic/versions/0001_studio_runs.py`
- Test: `tests/unit/test_artifact_store.py`, `tests/integration/test_persistence.py`

**Interfaces:**
- `RunRepository.create_run(pipeline_version, config_snapshot, run_kind) -> RunRecord`.
- `RunRepository.save_step_state(run_id, step_id, state, position) -> None` and `get_run(run_id) -> RunRecord`, ordered by pipeline position then attempt.
- `PipelineConfigRepository.get_current() -> PipelineConfig` and `.save(config) -> PipelineConfig`.
- `ArtifactStore.save(run_id, content: bytes, media_type: str) -> ArtifactRef` and `open(artifact_id) -> tuple[BinaryIO, str]`.
- `ArtifactRepository.record(run_id, artifact_ref) -> None` persists artifact ID/run ID/media type in SQLite after filesystem writing.

- [ ] **Step 1: Write persistence tests**
  - Assert pipeline config and run kind survive a new SQLite session; attempts return in pipeline-position/attempt order even when inserted out of order.
  - Assert artifact bytes round-trip, path traversal/unknown IDs fail, and media type is preserved.
  - Assert artifact rows persist run ID, opaque artifact ID, and media type; run/step JSON snapshots contain artifact IDs, not filesystem absolute paths or base64 image bytes.
- [ ] **Step 2: Run focused tests and verify failure**
  - Run `uv run pytest tests/unit/test_artifact_store.py tests/integration/test_persistence.py -q`; expected failure before schema/store exists.
- [ ] **Step 3: Implement schema and repositories**
  - Use typed SQLAlchemy 2.x mappings and short-lived async sessions.
  - Tables: `pipeline_configs`, `runs`, `run_steps`, `artifacts`; store JSON input/output/config, status, error code/message, attempt number, pipeline position, and timestamps. Use unique `(run_id, step_id, attempt)`.
  - Artifact IDs are opaque generated IDs; resolve paths only beneath configured `artifact_root`.
- [ ] **Step 4: Add and apply the initial migration**
  - Run `uv run alembic upgrade head` against a temporary SQLite database.
- [ ] **Step 5: Run focused tests**
  - Expected PASS.

### Task 5: Implement sequential executor and run service

**Files:**
- Create: `src/content_pipeline/application/pipeline/executor.py`, `service.py`
- Test: `tests/unit/test_executor.py`

**Interfaces:**
- `PipelineExecutor.run(run_id: str, start_step_id: str | None = None) -> None`.
- `PipelineService.create_run(brief: str, config_overrides: Mapping[str, object]) -> RunSummary` persists a run and returns before execution.
- `PipelineService.create_step_test(step_id: str, input_override: object | None, source_run_id: str | None, config_override: Mapping[str, object]) -> RunSummary` persists a test run and returns before execution.
- `PipelineService.execute(run_id: str, start_step_id: str | None = None) -> RunSummary` executes a prepared run; Task 6's app-scoped coordinator schedules this method.
- `PipelineService.prepare_resume(run_id: str) -> str` validates and returns the first failed step ID; `resume(run_id)` remains a direct execute convenience.
- `PipelineService.mark_stale_runs_interrupted() -> int`.

- [ ] **Step 1: Write executor tests**
  - Assert exact sequential order and persistence after each success, including artifact metadata registration.
  - Assert a failed step stops later steps, preserves earlier output, records a typed error, and can be retried from the failed step as a new attempt.
  - Assert two distinct runs may progress concurrently, while a concurrent second execution of the same run is rejected.
  - Assert input override is isolated to the requested step and does not mutate the stored source-run snapshot.
  - Assert the `generate_image_prompts` → `generate_image` mapping uses the first prompt and fixed image size/count.
  - Assert stale `running` runs are marked `interrupted` at startup and no step is automatically replayed.
- [ ] **Step 2: Run tests and verify failure**
  - Run `uv run pytest tests/unit/test_executor.py -q`; expected failure before executor/service exists.
- [ ] **Step 3: Implement sequential execution**
  - Resolve step inputs from persisted upstream output unless an explicit override is supplied.
  - For `generate_image`, resolve `prompts[0]` from the preceding output into `GenerateImageInput` with fixed `size="1024x1024"` and `n=1`; explicit step-test overrides use the same typed model.
  - Mark later steps `skipped` when a step fails; persist `running` before execution and terminal state after execution.
  - After a successful image step, persist its artifact reference with `ArtifactRepository`; keep filesystem writing synchronous and database recording in the async application layer.
  - Keep run preparation separate from execution: API callers receive a persisted `run_id`, then the app-scoped Task 6 coordinator schedules `PipelineService.execute`; validate resume with `prepare_resume` before scheduling.
  - Use a per-run lock only; separate runs remain independent.
  - Catch known adapter/validation errors for typed run records; record unexpected failures as `internal_error` without returning exception details to the API.
  - At app startup, mark records left `running` as `interrupted`; never auto-resume paid model calls.
- [ ] **Step 4: Run focused tests**
  - Expected PASS.

### Task 6: Expose FastAPI studio and artifact APIs

**Files:**
- Create: `src/content_pipeline/api/studio.py`, `src/content_pipeline/api/artifacts.py`, `src/content_pipeline/api/dependencies.py`
- Modify: `src/content_pipeline/main.py`, `src/content_pipeline/settings.py`
- Test: `tests/integration/test_studio_api.py`

**Interfaces:**
- Routes exactly match the API contract in this plan.
- Dependency wiring provides one registry, one database engine/session factory, one artifact store, and one service per app instance.

- [ ] **Step 1: Write API tests**
  - `GET /studio/pipeline` returns five ordered steps and no secrets.
  - `GET/PUT /studio/pipeline/config` round-trip editable per-step config while keeping aliases server-controlled.
  - `POST /studio/runs` returns quickly with a `run_id` and accepts the initial brief.
  - `POST /studio/step-tests` tests a step from either explicit input or persisted upstream output, without changing the source run.
  - For upstream-backed `generate_image` step tests, select `prompts[0]` and build the same fixed image input used by a full run.
  - `GET /studio/runs/{run_id}` returns run kind, ordered progress, and step outputs.
  - Resume validates unknown runs/non-failed runs with 4xx responses; invalid input/config returns 422.
  - Artifact route streams bytes for a known artifact and returns 404 for unknown IDs.
- [ ] **Step 2: Run tests and verify failure**
  - Run `uv run pytest tests/integration/test_studio_api.py -q`; expected failure before routes/wiring exist.
- [ ] **Step 3: Implement routes and app lifecycle**
  - Use FastAPI dependency injection; routes call application services only.
  - After a run is prepared, schedule `PipelineService.execute` on an app-scoped in-process coordinator; retain task references so exceptions are observed and return immediately.
  - Run stale-run reconciliation during startup.
  - Configure explicit CORS for the frontend origin, not wildcard CORS.
- [ ] **Step 4: Run focused API tests**
  - Expected PASS with fake adapters and temporary SQLite/artifact roots.

### Task 7: Build the guided React/TypeScript studio UI

**Files:**
- Create: `web/src/api/client.ts`, `web/src/api/types.ts`, `web/src/features/studio/StudioPage.tsx`, `StepList.tsx`, `StepPanel.tsx`, `RunSummary.tsx`, `stepSchema.ts`, `web/src/features/studio/studio.test.tsx`
- Modify: `web/src/App.tsx`, `web/src/styles.css`, `web/package.json`

**Interfaces:**
- `StudioApi.getPipeline()`, `getConfig()`, `saveConfig(config)`, `createRun(request)`, `getRun(runId)`, `createStepTest(request)`, `resume(runId)`, `artifactUrl(id)`.
- UI state has `pipeline`, `config`, `run`, `selectedStepId`, `formValues`, `loading`, and `error`.

- [ ] **Step 1: Write UI tests**
  - Render backend-provided steps in order; do not hard-code a second order in the UI.
  - Render `text`, `textarea`, `number`, and `select` controls from returned `StepField` descriptors.
  - Load/save per-step config; submit a brief and show returned run ID/status.
  - Run one step using explicit input or upstream output; poll while running and render each step status/output/error.
  - Disable duplicate run/step actions while pending; show retry only for a failed run.
  - Render artifacts as same-origin API URLs; never render credentials or raw filesystem paths.
- [ ] **Step 2: Run UI tests and verify failure**
  - Run `cd web && npm test -- --run`; expected failure for new studio assertions.
- [ ] **Step 3: Implement API client and stepper UI**
  - Use plain `fetch` with typed response decoding; do not add a schema-form dependency because the initial schema surface is small and fixed.
  - Poll `GET /studio/runs/{run_id}` at 1 second while status is `queued`/`running`; stop on terminal state and clean up the timer.
  - Provide accessible labels, keyboard operation, visible focus, status text, and error text; no generic emoji/raw placeholder icons.
- [ ] **Step 4: Run UI checks**
  - Run `cd web && npm test -- --run && npm run typecheck && npm run build`; expected PASS.

### Task 8: Integrate, document, and verify the complete studio

**Files:**
- Create: `tests/support/studio_preview.py`
- Modify: `README.md`, `docs/00-overview.md`, `docs/01-goals-and-scope.md`, `docs/02-system-architecture.md`, `docs/03-workflow-and-data-contracts.md`, `docs/04-decisions-and-open-questions.md`

**Interfaces:**
- Produces documented local commands for backend tests/lint/type-check, frontend tests/build, database migration, and running the two local services.

- [ ] **Step 1: Add a test-only browser preview app**
  - Compose the real FastAPI routes with deterministic in-memory text/image adapters and a tiny valid image fixture; keep this under `tests/support/`, never expose it in production settings/routes.
- [ ] **Step 2: Update docs from implemented behavior**
  - Document exact routes, fixed step order, run state semantics, SQLite/artifact locations, polling, restart limitation, and developer step-registration path.
  - Remove statements claiming the frontend/database/executor are absent; retain open questions not implemented.
- [ ] **Step 3: Run backend quality checks**
  - Run `uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy src`.
  - Expected: all pass with no formatting, lint, or type errors.
- [ ] **Step 4: Run frontend quality checks**
  - Run `cd web && npm test -- --run && npm run typecheck && npm run build`.
  - Expected: all tests pass and Vite produces a production build.
- [ ] **Step 5: Run browser smoke check**
  - Start FastAPI with `tests.support.studio_preview:app` and Vite using documented commands; open the studio, submit a brief, test one step, run a full pipeline, inspect a failed-step state, and load an artifact preview.
  - Expected: no console errors, no secret values in network responses, and the UI matches API state.
- [ ] **Step 6: Run explicit live-model smoke test**
  - With the local LiteLLM Proxy and environment credentials configured, run one text step and one image step through the studio path; do not make this part of default CI.
  - Expected: successful model-backed output and a locally served image artifact, or a concrete provider error on the owning step.

- **Spec coverage:** fixed stepper, registry, developer extension, FastAPI boundary, React/TypeScript UI, SQLite, local artifacts, sequential execution, independent step tests, full runs, persistence, error stop, retry, restart status, and secret separation are covered by Tasks 1–8.
- **Step clarity:** each task defines exact files, interfaces, tests, commands, and expected outcomes; no task leaves an unowned core behavior as “handle appropriately.”
- **Type consistency:** registry definitions feed the executor; repositories feed the service; service routes feed the typed frontend client. Artifact references are the only image result crossing persistence/API boundaries.
- **Review Focus:** invalid model output → Tasks 3/5; partial failure/retry → Task 5; artifact safety → Tasks 4/6; run concurrency → Task 5; secret boundary → Tasks 6/7.
- **Proportion:** eight tasks cover backend foundation, domain, adapters, persistence, execution, API, UI, and verification without adding auth, queue, arbitrary graph execution, QA/export, or production deployment.
- **Known implementation choice:** frontend uses Vite + React + TypeScript + Vitest and plain `StepField`-driven controls; React Flow and a general JSON-schema form package are intentionally excluded for the fixed pipeline.
