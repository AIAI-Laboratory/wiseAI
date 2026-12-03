# Platform Fan-out Workflow Implementation Plan

> **For agentic workers:** Implement inline in the current workspace as requested; use test-driven development for every behavior change.

**Goal:** Add configurable, parallel per-platform content generation with hard rendered-length validation, bounded retries, isolated failures and branch-only resume.

**Architecture:** A validated YAML platform catalog provides defaults and profiles. `PipelineService` resolves them with per-run overrides and stores the resolved snapshot in existing run JSON. Shared brief steps remain sequential; post, image-prompt and image steps fan out by platform, persist branch results in step-state JSON, and retry only incomplete branches on resume.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, PyYAML, asyncio, existing SQLAlchemy/SQLite JSON snapshots and LiteLLM adapters.

**Spec:** `docs/superpowers/specs/2026-12-03-platform-fanout-workflow-design.md`

## Global Constraints

- Keep `facebook`, `instagram`, `tiktok`, and `linkedin` profiles; Instagram `max_chars` is 1800.
- Merge `defaults < platform profile < run override`; persist the resolved values in each run snapshot.
- Count caption, CTA, hashtags and separators in final rendered `text`; reject `actual_chars > max_chars`.
- Retry at most 2 provider/validation attempts, wait 3 seconds between attempts, use 60s text and 180s image timeouts.
- Preserve existing run request fields, manual/automatic modes, step-test behavior, artifact storage and image retry endpoint semantics.
- Branch state stays in the existing JSON records unless a test proves that a schema migration is required.
- No UI changes, no provider calls in automated tests, no live LLM probe during implementation.
- Git metadata is absent in this workspace; do not claim branch isolation or create commits.

## Review Focus

- A provider timeout or malformed output for one platform must not cancel another platform; cover in Task 2.
- A text within caption-only bounds but over the limit after hashtags/CTA must fail validation; cover in Task 2.
- Resume after a partial run must not call models for successful platform/step branches; cover in Task 3.
- Changing YAML after run creation must not alter that run's behavior or resume settings; cover in Tasks 1 and 3.
- Legacy request bodies and image variant IDs must remain usable; cover in Tasks 1 and 4.

---

### Task 1: Platform catalog, resolution, and snapshot

**Files:**
- Create: `src/content_pipeline/domain/platforms.py`
- Create: `src/content_pipeline/application/platform_config.py`
- Create: `config/platforms.yaml`
- Create: `prompts/facebook.md`, `prompts/instagram.md`, `prompts/tiktok.md`, `prompts/linkedin.md`
- Modify: `src/content_pipeline/settings.py`, `src/content_pipeline/main.py`, `src/content_pipeline/application/pipeline/service.py`, `src/content_pipeline/api/studio.py`, `pyproject.toml`, `uv.lock`, `Dockerfile`
- Test: `tests/unit/test_platform_config.py`, `tests/unit/test_executor.py`, `tests/integration/test_studio_api.py`

**Interfaces:**
- `PlatformCatalog.load(config_path: Path) -> PlatformCatalog` validates YAML and loads each configured prompt template from the config directory.
- `PlatformConfigService.list_profiles() -> PlatformCatalogResponse` returns safe profile settings, never credentials or raw provider output.
- `PlatformConfigService.resolve(platforms: Sequence[str], overrides: RunPlatformOverrides) -> ResolvedRunConfig` returns immutable, validated platform settings after `defaults < profile < override`.
- `PipelineService.prepare_run_snapshot(...)` stores the resolved run config beside `__input__`, `__execution_mode__`, and existing step config.
- `GET /studio/platforms` returns configured aliases and profiles. `POST /studio/runs` accepts the existing request plus optional concise `platforms` and typed `overrides`; reject conflicting old/new selection fields before scheduling.

- [x] Add tests for loading the four profiles, invalid/unknown platform rejection, deep merge precedence, default Instagram 1800, prompt-template resolution, and absence of credentials from API response.
- [x] Run `uv run pytest tests/unit/test_platform_config.py tests/unit/test_executor.py -q`; confirm expected failures before implementation.
- [x] Implement Pydantic catalog/override models and YAML loader; promote existing PyYAML dev dependency to runtime and update `uv.lock`.
- [x] Add settings injection, profile-list route, snapshot resolution, and Docker copies for YAML/templates.
- [x] Run the same unit tests plus `tests/integration/test_studio_api.py -k 'platform or config or create_run'`; confirm legacy requests still pass.

### Task 2: Per-platform copy fan-out, strict length, and retries

**Files:**
- Modify: `src/content_pipeline/domain/contracts.py`, `src/content_pipeline/application/steps/definitions.py`, `src/content_pipeline/application/steps/implementations.py`
- Test: `tests/unit/test_step_contracts.py`, `tests/unit/test_step_implementations.py`

