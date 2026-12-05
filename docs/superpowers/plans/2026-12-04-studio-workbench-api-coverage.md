# Studio Workbench API Coverage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a compact, responsive Studio workbench that uses real backend data, exposes every meaningful Studio API flow, and synchronizes read-only state without losing drafts or triggering provider work in the background.

**Architecture:** Extend the existing same-origin `StudioApi` and `useStudio` state layer; keep server responses authoritative and poll only conversations, runs, selected-conversation events, and active run details. Split the current stacked interface into persistent Conversation, Pipeline, and Image tabs; use explicit actions for mutations and model probes.

**Tech Stack:** React 19, TypeScript, Vite, Vitest, React Testing Library, FastAPI, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-04-live-studio-workbench-design.md`

## Global Constraints

- Do not change API contracts, persistence, migrations, retry semantics, or backend business logic.
- Use same-origin API requests; no provider credentials or direct provider calls in the browser.
- Poll every approximately 2.5 seconds only while visible; stop on hidden; use a single-flight cycle and retain last-good data on errors.
- Do not call mutations or model/provider probes during render, initialization, or polling.
- Keep all drafts and selections when changing workbench tabs.
- `EmptyConfig` is used by all six current steps; do not show a Save button or send an empty PUT. Keep the PUT client method contract-tested, and explain why editing is unavailable.
- Use real server data only; no production mockups or hard-coded platform options.
- Preserve the named `studio-data` volume; do not run `docker compose down -v` or other volume deletion commands.
- Keep current Vietnamese copy, light palette, Be Vietnam Pro, sidebar identity, and no duplicate logo in the header.

## Review Focus

1. A failed background poll must preserve the last-good conversation/run state and draft while showing a stale-sync status. Test in `web/src/features/studio/studio.test.tsx`.
2. Event pagination and overlapping poll ticks must neither miss nor duplicate events. Test cursor progression, deduplication, and single-flight behavior in `web/src/features/studio/studio.test.tsx`.
3. A failed message submit must leave the user's text intact and must not trigger an automatic retry. Test in `web/src/features/studio/studio.test.tsx`.
4. Model diagnostics and step tests can invoke provider work; they must require explicit user submission and never be called by polling. Test both action boundaries in `web/src/features/studio/studio.test.tsx`.
5. Image history pagination and preview links must use the image-edit artifact route, while run artifacts use the run artifact route. Test route selection and pagination in `web/src/api/client.test.ts` and `web/src/features/studio/studio.test.tsx`.

---

### Task 1: Complete the typed API client surface

**Files:**
- Modify: `web/src/api/types.ts`
- Modify: `web/src/api/client.ts`
- Test: `web/src/api/client.test.ts`

**Interfaces:**
- Add types for health (`status`, optional service), LLM proxy/model probes, pipeline config, step-test request, and paginated image-edit history.
- Add `getHealth()`, `getLlmHealth()`, `checkLlmModels(models)`, `getPipelineConfig()`, `savePipelineConfig(steps)`, `createStepTest(request)`, and `listImageEdits(limit, offset)` to `StudioApi`.
- Narrow `createConversationImage(...)` to `Promise<ImageRequestSummary>` so its returned status and artifact IDs are usable without casting.

- [ ] **Step 1: Add failing client contract tests** for exact routes/methods/payloads and query pagination: `GET /health`, `GET /health/llm`, `POST /health/llm/check`, `GET/PUT /studio/pipeline/config`, `POST /studio/step-tests`, and `GET /studio/image-edits?limit=…&offset=…`. Assert that image multipart requests still omit `Content-Type` and conversation-image responses use the specific image summary type.
- [ ] **Step 2: Run the focused test and confirm it fails**: `cd web && rtk vitest run src/api/client.test.ts`.
- [ ] **Step 3: Implement the types and client methods** in the two API files. Preserve current `requestJson` error behavior, encode path segments, and keep probe/mutation calls explicit.
- [ ] **Step 4: Re-run the focused test** with the same command; all client route contracts must pass.

### Task 2: Load real Studio data and synchronize safely

**Files:**
- Modify: `web/src/features/studio/useStudio.ts`
- Test: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- Preserve `useStudio(api: StudioApi): StudioState` and current action names; add state/actions for metadata, pipeline config, health, probe status, list pagination, synchronization freshness, and step tests.
- Add `testStep(request: CreateStepTestRequest): Promise<void>`, `refreshHealth(): Promise<void>`, `checkLlmModels(models): Promise<void>`, and `loadMoreConversations()/loadMoreRuns()`.

- [ ] **Step 1: Add failing integration tests** for initial GET loading, no model-probe POST at startup, event pages fetched through `next_after_id`, duplicate event IDs merged once, load-more offsets, and preserving a message draft/last-good state after request failures.
- [ ] **Step 2: Add fake-timer tests**: a visible tick occurs at 2500 ms, hidden pages stop polling, returning visible refreshes immediately, and a pending sync prevents overlapping cycles. Assert background polling never calls a POST/PUT method.
- [ ] **Step 3: Run the focused test**: `cd web && rtk vitest run src/features/studio/studio.test.tsx`; confirm the new behavior assertions fail before implementation.
- [ ] **Step 4: Implement initial data reads** with independent failure handling for health, proxy health, platform/pipeline metadata, config, conversation page, and run page. Load selected conversation messages and all event pages; maintain per-conversation cursors.
- [ ] **Step 5: Implement a single-flight, visibility-aware 2500 ms read cycle** for first-page conversations/runs, selected conversation events after the last cursor, and selected run details only while status is `queued` or `running`. Merge by IDs, preserve older loaded pages and last-good data, and report sync errors separately from submit errors.
- [ ] **Step 6: Implement user-triggered refresh/probe/test and pagination actions**. Return submit success from `sendMessage` so the composer clears only on success; never retry a mutation automatically.
- [ ] **Step 7: Re-run the focused test** and confirm every initial-read, failure, cursor, visibility, and single-flight assertion passes.

### Task 3: Build the API-backed Pipeline and connection controls

**Files:**
- Create: `web/src/features/studio/PipelineWorkspace.tsx`
- Modify: `web/src/features/studio/ConversationWorkspace.tsx`
- Modify: `web/src/features/studio/Sidebar.tsx`
- Modify: `web/src/features/studio/RunPanel.tsx`
- Test: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- `PipelineWorkspace` consumes `StudioApi` and `StudioState`; it renders run creation, pipeline metadata/config, step testing, run list/detail, and run actions.
- `ConversationWorkspace` owns only conversation messages, timeline, and chat composer.
- `Sidebar` receives real health/proxy status, refresh/probe handlers, pagination state/actions, `onSelectTab`, and run selection callbacks.

- [ ] **Step 1: Add failing tests** for platform choices sourced from `getPlatforms`, pipeline/config details sourced from GET responses, no config-save control with empty schemas, explicit `createStepTest({step_id, source_run_id})`, run selection switching to Pipeline, provider warning/status on model check, and errors shown without losing inputs.
- [ ] **Step 2: Run the focused test** and confirm these assertions fail before UI implementation.
- [ ] **Step 3: Move run creation out of `ConversationWorkspace`** into `PipelineWorkspace`; populate platform and step labels from API metadata and preserve execution-mode/platform/brief drafts.
- [ ] **Step 4: Add a step-test form** that requires a selected step and source run, calls `testStep` only on submit, and states that it can enqueue provider work. Show the new run detail from the returned ID.
- [ ] **Step 5: Render actual health/proxy status in the sidebar** with manual refresh and a model-probe disclosure. Require one or two selected aliases; show that submission contacts the configured provider. Do not trigger the probe on mount or during polling.
- [ ] **Step 6: Make run-history navigation select the Pipeline workspace**, show conversation/run pagination controls, and retain accurate status and error text.
- [ ] **Step 7: Re-run the focused test** and confirm the listed route actions and no-implicit-provider-call assertions pass.

### Task 4: Add real image history and previews

**Files:**
- Modify: `web/src/features/studio/ImageComposer.tsx`
- Modify: `web/src/features/studio/ConversationWorkspace.tsx`
- Modify: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- `ImageComposer` receives an `active` flag and loads `listImageEdits` on first tab activation; keep its file, prompt, mode, and target selection mounted across tab changes.
- Conversation timeline links image result artifacts through `getArtifactUrl(id, 'image-edit')`; run artifacts continue through `getArtifactUrl(id, 'run')`.

- [ ] **Step 1: Add failing tests** for deferred history loading until the Images tab opens, independent-edit pagination, preview/source artifact URLs, explicit choice between independent edits and the selected conversation, conversation result status/artifact links, and no image POST before submit.
- [ ] **Step 2: Run the focused test** and confirm the history/target assertions fail.
- [ ] **Step 3: Implement the explicit image target and history panel** using live paginated API data. Keep independent edit history distinct from conversation image events, render source/result previews with descriptive alt text, and refresh history after successful independent edits.
- [ ] **Step 4: Show conversation image response status and artifact links** from the typed response and refresh that conversation's timeline; retain file/prompt on failure.
- [ ] **Step 5: Re-run the focused test** and verify the correct artifact route and pagination state.

### Task 5: Integrate the compact workbench and verify Docker deployment

**Files:**
- Modify: `web/src/features/studio/StudioPage.tsx`
- Modify: `web/src/features/studio/Sidebar.tsx`
- Modify: `web/src/styles.css`
- Test: `web/src/features/studio/studio.test.tsx`
- Verify: `tests/integration/test_frontend_serving.py`, `Dockerfile`, `compose.yaml`

**Interfaces:**
- Three persistent panels: `Hội thoại`, `Pipeline`, `Hình ảnh`. Tabs use native buttons with tab roles, selected state, roving focus, and Arrow/Home/End selection; inactive panels use `hidden` and remain mounted.
- Sidebar remains the only workspace identity/brand location. The main canvas uses the available width, with readable line lengths for message content.

- [ ] **Step 1: Add failing workbench tests** for initial panel visibility, keyboard tab behavior, retained chat/run/image drafts, responsive navigation state, and absence of a header brand.
- [ ] **Step 2: Run the focused test** and confirm the workbench assertions fail.
- [ ] **Step 3: Integrate persistent tab panels and remove the stacked layout/header brand**; add compact, full-width, responsive CSS without hiding overflow, changing theme, adding decorative motion, or reordering focusable controls.
- [ ] **Step 4: Run frontend tests and build**: `cd web && rtk vitest run src/api/client.test.ts src/features/studio/studio.test.tsx && rtk npm run build`.
- [ ] **Step 5: Verify API static serving**: `rtk pytest tests/integration/test_frontend_serving.py`.
- [ ] **Step 6: Validate Compose and record the existing API container's `/data` volume name** with read-only `docker inspect`. Run `rtk docker compose config --quiet`, then `rtk docker compose up -d --build api`; do not stop/remove containers or delete volumes.
- [ ] **Step 7: Verify deployment**: API health and `/` return HTTP 200 on the existing Compose port, the API container is healthy, and its `/data` volume name is unchanged. Do not call `/health/llm/check` or other provider-backed actions in smoke tests.
- [ ] **Step 8: Open the deployed Docker URL in a browser and inspect the rendered workbench** at 1440, 1024, 768, 390, and 320 CSS px; check no horizontal overflow, console errors, broken preview URLs, keyboard tab navigation, and actual API-loaded empty/error states. Do not submit provider-backed forms.
- [ ] **Step 9: Run the Impeccable detector once** against changed UI files and address only verified findings: `/home/nguyenn/.omp/agent/skills/impeccable/scripts/impeccable detect --json --changed <changed UI files>`.

## Self-review

- API coverage maps each current route to a real UI read or explicit user action. `PUT /studio/pipeline/config` is intentionally not rendered as a Save control while every step schema is empty; its client contract remains tested and the UI explains the backend limitation.
- Existing conversation, run, image, artifact, and health endpoints remain unchanged. No model/provider call is made by initial reads, polling, browser smoke, or Docker health checks.
- Browser smoke targets the actual rebuilt Compose API service, not a separately served local Vite bundle. The current container uses the named `/data` volume; deployment verification compares its name before and after without volume teardown.
- Current local Compose services are already running (`wiseai-api-1` on port 9910 and `wiseai-litellm-1` healthy). Rebuilding only `api` may briefly restart the local API; it must leave `litellm` and `studio-data` intact.
