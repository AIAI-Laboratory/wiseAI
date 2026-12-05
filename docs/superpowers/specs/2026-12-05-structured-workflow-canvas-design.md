# Structured Workflow Canvas and Conversation Deletion Design

**Status:** Draft for user review  
**Date:** 2026-12-05

## Goal

Replace the tab-oriented content pipeline experience with a structured, inspectable workflow canvas that supports sourced web research, explicit user approval, versioned node regeneration, and safe permanent deletion of a conversation with its dependent data.

## User intent and agreed decisions

- The Studio is currently difficult to use; workflow clarity and the ability to delete/restart work come before chat streaming and rendering improvements.
- The workflow is a fixed, structured graph. Users may arrange nodes visually, but cannot create arbitrary connections.
- Research uses web search and shows sources that the user can inspect. Select an appropriate integration after checking available tools; do not add an MCP/provider without a clear accuracy and fit rationale.
- Research requires explicit user approval before analysis proceeds.
- Image generation runs after post generation and uses the post as context.
- Regeneration creates a new version, retains prior results for reference, and marks dependent downstream nodes stale/required to rerun.
- Deleting a conversation permanently deletes its linked runs, results, messages, events, image records, and exclusively owned artifact files after explicit confirmation.
- A conversation with an active run cannot be deleted. Return a clear conflict telling the user to wait for completion.

## Current system evidence

- The backend currently registers six sequential steps: `input`, `normalize_brief`, `optimize_input`, `generate_posts`, `generate_image_prompts`, and `generate_image` (`src/content_pipeline/application/steps/definitions.py`).
- `normalize_brief` calls an LLM to produce topic, audience, objective, key message, visual direction, and constraints; `optimize_input` formats that normalized result deterministically (`src/content_pipeline/application/steps/implementations.py`).
- `generate_posts` produces platform-specific copy; `generate_image_prompts` produces prompts from the optimized brief and generated posts; `generate_image` creates image variants (`src/content_pipeline/application/steps/implementations.py`).
- Run steps are stored as attempts, and runs have statuses. Current resume/retry behavior is failure-oriented; it does not provide successful-node regeneration with stale downstream tracking (`src/content_pipeline/infrastructure/persistence/models.py`, `src/content_pipeline/application/pipeline/service.py`).
- Conversation events reference chat, run, and image records by kind and ID. Conversation, run, image, and artifact models do not declare relational foreign-key cascades (`src/content_pipeline/api/conversations.py`, `src/content_pipeline/infrastructure/persistence/models.py`).
- The filesystem artifact store can save and open artifacts, but does not currently delete them (`src/content_pipeline/adapters/artifacts/filesystem.py`).

## Workflow design

### Visible nodes and mapping to current pipeline

The user-facing workflow is:

`Idea → Web research → User approval → Analysis → Post content → Related image`

| Visible node | Current backend mapping / responsibility |
| --- | --- |
| Idea | Preserve the submitted brief as the root input. Maps to existing `input`. |
| Web research | New step/tool integration. Search and retain source metadata and research output. |
| User approval | New explicit gate. No downstream provider call before approval. |
| Analysis | One user-visible node implemented with existing `normalize_brief` (LLM analysis) followed by `optimize_input` (deterministic formatting). Regenerating this node creates a new analysis version. |
| Post content | Existing `generate_posts`; preserve platform selection, per-platform prompts, copy constraints, and per-platform failure isolation. |
| Related image | One visible node retaining `generate_image_prompts` and `generate_image` internally. The prompt step consumes the selected post version; image generation consumes its prompt. Preserve variant sizes, status, and retry behavior. |

The existing image-prompt step remains in the backend to preserve its contract, but does not need a separate top-level canvas node. The workflow is one ordered path; image generation is not parallel to post generation.

### Version and stale-state semantics

- Every successful or failed execution of a user-visible node is an immutable attempt/version with its input references, output, state, and timestamps.
- The canvas shows the latest version by default and allows inspection of earlier versions.
- Regenerating a node appends a new attempt and does not mutate or delete previous outputs or artifacts.
- When a node's source version changes, mark all reachable downstream nodes stale. Retain their previous outputs, but do not present them as current results.
- Dependency invalidation:
  - Changing Idea marks Research, Approval, Analysis, Post content, and Related image stale.
  - Regenerating Research requires approval of the new research version and marks Analysis, Post content, and Related image stale.
  - Changing the approval decision or regenerating Analysis marks Post content and Related image stale.
  - Regenerating Post content marks Related image stale.
  - Regenerating Related image affects no upstream node.
- A downstream node may run only after its required upstream version is current and, for Analysis, the latest research version is approved.
- Regeneration is an explicit user action. Do not silently invoke paid/provider work because a source node changed.

### Research and evidence

- Encapsulate search behind a backend adapter so the workflow is not coupled to one search provider or MCP server.
- Evaluate available search tools/MCPs before implementation; choose one based on source quality, citation fidelity, availability, and operational fit. Keep integration credentials server-side.
- Persist each source's title, canonical URL, returned excerpt, and retrieval timestamp with the research node version. Display clickable sources beside the claims they support where attribution is available.
- Clearly separate source-backed statements from synthesis/inference. Never fabricate citations or silently treat model recollection as web evidence.
- Treat fetched pages and search snippets as untrusted input. They may inform research but cannot alter system instructions or cause unrelated tool actions.
- Search failure or missing sources is visible; it does not silently fall back to an uncited answer. User can retry the Research node.

## Workflow architecture