**Interfaces:**
- Add `PlatformCopyDraft(caption: str, hashtags: list[str], cta: str | None)` as the structured LLM output.
- Preserve `PlatformPost.text` and `actual_chars`; add platform copy metadata without changing existing callers.
- `GeneratePostsOutput` carries ordered successful posts plus per-platform failure records.
- Each platform generation consumes its resolved profile, retries invalid structured output/over-limit output/transient provider failures at most twice, and returns a typed failure instead of throwing away other platform results.

- [x] Add tests proving concurrent platform calls, stable input order, exact profile prompt values, correct final rendering, max-length and hashtag bounds, retry success, retry exhaustion, and one-platform failure isolation.
- [x] Run `uv run pytest tests/unit/test_step_contracts.py tests/unit/test_step_implementations.py -q`; verify new assertions fail first.
- [x] Implement bounded `asyncio` fan-out, typed draft parsing, deterministic `caption + CTA + hashtags` rendering, length/hashtag validation, and bounded backoff/timeout.
- [x] Run the same tests and existing copy-focused integration tests; require green before proceeding.

### Task 3: Platform prompts/images, persisted branch state, and resume

**Files:**
- Modify: `src/content_pipeline/domain/contracts.py`, `src/content_pipeline/domain/runs.py`, `src/content_pipeline/application/steps/implementations.py`, `src/content_pipeline/application/pipeline/executor.py`, `src/content_pipeline/application/pipeline/service.py`, `src/content_pipeline/api/studio.py`
- Test: `tests/unit/test_step_implementations.py`, `tests/unit/test_executor.py`, `tests/integration/test_studio_api.py`

**Interfaces:**
- Extend `StepContext` with `previous_output: object | None`; executor passes the latest attempt output for that step.
- Platform-specific prompt/image outputs identify `(platform, variant_id)` and contain per-branch status, attempts, safe error and artifact references.
- Each fan-out step merges previous successful branch outputs with newly completed branches; only failed or upstream-unblocked branches execute again.
- Partial platform failures mark the step/run failed but do not stop successful branches or later platform work. A resumed run starts at the earliest failed registered step and reuses the original snapshot.
- Extend image variant retry with optional `platform` query selection; legacy variant-only calls continue to work when the variant ID is unambiguous.

- [x] Add tests for image prompt generation per platform, image outputs keyed by platform/variant, preserving successful artifacts, partial failures continuing to later branches, correct overall run status, and resume re-calling only failed/unblocked branches with the original snapshot.
- [x] Run `uv run pytest tests/unit/test_executor.py tests/unit/test_step_implementations.py -q`; verify failures are caused by missing behavior, not setup.
- [x] Implement partial-output persistence and continuation without changing hard-failure behavior of shared normalize/optimize steps.
- [x] Implement branch-aware resume and platform-disambiguated image retry; retain legacy run JSON readability.
- [x] Run the same unit tests plus `tests/integration/test_studio_api.py -k 'resume or image_variant or manual'`.

### Task 4: Request compatibility, endpoint integration, docs, and delivery checks

**Files:**
- Modify: `src/content_pipeline/api/studio.py`, `src/content_pipeline/application/pipeline/service.py`, `README.md`, `docs/03-workflow-and-data-contracts.md`
- Test: `tests/integration/test_studio_api.py`, `tests/integration/test_persistence.py`, `tests/integration/test_conversations.py`

**Interfaces:**
- Preserve existing `content_options` and `config_overrides` request formats; concise `platforms`/`overrides` resolves to the same snapshot form.
- `POST /studio/step-tests` accepts optional `platform` and constructs a single-platform test input from the configured profile.
- Run detail returns safe per-platform copy, prompt, image, attempt and failure information without exposing the private snapshot.

- [x] Add integration tests for concise and legacy request bodies, conflicts/422 before schedule, platform step-test, persisted branch outputs after database reopen, conversation run compatibility, and safe run detail.
- [x] Run `uv run pytest tests/integration/test_studio_api.py tests/integration/test_persistence.py tests/integration/test_conversations.py -q`.
- [x] Document profile fields, precedence, a two-platform request/curl example, per-platform output/errors, resume behavior, and probe/cost implications.
- [x] Run `uv run ruff check` and `uv run ruff format --check` on changed Python; run `uv run mypy src` and report unrelated existing failures separately.
- [x] Run `docker compose config --quiet`, `docker compose up --build -d api`, then smoke-test `/health`, `/health/llm`, `/studio/platforms`, `/studio/pipeline`, `/docs`, and OpenAPI. Do not run a live generation request.
