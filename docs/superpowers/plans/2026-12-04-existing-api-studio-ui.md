# Existing API Studio UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans skill to implement this plan task-by-task.

**Goal:** Deliver a reviewable Vietnamese Studio UI prototype from the existing `web/` app through the current FastAPI Docker service and the existing published port `9910`. After the user approves the UI, continue the API-backed workflows in Tasks 1–5.

**Architecture:** Build React/TypeScript/Vite assets in a Node Docker build stage, copy them into the existing FastAPI image, and serve `/` plus frontend assets from that app after its API routes are registered. No public web container or second host port; LiteLLM remains internal. Stage 1 is a clearly labeled static preview and makes no API/provider calls. The later API UI uses same-origin `fetch`.

**Tech Stack:** React, TypeScript, Vite, Vitest, jsdom, React Testing Library, npm; existing FastAPI backend and Docker Compose service.

**Spec:** `docs/superpowers/specs/2026-12-04-existing-api-studio-ui-design.md`

## Global Constraints

- Browser calls FastAPI only once API workflows are implemented; never call LiteLLM/provider directly or bundle `XAH_API_KEY`/`LITELLM_PROXY_API_KEY`.
- Keep API payloads/status/error behavior exactly as implemented; no backend endpoint, schema, migration, or persistence changes. Serving static assets from the existing FastAPI app is in scope.
- Build frontend assets into the existing `api` image; retain one published host port `9910`, with no new web service or port. LiteLLM remains internal.
- Register `/` and frontend asset routes after API routers; only serve the prototype for UI paths, preserving `/docs`, `/openapi.json`, `/health`, and `/studio` behavior.
- Stage 1 delivers the static sample for user review only; it must be visibly labeled as preview and must not simulate API-backed success.
- After UI approval, `POST /studio/runs` supports `automatic` (default) and `manual`; only manual runs use `/steps/next`; automatic runs do not pause for review.
- Conversation run creation requires `client_request_id`; conversation image request requires multipart upload, prompt, mode, and request ID.
- Never automatically call `/health/llm/check` or issue provider-backed requests on page load.
- Do not show step configuration controls for empty config metadata or image customization fields absent from API contracts.
- No auth/multi-user security claim; no Docker volume-destructive commands or live paid provider calls during verification.

## Review Focus

- Duplicate chat/run/image submission: keep request IDs stable for retries of identical payloads and generate fresh IDs for new actions; test idempotent retry semantics in API client and UI.
- Automatic vs manual run lifecycle: only manual `ready` runs can advance; automatic `queued/running` runs poll and never show approval controls.
- Multipart image upload: accept only UI-supported image files, enforce 10 MiB client-side as usability feedback while treating server validation as authoritative; render 413/422/501/503/502 errors.
- Run/image artifact URLs: route run artifacts and standalone image-edit artifacts through their distinct endpoints; test correct URL mapping.
- History relationship integrity: display conversation events as linked by event API and legacy runs separately; never infer associations by timestamp.

---

## File Structure

- `web/package.json`, lockfile, TS configs, `vite.config.ts`, `index.html`: frontend toolchain, scripts, dev proxy.
- `web/src/main.tsx`, `App.tsx`, `styles.css`: app entry, composition, responsive theme/layout.
- `web/src/api/types.ts`, `client.ts`: API wire types and typed route methods; no UI-specific business state.
- `web/src/features/studio/StudioPage.tsx`, `Sidebar.tsx`, `ConversationWorkspace.tsx`, `RunPanel.tsx`, `ImageComposer.tsx`: workspace shell and focused feature surfaces.
- `web/src/features/studio/useStudio.ts`: orchestration of selected conversation, events, history, polling, and pending/error state.
- `web/src/features/studio/studio.test.tsx`, `web/src/api/client.test.ts`: behavior-level coverage with mocked fetch; no provider requests.

### Stage 1: Package the current static prototype into the existing Docker API service

**Gate:** This stage ends with the current prototype visible at `http://localhost:9910/` and existing API/Swagger routes still working. Stop here for the user's visual review; Tasks 1–5 are the follow-on API integration and must not be started until that review.

