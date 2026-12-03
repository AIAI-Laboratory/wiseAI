# Personal Content Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task in the current session, then run a fresh whole-branch review.

**Goal:** Give one operator a history-centered web studio that generates Facebook/Instagram post variants and individually configured images through manually approved pipeline steps.

**Architecture:** Extend the FastAPI modular monolith with a manual execution mode that persists each step result in the existing run JSON records; keep automatic runs backward-compatible. Add typed channel/image configuration, a structured social-copy step, prompt-per-image generation, and per-image artifact/retry state. Extend the existing React history workspace with a setup form, progress/review controls, and result gallery, reusing the WiseAI API and existing run/history components.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy/SQLite, Pillow; React 19, TypeScript, Vite, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-02-personal-content-workflow-design.md`

## Global Constraints

- The primary surface is the web workspace; no TUI/CLI replacement.
- A run can generate Facebook and Instagram variants together.
- Every pipeline step waits for an explicit operator action before the next step starts.
- Five image variants are the default; users can change the count and configure each image separately.
- Target length is an editable character-count goal, not a claim about a platform's official limit.
- Preserve the fixed backend pipeline order; do not add a user-defined workflow canvas.
- Reuse existing SQLite JSON run snapshots, step states, and artifact storage; do not add dependencies or expose provider credentials.
- Keep existing automatic-run and isolated step-test behavior available for compatibility and diagnostics.

## Review Focus

- Duplicate/concurrent advance requests must not call the provider twice: cover with `test_manual_advance_is_atomic` in Task 2.
- A stale or out-of-order step ID must return conflict without calling a step: cover with `test_manual_advance_rejects_wrong_step` in Task 2.
- A partial image batch must retain successful artifacts and retry only failed variants: cover with `test_image_batch_preserves_success_and_retries_failed_only` in Task 4.
- Invalid image dimensions, empty layouts, duplicate variant IDs, or duplicate platforms must fail validation before provider calls: cover in Task 1 and Task 4.
- Reloading a conversation/run must restore channel outputs, image-slot states, and the awaiting-review action: cover with frontend and API persistence tests in Tasks 2 and 5.

---

### Task 1: Typed content and image configuration

**Files:**
- Modify: `src/content_pipeline/domain/contracts.py`
- Modify: `src/content_pipeline/api/studio.py`
- Modify: `src/content_pipeline/application/pipeline/service.py`
- Test: `tests/unit/test_step_contracts.py`
- Test: `tests/integration/test_studio_api.py`
- Test: `tests/integration/test_conversations.py`

**Interfaces:**
- Produce `PostTarget(platform, format, target_chars)`, with platforms `facebook|instagram`, formats `feed|carousel`, and `target_chars` in `1..20000`.
- Produce `ImageVariantSpec(variant_id, width, height, layout)`, with unique IDs, width/height in `256..2048`, and a non-empty layout instruction bounded to 500 characters.
- Add `ContentRunOptions(platforms, image_variants)` to run-creation requests; UI supplies five variants by default and may send 1–10.
- Add `execution_mode: automatic|manual`, defaulting to `automatic` for existing callers.

- [ ] Add `test_content_run_options_reject_invalid_channels_image_ids_dimensions_and_lengths` for both platforms, duplicate channels/IDs, invalid ranges, and empty image lists.
- [ ] Add `test_content_run_options_reject_invalid_request_before_schedule` proving invalid options return 422 before coordinator/provider calls.
- [ ] Add `test_run_detail_restores_safe_content_options` proving validated settings survive creation and are returned without exposing pipeline config or secrets.
- [ ] Implement strict request models; pass validated options through the pipeline service, persist them in the existing JSON snapshot, and expose only a safe projection in run details.
- [ ] Run `uv run pytest tests/unit/test_step_contracts.py tests/integration/test_studio_api.py tests/integration/test_conversations.py -q` and confirm existing automatic-run requests still pass.

### Task 2: Persisted manual step progression

**Files:**
- Modify: `src/content_pipeline/application/pipeline/service.py`
- Modify: `src/content_pipeline/application/pipeline/executor.py`
- Modify: `src/content_pipeline/infrastructure/persistence/repositories.py`
- Modify: `src/content_pipeline/api/studio.py`
- Test: `tests/unit/test_executor.py`
- Test: `tests/integration/test_studio_api.py`
- Test: `tests/integration/test_persistence.py`
- Test: `tests/integration/test_conversations.py`

**Interfaces:**
- Add `PipelineService.create_manual_run(brief, options, config_overrides) -> RunSummary`; it stores a ready run without scheduling model work.
- Add `PipelineService.advance_manual_run(run_id, expected_step_id, approved_output=None) -> RunSummary`; it atomically claims the run, validates the next registered step, executes only that step, persists output, then pauses as `awaiting_review` or finishes as `succeeded`.
- Add `POST /studio/runs/{run_id}/steps/next` accepting `expected_step_id` and optional `approved_output`; reject stale, duplicate, out-of-order, or non-manual calls with 409.
- Preserve automatic `create_run` and failed-run resume semantics; manual resume retries the failed step and pauses again.

- [ ] Add `test_manual_advance_is_atomic`, `test_manual_advance_rejects_wrong_step`, and one-step/edited-output tests; verify rejected requests call no provider.
- [ ] Add `test_manual_run_survives_database_reopen` proving `ready`/`awaiting_review` state and step outputs remain available after reopening SQLite.
- [ ] Implement atomic run-state claiming in `RunRepository`; use existing JSON snapshots/state, with no migration unless a test proves a new column is required.
- [ ] Implement one-step execution and manual-mode pause/retry behavior without changing automatic runs.
- [ ] Add the endpoint and safe response statuses; never expose config snapshots or provider secrets.
- [ ] Run `uv run pytest tests/unit/test_executor.py tests/integration/test_studio_api.py tests/integration/test_persistence.py tests/integration/test_conversations.py -q`.

### Task 3: Channel-specific post copy and image prompts

**Files:**
- Modify: `src/content_pipeline/domain/contracts.py`
- Modify: `src/content_pipeline/application/steps/definitions.py`
- Modify: `src/content_pipeline/application/steps/implementations.py`
- Modify: `src/content_pipeline/application/pipeline/executor.py`
- Modify: `src/content_pipeline/application/pipeline/inputs.py`
- Modify: `src/content_pipeline/application/pipeline/service.py`
- Test: `tests/unit/test_step_contracts.py`
- Test: `tests/unit/test_step_implementations.py`
- Test: `tests/unit/test_executor.py`
- Test: `tests/unit/test_step_registry.py`
- Test: `tests/integration/test_studio_api.py`
- Test: `tests/integration/test_migrations.py`

**Interfaces:**
- Add `PlatformPost(platform, format, target_chars, text)` and `GeneratePostsOutput(posts)`; one output per selected platform.
- Add a registered `generate_posts` step after brief optimization, using the existing `content-text` client and requesting distinct channel variants in one structured response.
- Change image prompt output to associate exactly one editable prompt with each `variant_id`; carry the optimized brief and selected post outputs into prompt generation through typed upstream data.

- [x] Add failing structured-output tests for both platform variants, missing/duplicate platform outputs, and one prompt per image variant.
- [x] Add failing executor tests proving the new step order and saved output feed the next step.
- [x] Implement Pydantic output validation and provider prompts that include each channel's requested format and target character count.
- [x] Keep the target as a goal; expose actual character count without truncating model output.
- [x] Resolve source-backed prompt step tests from optimized brief, generated posts, and configured image variants.
- [x] Run `uv run pytest tests/unit/test_step_contracts.py tests/unit/test_step_implementations.py tests/unit/test_executor.py tests/unit/test_step_registry.py tests/integration/test_migrations.py tests/integration/test_studio_api.py -q`.

### Task 4: Per-image generation, artifacts, and retry

**Files:**
- Modify: `src/content_pipeline/domain/contracts.py`
- Modify: `src/content_pipeline/application/steps/definitions.py`
- Modify: `src/content_pipeline/application/steps/implementations.py`
- Modify: `src/content_pipeline/application/pipeline/executor.py`
- Modify: `src/content_pipeline/api/studio.py`
- Modify: `src/content_pipeline/adapters/images/client.py` only if the existing size-fit contract needs a correction
- Test: `tests/unit/test_image_client.py`
- Test: `tests/unit/test_step_implementations.py`
- Test: `tests/unit/test_executor.py`
- Test: `tests/integration/test_studio_api.py`

**Interfaces:**
- Produce per-variant output records containing `variant_id`, requested dimensions/layout, status, prompt, artifact reference, and safe error.
- Add `POST /studio/runs/{run_id}/image-variants/{variant_id}/retry`; retry only a failed slot and preserve successful slots.
- Serialize every artifact in a step output; do not assume a single `output.artifact`.

- [x] Add `test_image_batch_preserves_success_and_retries_failed_only`, `test_image_client_outputs_requested_dimensions`, and tests for per-slot status and multiple artifact references.
- [x] Verify the current `content-image` provider's accepted size values before wiring presets; if it cannot generate a requested size, use its supported source size and the existing Pillow fit path to create the exact output canvas, and report any crop clearly.
- [x] Preserve completed slots on failure and return provider errors as safe per-slot messages.
- [x] Implement retry validation so successful/unknown slots cannot be regenerated through the failure-only action.
- [x] Run `uv run pytest tests/unit/test_image_client.py tests/unit/test_step_implementations.py tests/unit/test_executor.py tests/integration/test_studio_api.py -q`.

### Task 5: History-centered workspace and review UI

**Files:**
- Create: `web/src/features/studio/ContentRunSetup.tsx`
- Create: `web/src/features/studio/ImageVariantEditor.tsx`
- Create: `web/src/features/studio/ManualStepProgress.tsx`
- Modify: `web/src/api/types.ts`
- Modify: `web/src/api/client.ts`
- Modify: `web/src/features/studio/ConversationWorkspace.tsx`
- Modify: `web/src/features/studio/RunSummary.tsx`
- Modify: `web/src/features/studio/StudioPage.tsx`
- Modify: `web/src/features/studio/conversation.css`
- Test: `web/src/features/studio/ConversationWorkspace.test.tsx`
- Test: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- `ContentRunSetup` owns brief, channel/format/length fields, and a default-five image-slot list; it emits the validated API request without calling providers.
- `ImageVariantEditor` edits one slot's layout and dimensions and shows its generated prompt/result state.
- `ManualStepProgress` renders backend order/status and invokes `advanceManualRun(runId, expectedStepId, approvedOutput)`; it never infers completion from local state.
- `RunSummary` renders separate Facebook/Instagram outputs, actual character counts, all image slots, artifact downloads, errors, and failed-slot retry.

- [ ] Add RTL tests for default five slots, per-channel settings, manual-step gating, edited-output submission, history restoration, and one-slot-only retry.
- [ ] Add typed API client methods and response parsing for manual advancement and image-slot retry.
- [ ] Wire the setup form into the existing conversation history flow; retain current history selection and idempotency behavior.
- [ ] Wire step review into the existing run details surface and render per-platform/per-image results from persisted API data.
- [ ] Keep existing diagnostic step-test/configuration controls available in details, not as the primary creation path.
- [ ] Run `cd web && rtk npm test -- --run src/features/studio/ConversationWorkspace.test.tsx src/features/studio/studio.test.tsx`.

### Task 6: End-to-end acceptance and visual verification

**Files:**
- Modify: `tests/integration/test_conversations.py` only for the integrated conversation-to-manual-run contract
- Modify: frontend tests from Task 5 only for any integration assertions

**Interfaces:**
- No new production interfaces; verify the contracts established in Tasks 1–5.

- [ ] Add `test_conversation_manual_run_end_to_end`: create a conversation run, advance one step at a time, read both channel outputs, generate five variants, retry one failed image, and reload the final run from history.
- [ ] Run `uv run pytest tests/unit/test_step_contracts.py tests/unit/test_executor.py tests/unit/test_step_implementations.py tests/unit/test_image_client.py tests/integration/test_studio_api.py tests/integration/test_persistence.py tests/integration/test_conversations.py -q`.
- [ ] Run `cd web && rtk npm test -- --run src/features/studio/ConversationWorkspace.test.tsx src/features/studio/studio.test.tsx && rtk npm run build && rtk npm run lint`.
- [ ] Inspect the actual web surface at desktop and mobile sizes; exercise history open/reopen, each manual step, waiting/error states, per-image retry, keyboard focus, and clipping.
- [ ] Confirm no request reaches a model until the matching step action is submitted; record provider availability separately from deterministic test results.
