# Structured Workflow Canvas Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a structured node canvas for sourced research, explicit approval, analysis, platform-specific post generation, and related image generation with immutable versions and downstream stale-state tracking.

**Architecture:** Extend the existing pipeline registry, run-attempt persistence, and application service; do not add a second workflow engine. Add web research and an approval gate, group existing backend steps into user-facing nodes, and expose version/status/approval/regeneration APIs. Render the fixed graph with React and SVG; node dragging changes layout only.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy async, Pydantic, existing LiteLLM/OpenAI-compatible clients, a configured web-search/MCP integration behind an adapter, React/TypeScript/Vite, SVG, pytest, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-05-structured-workflow-canvas-design.md` — Workflow design, version semantics, research, UI, acceptance criteria.

## Global Constraints

- Fixed user-visible order: `Idea → Web research → User approval → Analysis → Post content → Related image`.
- Preserve the six existing responsibilities: `input`; `normalize_brief` plus `optimize_input`; `generate_posts`; `generate_image_prompts` plus `generate_image`.
- Image generation runs after and uses the current post-content version.
- Research sources include title, URL, excerpt, and retrieval timestamp; no uncited fallback.
- No downstream provider call before approval of the latest research version.
- Regeneration appends versions; retain previous results/artifacts and mark downstream nodes stale.
- No arbitrary node/edge editing; dragging changes presentation only.
- Chat streaming/richer chat rendering are out of scope.
- Existing persisted runs and image history remain readable; do not rewrite legacy run rows.
- Tests use fake search/model/image clients; no paid/live provider calls.

## Review Focus

- Research returns no sources or malformed/untrusted URLs; show visible failure and never fabricate source-backed claims. Test adapter validation and no-source output.
- A user approves an older research version after a newer one exists; reject approval and keep downstream locked. Test version mismatch.
- Regenerating upstream while a downstream provider call is active could attach a result to stale input; serialize run advancement and test concurrent requests.
- Regenerated content has partial per-platform failure; retain previous version and existing per-platform failure isolation. Test partial success and inspectable prior output.
- Old runs lack research/approval attempts; read them without migration-time rewriting or treating them as malformed new workflows. Test legacy run serialization.

---

## File Structure

- `src/content_pipeline/domain/workflow.py` (new): visible node IDs, dependency mapping, and response types.
- `src/content_pipeline/domain/contracts.py`: typed search-source and research outputs.
- `src/content_pipeline/adapters/research/__init__.py`, `client.py` (new): selected search/MCP adapter and result normalization.
- `src/content_pipeline/application/steps/definitions.py`, `implementations.py`: add research and approval semantics while retaining existing step implementations.
- `src/content_pipeline/application/pipeline/service.py`, `executor.py`, `inputs.py`: approval gate, node grouping, attempt/version tracking, explicit single-node regeneration, and stale dependency calculation.
- `src/content_pipeline/api/workflows.py` (new): workflow metadata/status, approval, regeneration, and version-inspection routes.
- `src/content_pipeline/main.py`, `settings.py`: wire the selected research adapter and workflow router.
- `web/src/api/types.ts`, `client.ts`: typed workflow contracts and methods.
- `web/src/features/studio/WorkflowCanvas.tsx` (new), `PipelineWorkspace.tsx`, `StudioPage.tsx`, `useStudio.ts`, `web/src/styles.css`: canvas, node detail/version controls, status, and interaction.
- `tests/unit/test_step_contracts.py`, `test_step_registry.py`, `test_step_implementations.py`, `test_executor.py`, `tests/integration/test_studio_api.py`, new `tests/unit/test_research_client.py`, `web/src/api/client.test.ts`, `web/src/features/studio/studio.test.tsx`: focused coverage.
- `README.md`, `docs/02-system-architecture.md`: update user workflow, routes, and module map after delivery.

## Task 1: Define visible workflow and version contracts

**Files:**
- Create: `src/content_pipeline/domain/workflow.py`
- Modify: `src/content_pipeline/domain/contracts.py`
- Modify: `src/content_pipeline/application/steps/definitions.py`
- Modify: `src/content_pipeline/application/pipeline/service.py`
- Test: `tests/unit/test_step_contracts.py`
- Test: `tests/unit/test_step_registry.py`
- Test: `tests/unit/test_executor.py`
- Test: `tests/integration/test_studio_api.py`

**Interfaces:**
- `WorkflowNodeId`: `idea`, `research`, `approval`, `analysis`, `content`, `image`.
 - `ResearchSource(source_id: str, title: str, url: str, excerpt: str, retrieved_at: datetime)` and `ResearchOutput(summary: str, sources: list[ResearchSource])`.
 - One authoritative mapping: Idea=`input`; Research=`research_web`; Approval=`approve_research`; Analysis=`normalize_brief` + `optimize_input`; Content=`generate_posts`; Image=`generate_image_prompts` + `generate_image`.
 - Analysis consumes the original idea plus approved research. New attempt state stores upstream attempt/version references in existing `RunStepModel.state` JSON. Derive stale state by comparing those references with current upstream versions. Use existing `pipeline_version` to mark new runs as workflow version 2; no migration unless implementation proves new schema is required.

- [ ] **Step 1: Write failing workflow contract tests**
  - Test visible node order/dependencies, existing-step grouping, version references, and stale calculation when an upstream attempt changes.
- [ ] **Step 2: Run focused tests and confirm failure**

```sh
uv run pytest -q tests/unit/test_step_contracts.py tests/unit/test_step_registry.py tests/unit/test_executor.py
```

- [ ] **Step 3: Implement `domain/workflow.py` and research contracts**
  - Keep the fixed node mapping backend-authoritative; validate source URLs and required citation metadata without inventing missing fields.
- [ ] **Step 4: Add tests for workflow-version compatibility**
  - Verify new runs use pipeline version 2 and existing version-1 run snapshots/attempts still serialize without research/approval nodes.
- [ ] **Step 5: Run focused tests**

```sh
uv run pytest -q tests/unit/test_step_contracts.py tests/unit/test_step_registry.py tests/unit/test_executor.py tests/integration/test_studio_api.py
```

- [ ] **Step 6: Commit the task**

```sh
git add src/content_pipeline/domain/workflow.py src/content_pipeline/domain/contracts.py src/content_pipeline/application/steps/definitions.py src/content_pipeline/application/pipeline/service.py tests/unit/test_step_contracts.py tests/unit/test_step_registry.py tests/unit/test_executor.py tests/integration/test_studio_api.py
git commit -m "feat: define structured workflow contracts"
```

## Task 2: Select and implement sourced web research

**Files:**
- Create: `src/content_pipeline/adapters/research/__init__.py`
- Create: `src/content_pipeline/adapters/research/client.py`
- Modify: `src/content_pipeline/settings.py`
- Modify: `src/content_pipeline/main.py`
- Modify: `src/content_pipeline/application/steps/definitions.py`
- Modify: `src/content_pipeline/application/steps/implementations.py`
- Test: `tests/unit/test_research_client.py`
- Test: `tests/unit/test_step_implementations.py`
- Test: `tests/unit/test_step_registry.py`
**Interfaces:**
- `WebSearchClient.search(query: str, limit: int) -> Sequence[ResearchSource]`.
- The research step consumes the user's idea and returns `ResearchOutput`; the text model may cite only returned `source_id` values.
- Search credentials/configuration remain server-side and are supplied through validated settings.

- [ ] **Step 1: Compare available search/MCP integrations before adding a dependency**
  - Select one integration only after confirming stable source URLs, useful excerpts, server-side configuration, and acceptable operational availability. Record selected provider, required environment setting names, and response mapping in implementation notes. If an available MCP meets these criteria, prefer it; otherwise use a direct search-provider adapter behind the same interface. Do not silently substitute uncited model knowledge.
- [ ] **Step 2: Add failing adapter/step tests**
  - Fake provider responses; assert source metadata mapping, no-source/error behavior, untrusted page content handling, and rejection of model citations not present in returned `source_id` values.
- [ ] **Step 3: Run focused tests and confirm failure**

```sh
uv run pytest -q tests/unit/test_research_client.py tests/unit/test_step_implementations.py
```

- [ ] **Step 4: Implement the provider adapter and research step**
  - Normalize returned URL/title/excerpt/timestamp; discard entries without a usable URL; do not manufacture citations or excerpts.
- [ ] **Step 5: Wire settings and dependency injection**
  - Keep credentials out of frontend bundles and `.env.example` values placeholders-only. Production search runs only after explicit workflow execution.
- [ ] **Step 6: Run focused adapter/step tests**

```sh
uv run pytest -q tests/unit/test_research_client.py tests/unit/test_step_implementations.py
```

- [ ] **Step 7: Commit the task**

```sh
git add src/content_pipeline/adapters/research src/content_pipeline/settings.py src/content_pipeline/main.py src/content_pipeline/application/steps/definitions.py src/content_pipeline/application/steps/implementations.py tests/unit/test_research_client.py tests/unit/test_step_implementations.py
git commit -m "feat: add sourced web research step"
```

## Task 3: Add approval gate and map existing steps

**Files:**
- Modify: `src/content_pipeline/application/steps/definitions.py`
- Modify: `src/content_pipeline/application/pipeline/service.py`
- Create: `src/content_pipeline/api/workflows.py`
- Modify: `src/content_pipeline/main.py`
- Test: `tests/unit/test_step_registry.py`
- Test: `tests/unit/test_executor.py`
- Test: `tests/integration/test_studio_api.py`

**Interfaces:**
 - `POST /studio/runs/{run_id}/research/approve` accepts `{ "research_version": <int> }`; returns 409 unless it matches the latest successful research attempt; success schedules the existing coordinator to execute Analysis, Content, and Image in order and returns 202.
 - `GET /studio/runs/{run_id}/workflow` returns six visible node IDs, fixed dependencies, status, and available node versions.
 - `research_web` is implemented and registered in Task 2. This task adds the `approve_research` gate and workflow API; Analysis groups `normalize_brief` and `optimize_input`; Image groups `generate_image_prompts` and `generate_image`.

 - [ ] **Step 1: Write failing registry and approval API tests**
   - Assert a new automatic run executes Idea/Research then pauses in `awaiting_approval`; no Analysis/Content/Image provider call occurs before approval. Stale-version approval returns 409; approval of the latest successful research queues downstream execution in Analysis → Content → Image order.
 - [ ] **Step 2: Run targeted tests and confirm failure**

```sh
uv run pytest -q tests/unit/test_step_registry.py tests/unit/test_executor.py tests/integration/test_studio_api.py
```

 - [ ] **Step 3: Add the `approve_research` gate**
   - Register the approval boundary after `research_web`; persist `awaiting_approval` without invoking downstream providers. Preserve existing behavior; `normalize_brief` remains the LLM analysis and consumes the original idea plus approved research; `optimize_input` remains deterministic.
 - [ ] **Step 4: Implement version-bound approval transition**
   - Persist the approved research attempt/version; reject stale or failed research. On approval, use the existing coordinator to continue Analysis, Content, and Image in order; return 202 without provider calls inside the approval transaction.
 - [ ] **Step 5: Implement workflow status serialization and register router**
   - Return statuses and dependency IDs from the backend mapping; include `workflows.router` in `main.py`.
 - [ ] **Step 6: Run focused tests**
   - Verify initial pause, approval, and ordered resume with fake provider clients.

```sh
uv run pytest -q tests/unit/test_step_registry.py tests/unit/test_executor.py tests/integration/test_studio_api.py
```

- [ ] **Step 7: Commit the task**

```sh
git add src/content_pipeline/application/steps/definitions.py src/content_pipeline/application/steps/implementations.py src/content_pipeline/application/pipeline/service.py src/content_pipeline/api/workflows.py src/content_pipeline/main.py tests/unit/test_step_registry.py tests/unit/test_executor.py tests/integration/test_studio_api.py
git commit -m "feat: gate analysis on research approval"
```

## Task 4: Implement single-node regeneration and stale versions

**Files:**
- Modify: `src/content_pipeline/application/pipeline/service.py`
- Modify: `src/content_pipeline/application/pipeline/executor.py`
- Modify: `src/content_pipeline/infrastructure/persistence/repositories.py`
- Modify: `src/content_pipeline/api/workflows.py`
- Test: `tests/unit/test_executor.py`
- Test: `tests/integration/test_studio_api.py`

**Interfaces:**
- `POST /studio/runs/{run_id}/nodes/{node_id}/regenerate` returns the new version and refreshed node statuses.
- Each `GET /studio/runs/{run_id}/workflow` node includes its latest and prior versions, current/stale status, and source attempt references.
- Regeneration runs only the requested visible node. Analysis runs `normalize_brief` then `optimize_input`; Image runs `generate_image_prompts` then `generate_image` using current content.

- [ ] **Step 1: Write failing regeneration/version tests**
  - Cover Research, Analysis, Content, and Image. Assert prior outputs remain, version increments, exactly the dependent nodes become stale, unrelated upstream nodes remain current, and Image consumes current Content.
- [ ] **Step 2: Add failure/concurrency tests**
  - Cover a failed new attempt preserving the prior successful output, partial per-platform content failure, concurrent same-run regeneration, and rejection of stale downstream execution.
- [ ] **Step 3: Run focused tests and confirm failure**

```sh
uv run pytest -q tests/unit/test_executor.py tests/integration/test_studio_api.py
```

- [ ] **Step 4: Implement per-run advancement claims and single-node execution**
  - Reuse existing run-claim and attempt persistence patterns. Persist exact upstream attempt references; serialize changes within one run so an in-flight downstream result cannot become current against replaced input.
- [ ] **Step 5: Implement latest-version selection and stale-state derivation**
  - Compare saved input references with current upstream attempts. A latest failed attempt is shown as failed while the prior successful version remains inspectable.
- [ ] **Step 6: Implement regeneration route and response**
  - Validate node IDs and prerequisites; return 404 for unknown run, 422 for unknown node, and 409 for unmet prerequisites or concurrent advancement using existing API error conventions.
- [ ] **Step 7: Run focused tests**

```sh
uv run pytest -q tests/unit/test_executor.py tests/integration/test_studio_api.py
```

- [ ] **Step 8: Commit the task**

```sh
git add src/content_pipeline/application/pipeline/service.py src/content_pipeline/application/pipeline/executor.py src/content_pipeline/infrastructure/persistence/repositories.py src/content_pipeline/api/workflows.py tests/unit/test_executor.py tests/integration/test_studio_api.py
git commit -m "feat: regenerate workflow nodes with retained versions"
```

## Task 5: Add typed workflow API client and Studio state

**Files:**
- Modify: `web/src/api/types.ts`
- Modify: `web/src/api/client.ts`
- Modify: `web/src/features/studio/useStudio.ts`
- Test: `web/src/api/client.test.ts`
- Test: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- `StudioApi.getRunWorkflow(runId)`, `approveResearch(runId, researchVersion)`, and `regenerateNode(runId, nodeId)` match the backend routes. The workflow response carries prior versions, so the client does not need a separate versions route.
- `StudioState` exposes backend node states, selected node/version, pending action state, and approval/regeneration methods; it never infers staleness locally.

- [ ] **Step 1: Add failing client/state tests**
  - Verify URL/method/payload and 409 handling; verify server-returned statuses, retained old versions after regeneration, and no output/selection loss on failure.
- [ ] **Step 2: Run focused frontend tests and confirm failure**

```sh
cd web && npm test -- --run src/api/client.test.ts src/features/studio/studio.test.tsx
```

- [ ] **Step 3: Add matching API types and client methods**
  - Match backend schemas; encode path parameters and use existing structured error handling.
- [ ] **Step 4: Integrate workflow state**
  - Refresh workflow after successful approval/regeneration; retain last good state on error and separate pending/error states.
- [ ] **Step 5: Run focused frontend tests**

```sh
cd web && npm test -- --run src/api/client.test.ts src/features/studio/studio.test.tsx
```

- [ ] **Step 6: Commit the task**

```sh
git add web/src/api/types.ts web/src/api/client.ts web/src/features/studio/useStudio.ts web/src/api/client.test.ts web/src/features/studio/studio.test.tsx
git commit -m "feat: connect Studio to workflow node APIs"
```

## Task 6: Build fixed canvas and node detail/version UI

**Files:**
- Create: `web/src/features/studio/WorkflowCanvas.tsx`
- Modify: `web/src/features/studio/PipelineWorkspace.tsx`
- Modify: `web/src/features/studio/StudioPage.tsx`
- Modify: `web/src/styles.css`
- Test: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- `WorkflowCanvas` consumes backend statuses and callbacks from `StudioState`; renders fixed nodes and non-editable dependency edges.
- Dragging changes only local presentation layout; it never changes node order or backend dependencies.

- [ ] **Step 1: Add failing accessible canvas tests**
  - Assert labels/order, approval lock, textual stale state, keyboard node selection, prior-version access, explicit regenerate, and absence of arbitrary edge editing.
- [ ] **Step 2: Run focused tests and confirm failure**

```sh
cd web && npm test -- --run src/features/studio/studio.test.tsx
```

- [ ] **Step 3: Implement fixed SVG canvas**
  - Use semantic controls for node selection/actions and SVG paths for connectors; pointer-drag node cards only. Respect reduced motion; status remains understandable without color or animation.
- [ ] **Step 4: Implement node details, citations, and versions**
  - Show latest result, prior versions, inspectable research sources, pending/failed/stale states, approval, and regenerate actions. Clearly disclose provider-triggering regeneration.
- [ ] **Step 5: Replace tab-first pipeline surface with canvas**
  - Make selected run's canvas the primary Pipeline workspace while keeping conversation/image functions available. Do not add chat streaming.
- [ ] **Step 6: Run focused frontend tests and build**

```sh
cd web && npm test -- --run src/features/studio/studio.test.tsx && npm run build
```

- [ ] **Step 7: Commit the task**

```sh
git add web/src/features/studio/WorkflowCanvas.tsx web/src/features/studio/PipelineWorkspace.tsx web/src/features/studio/StudioPage.tsx web/src/styles.css web/src/features/studio/studio.test.tsx
git commit -m "feat: add structured workflow canvas"
```

## Task 7: Document and verify end-to-end workflow

**Files:**
- Modify: `README.md`
- Modify: `docs/02-system-architecture.md`
- Verify: focused unit/integration/frontend tests, Ruff, mypy, frontend build, local browser smoke.

- [ ] **Step 1: Document sourced research, approval, versions/stale status, post-before-image dependency, search configuration, and actual route/module map**
- [ ] **Step 2: Run focused backend/frontend verification**

```sh
uv run pytest -q tests/unit/test_step_contracts.py tests/unit/test_step_registry.py tests/unit/test_step_implementations.py tests/unit/test_executor.py tests/integration/test_studio_api.py tests/integration/test_migrations.py
uv run ruff check .
uv run ruff format --check .
uv run mypy src
cd web && npm test -- --run src/api/client.test.ts src/features/studio/studio.test.tsx && npm run build
```

- [ ] **Step 3: Run local browser smoke without paid provider calls**
  - Verify node order/status/approval/version history at desktop and mobile widths, keyboard/focus, connector rendering, and no console errors. Use deterministic fake search/model/image clients.
- [ ] **Step 4: Commit documentation**

```sh
git add README.md docs/02-system-architecture.md
git commit -m "docs: describe structured workflow canvas"
```

## Recommended delivery order

1. Execute `2026-12-05-conversation-deletion.md` first. It establishes safe conversation ownership and artifact cleanup before the workflow adds research sources and more versioned outputs.
2. Execute this plan second. It delivers the primary workflow/canvas experience.
3. Keep chat streaming and richer chat rendering deferred until both plans are delivered.