**Files:**
- Modify: `Dockerfile`, `src/content_pipeline/main.py`, `tests/integration/` (focused static serving test), `README.md`, `docs/02-system-architecture.md`
- Modify only if needed: `web/src/App.tsx`, `web/src/styles.css`
- Keep: `compose.yaml` with only the existing `api` and internal `litellm` services and the existing `9910` host port.

**Interfaces:**
- Docker builds `web/` with a pinned Node image and copies `web/dist` into the existing Python runtime image.
- `create_app` serves the built `index.html` at `/` and the build's static assets under `/assets`; add these routes after API routers. If assets are not built, the backend remains usable without the UI.
- The prototype clearly says it is a preview and has no API connected. No provider-backed call occurs on page load or through prototype controls.

- [x] **Step 1: Add failing static-serving integration tests**
  Verify `/` returns the built preview HTML, a built asset is served, `/docs`, `/openapi.json`, `/health`, and a representative `/studio` route remain API responses, and a missing route does not return the frontend index.
- [x] **Step 2: Run focused backend test to verify failure**
  Run the new static-serving test module with the repository's `uv run pytest` command.
  Expected: FAIL because the FastAPI app does not yet serve frontend assets.
- [x] **Step 3: Implement FastAPI static serving and Docker build stage**
  Add optional static serving when `web/dist/index.html` exists; expose only `/` and `/assets`, registered after API routers. Add a Node build stage and copy its output into the current API runtime image. Keep Compose's sole public application port unchanged.
- [x] **Step 4: Update run instructions and architecture**
  Document that `docker compose up --build -d` serves the prototype at `http://localhost:9910/` while Swagger stays at `/docs`; production Compose has no separate frontend service or port.
- [x] **Step 5: Verify frontend, backend, Docker and browser**
  Run frontend build, focused backend static-serving/API route tests and relevant checks; build the API Docker image. Confirm Compose still maps `9910:8000`. If `9910` is occupied, test the built image on another port unless the user explicitly authorizes replacing the active service; Stage 6 records the authorized deployment.

**Active stack deployment:** The user authorized rebuilding the existing API and removing only `wiseai-web-1`. Preflight found no queued/running jobs; `wiseai-api-1` and `wiseai-web-1` belong to this Compose project; the API volume remains mounted, while the web container has no mounts.

- [x] **Step 6: Apply the image to the active Compose stack**
  Run `docker compose up --build -d --no-deps api`, then verify the new UI/API routes on port `9910`. Stop and remove only `wiseai-web-1` after verification; do not run `down`, volume deletion, or `--remove-orphans`.

### Stage 2: Implement the API-backed Studio after prototype review

The following Tasks 1–5 are gated on user review of Stage 1's UI. Their existing test-first steps and API-contract constraints remain applicable; keep frontend code in the same `web/` app and Docker API image.

### Task 1: Scaffold the frontend and API client

**Files:**
- Create: `web/package.json`, `web/package-lock.json`, `web/tsconfig.json`, `web/tsconfig.node.json`, `web/vite.config.ts`, `web/index.html`, `web/src/main.tsx`, `web/src/App.tsx`, `web/src/styles.css`, `web/src/vite-env.d.ts`
- Create: `web/src/api/types.ts`, `web/src/api/client.ts`, `web/src/api/client.test.ts`

**Interfaces:**
- `StudioApi` methods: `listConversations(limit, offset)`, `createConversation()`, `listEvents(conversationId, afterId, limit)`, `listMessages(conversationId)`, `sendMessage(conversationId, content, requestId)`, `createConversationRun(conversationId, request)`, `createRun(request)`, `listRuns(limit, offset)`, `getRun(runId)`, `advanceManualStep(runId, expectedStepId, approvedOutput?)`, `resumeRun(runId)`, `retryImageVariant(runId, variantId, platform?)`, `createConversationImage(conversationId, file, prompt, mode, requestId)`, `createImageEdit(file, prompt, mode)`, `getPlatforms()`, `getPipeline()`, `getArtifactUrl(artifactId, kind)`.
- Request/response types mirror Pydantic route schemas and response dicts from `api/studio.py`, `api/conversations.py`, and `api/image_edits.py`.