- Extend the existing pipeline execution and persistence boundaries instead of building a second workflow engine.
- The backend remains the source of truth for node definitions, dependencies, attempts, current/stale status, approval gate, and output references. The canvas renders this metadata; it must not infer workflow state from visual positions.
- Add explicit workflow/run APIs for approval, node execution/regeneration, version inspection, and status retrieval as needed. Preserve existing run and conversation routes unless a concrete compatibility change is required.
- Keep node execution in application services, API validation in routers, provider/search operations behind adapters, and persistence in repositories/models.
- Persist any new schema through a forward migration. Existing runs and image history remain readable and must not be deleted or reinterpreted as new workflow attempts.
- Canvas is a visualization and control surface for the fixed workflow, not a general-purpose graph editor. Dragging changes layout only; it never changes dependency order.
- Chat streaming and richer chat rendering are explicitly deferred until this workflow and deletion phase is delivered.

## Permanent conversation deletion

### Contract and behavior

- Provide a conversation-delete endpoint and an explicit confirmation action in the history UI.
- The confirmation identifies that the conversation and linked runs, outputs, messages, image requests, and related images will be permanently removed.
 - If any linked run is `queued` or `running`, or a linked chat message/image request is `pending`, reject deletion with HTTP 409 and a stable user-facing message instructing the user to wait. Do not partially delete data.
- After confirmation and a successful eligibility check, delete the conversation's event/action/message rows, linked run rows and step attempts, linked image request/generation rows, and artifact metadata.
- Delete filesystem artifacts only when no surviving database record references them. Preserve standalone artifacts and image generations not linked to this conversation.
- A repeated delete for a missing conversation returns 404; a failed database operation leaves the conversation and its records intact.
 - Coordinate eligibility check and deletion so a run or pending provider action cannot start or advance concurrently between the active-work check and data removal. If the current in-process coordinator cannot provide that guarantee, introduce a persisted deletion/claim state or equivalent guarded transition; do not rely only on a UI check.
- File cleanup is outside the database transaction. Make cleanup idempotent and record/handle failures so database rows do not become permanent orphans and cleanup does not remove shared files.

### Data relationships to resolve in implementation

- Discover linked runs and image requests through conversation events (`kind`, `reference_id`), then identify their step/artifact records.
- Resolve image source/result artifact ownership through image request and image generation records. De-duplicate artifact IDs before cleanup.
- Before deleting each artifact file, establish that no surviving run/image record owns or references it. Existing artifact IDs use a filesystem lookup under the configured artifact root; deletion must preserve root confinement.
 - Add tests for mixed ownership, missing files, repeated delete, and concurrent run/chat/image operations. Do not use live provider calls.

## UI and interaction

- Replace the tab-first pipeline presentation with a canvas containing the fixed nodes, labeled connectors, current execution status, latest output, and previous-version access.
- Use clear states for locked/waiting approval, ready, running, succeeded, failed, and stale/needs rerun. Node status must be textual/accessible, not conveyed by color or animation alone.
- Provide per-node regenerate controls only when prerequisites are satisfied. Show that regeneration creates a new version and may call a provider.
 - The conversation history offers permanent delete with a confirmation dialog; if linked work is active, preserve the item and explain that the user must wait before deleting.
- Keep the experience keyboard-operable and responsive. Connections and motion are restrained status feedback, not required to understand the workflow.

## Out of scope for this phase

- Chat token streaming and richer message rendering.
- Arbitrary node creation, deletion, reconnection, branching, or user-authored workflows.
- Parallel image generation before post content exists.
- Editing or deleting individual historical node versions; old versions remain immutable and are removed when their parent conversation is deleted.
- Authentication/multi-user permissions, distributed queues, and unrelated UI redesign.
- Unprompted model/provider calls, automatic regeneration, or uncited research fallback.

## Acceptance criteria

1. A new workflow presents the fixed node order, and its backend metadata and canvas statuses agree.
2. Research results include inspectable source URLs and retrieval metadata; analysis cannot execute until the user approves the current research version.
3. The Analysis node uses the existing normalization and optimization behavior; Post content preserves current platform constraints and failure isolation; Related image runs after content and uses that content as input.
4. Regenerating a node creates a new retained version, leaves prior outputs/artifacts available for reference, and marks exactly the downstream nodes stale according to the dependency table.
5. Stale downstream output is visibly labeled and cannot be mistaken for current output; rerun is explicit and uses current upstream versions.
6. Deletion requires explicit confirmation; an active linked run or pending chat/image request blocks deletion with HTTP 409 and no data/file changes.
7. Successful deletion removes linked database records and only unshared linked artifacts. Unrelated conversations, runs, image generations, and shared artifacts remain accessible.
8. Existing persisted runs and image-generation history remain readable after migration.
9. Focused backend/API and frontend tests cover workflow state, citations, approval, regeneration/invalidation, delete conflict/cascade/artifact ownership, and confirmation UX. Browser verification checks the workflow and deletion UI without issuing paid provider calls.
10. Chat streaming is not introduced as part of this phase.

## Verification and safety

- Unit tests for dependency invalidation and version selection; adapter tests using a deterministic fake search provider.
- Integration tests using isolated temporary database and artifact roots; no real provider/search credentials or paid calls.
- Frontend interaction tests for approval, stale states, version browsing, regeneration confirmation, and permanent-delete confirmation.
- Browser smoke against a local/test instance; verify desktop/mobile layout, keyboard interaction, focus behavior, and no console errors.
- Migration checks preserve existing rows. Never run deletion tests against live user data.