- [ ] **Step 1: Add failing API client tests**
  Assert route/method/body for `POST /studio/runs` (`execution_mode` and exactly one of `platforms`/`content_options`), conversation run (`client_request_id`), chat, manual advance payload `{expected_step_id}`, image multipart fields, image-edit multipart fields, and distinct artifact URL route kinds. Assert non-2xx responses expose status and safe API detail without treating them as success.
- [ ] **Step 2: Run API client tests and verify failure**
  Run: `cd web && npm test -- --run src/api/client.test.ts`
  Expected: test command is initially unavailable or tests fail because scaffold/client is absent.
- [ ] **Step 3: Scaffold React/TypeScript/Vite**
  Configure `npm run dev`, `npm run test`, `npm run typecheck`, `npm run lint`, `npm run build`; proxy API paths to `http://127.0.0.1:8000` in Vite. Use current compatible dependency releases; commit lockfile.
- [ ] **Step 4: Implement typed API client**
  Implement one shared JSON request helper and separate `FormData` helper; do not set multipart `Content-Type` manually. Generate request IDs at action creation and retain them only for a retry of identical content. Never include API secrets in Vite env.
- [ ] **Step 5: Run focused client checks**
  Run: `cd web && npm test -- --run src/api/client.test.ts && npm run typecheck`
  Expected: PASS.

### Task 2: Implement conversation navigation and chat workspace

**Files:**
- Create: `web/src/features/studio/StudioPage.tsx`, `Sidebar.tsx`, `ConversationWorkspace.tsx`, `useStudio.ts`, `studio.test.tsx`
- Modify: `web/src/App.tsx`, `web/src/styles.css`

**Interfaces:**
- `StudioPage` loads conversations and run history; `useStudio` exposes selected conversation, event feed, messages, loading/error state and actions backed by `StudioApi`.
- `Sidebar` selects or creates conversations and opens independent run history entries.
- `ConversationWorkspace` displays messages and conversation events; send action calls `sendMessage` only after explicit submit.

- [ ] **Step 1: Write failing conversation tests**
  Test conversation list/create/select, message history and event feed loading, chat submit and pending/error rendering, empty state, and that load/render does not send chat or invoke LLM health-check. Test event pagination uses `next_after_id` rather than timestamp inference.
- [ ] **Step 2: Run focused UI test to verify failure**
  Run: `cd web && npm test -- --run src/features/studio/studio.test.tsx`
  Expected: FAIL because feature UI is not implemented.
- [ ] **Step 3: Implement conversation state and UI**
  Load conversations, messages and event pages via API. Keep selected conversation stable across re-renders; prevent duplicate submit while request is pending. Use fresh IDs for new user actions and same ID only for identical retry.
- [ ] **Step 4: Run conversation UI tests and typecheck**
  Run: `cd web && npm test -- --run src/features/studio/studio.test.tsx && npm run typecheck`
  Expected: PASS.

### Task 3: Implement run creation, history, lifecycle and result details

**Files:**
- Modify: `web/src/features/studio/StudioPage.tsx`, `ConversationWorkspace.tsx`, `useStudio.ts`, `studio.test.tsx`
- Create: `web/src/features/studio/RunPanel.tsx`

**Interfaces:**
- `RunPanel` receives `runId` and `StudioApi`; renders `RunDetailResponse` status, step attempts, output/error and artifacts.
- Run creation form supports `brief`, platform selection from `getPlatforms`, and mode `automatic`/`manual`; conversation creation includes required request ID. Form does not offer independent format/target characters/image dimension fields.

- [ ] **Step 1: Write failing run lifecycle tests**
  Test independent and conversation run request shapes; automatic run polling at queued/running then stopping at terminal status; manual `ready` run shows next-step action using first eligible step ID; automatic run never shows advance; failed run shows resume only when available; failed image variant exposes retry with platform; legacy run detail opens without assigning it to a conversation.
- [ ] **Step 2: Run focused test to verify failure**
  Run: `cd web && npm test -- --run src/features/studio/studio.test.tsx`
  Expected: FAIL for run controls/detail.
- [ ] **Step 3: Implement run forms and status panel**
  Populate selectable platforms and profiles from API. Validate one of platforms/content_options client-side to match backend contract. Poll only queued/running, clean up timer on terminal state/unmount/selection change. Keep resume and retry calls gated by returned run state and render returned detail after mutation.
- [ ] **Step 4: Run run-flow tests and typecheck**
  Run: `cd web && npm test -- --run src/features/studio/studio.test.tsx && npm run typecheck`
  Expected: PASS.

### Task 4: Implement image request/edit and artifact access

**Files:**
- Create: `web/src/features/studio/ImageComposer.tsx`
- Modify: `web/src/features/studio/ConversationWorkspace.tsx`, `RunPanel.tsx`, `studio.test.tsx`

**Interfaces:**
- Conversation image composer submits multipart `image`, `prompt`, `mode`, `client_request_id` to the selected conversation.
- Standalone image edit submits multipart `image`, `prompt`, `mode`; it is explicitly user-triggered and displays the route's provider-unavailable/error response.
- Artifact rendering chooses `/studio/artifacts/{id}` for run artifacts and `/studio/image-edits/{id}` for image-edit artifacts.

- [ ] **Step 1: Write failing image UI tests**
  Test required file/prompt/mode and request ID, client feedback for >10 MiB, rendering server 413/422/501/503/502, successful image request event, and correct artifact route by kind. Assert no image endpoint call before user submission.
- [ ] **Step 2: Run focused UI test to verify failure**
  Run: `cd web && npm test -- --run src/features/studio/studio.test.tsx`
  Expected: FAIL because image UI is absent.
- [ ] **Step 3: Implement multipart image actions and artifact links**
  Keep server-side validation authoritative; accept only PNG/JPEG/WEBP and show upload size constraint. Do not claim provider support until the request succeeds. Render the image response based on its artifact identifiers/status.
- [ ] **Step 4: Run image UI tests and typecheck**
  Run: `cd web && npm test -- --run src/features/studio/studio.test.tsx && npm run typecheck`
  Expected: PASS.

### Task 5: Responsive, accessible UI and final verification

**Files:**
- Modify: `web/src/styles.css`, `web/src/features/studio/Sidebar.tsx`, `ConversationWorkspace.tsx`, `RunPanel.tsx`, `ImageComposer.tsx`, tests as needed.
- Modify: `README.md`, `docs/02-system-architecture.md`

**Interfaces:**
- Desktop workspace exposes history, active conversation and run details; narrow layouts make history/details keyboard-operable drawer/overlays.
- README documents frontend dev/build commands and the required local API proxy target; architecture doc reflects the added `web/` frontend and existing API boundary.

- [ ] **Step 1: Add accessibility and responsive behavior tests**
  Assert controls have accessible names, pending state disables duplicate actions, drawers close with Escape and return focus, and narrow viewport does not hide composer/actions.
- [ ] **Step 2: Implement responsive layout and keyboard behavior**
  Use semantic controls, visible focus, reduced-motion-safe transitions, and mobile layout. No generic emoji icons; labels remain present with decorative icons hidden from assistive technology.
- [ ] **Step 3: Update operational docs**
  Document frontend install/dev/test/build commands and backend prerequisite; do not claim Compose serves the UI unless implementation actually wires that behavior.
- [ ] **Step 4: Run frontend verification**
  Run: `cd web && npm test -- --run && npm run typecheck && npm run lint && npm run build`
  Expected: all checks PASS.
- [ ] **Step 5: Verify real browser surface without paid providers**
  Start the API with `tests.support.studio_preview:app` and Vite dev server using its documented deterministic adapters; confirm desktop/mobile layout, chat/run state using safe preview fixture paths only, keyboard drawer behavior, no console errors, and no calls to `/health/llm/check` or paid provider endpoints.

## Self-review

- Spec coverage: frontend toolchain/API client (Task 1); conversation history/chat/event relationships (Task 2); run request modes, polling/manual advance/resume/retry, results and history (Task 3); upload image request/edit and artifact route distinction (Task 4); responsive/a11y/docs/browser verification (Task 5).
- API contract edge cases are pinned by Tasks 1, 3 and 4; Stage 1 changes only static asset serving, not API routes or payloads.
- The five review risks each have explicit tests in their owning task.
- Spec-to-plan scope is one frontend subsystem plus its focused docs; no independent backend project is included.
