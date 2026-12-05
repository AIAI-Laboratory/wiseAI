# Conversation Deletion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permanently delete a conversation and every linked run, message, event, image request, result, and exclusively owned artifact after explicit confirmation, while blocking deletion if a linked run is queued or running.

**Architecture:** Add a guarded deletion application service using existing SQLAlchemy models and conversation-event references. In one DB transaction, claim deletion, reject active runs, remove linked records, and enqueue artifact cleanup; perform idempotent filesystem cleanup from a durable outbox. Add a confirmed delete interaction to the history UI.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy async, Alembic, SQLite, filesystem artifact store, React/TypeScript/Vite, pytest, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-05-structured-workflow-canvas-design.md` — Permanent conversation deletion.

## Global Constraints

- Require explicit user confirmation before permanent deletion.
- If a linked run is `queued` or `running`, return HTTP 409 and make no database or file changes.
- Preserve unrelated conversations, runs, image generations, and shared artifacts.
- Keep database rows and filesystem cleanup safe across retries and cleanup failures.
- Use a forward migration; preserve all existing data.
- Do not invoke any model/provider in deletion or verification tests.

## Review Focus

- A run-creation request racing deletion must either commit before deletion and block it as active, or be rejected after deletion; it must never become an orphaned background task. Test concurrent requests against the isolated database.
- An image source/result artifact referenced by a surviving image record must remain on disk. Test mixed ownership before and after deleting the target conversation.
- A missing artifact file or repeated cleanup must not prevent deletion; cleanup must be idempotent and retryable. Test absent-file and repeated-cleanup cases.
- A cleanup failure after DB commit must leave a durable cleanup record. Test failure injection and subsequent retry.
- A missing conversation returns 404; a queued/running linked run returns 409 with no partial deletion. Cover both in integration tests.

---

## File Structure

- `src/content_pipeline/infrastructure/persistence/models.py`: deletion claim and artifact-cleanup outbox models.
- `alembic/versions/0006_conversation_deletion.py`: forward schema migration after current `0005_conversation_events` head.
- `src/content_pipeline/adapters/artifacts/filesystem.py`: validated, idempotent artifact deletion.
- `src/content_pipeline/application/conversations/__init__.py`, `src/content_pipeline/application/conversations/deletion.py`: deletion orchestration and cleanup retry.
- `src/content_pipeline/api/conversations.py`, `src/content_pipeline/api/studio.py`, `src/content_pipeline/api/image_generations.py`: delete route and guards for conversation-scoped writes.
- `src/content_pipeline/main.py`: wire deletion service and best-effort pending cleanup at startup.
- `web/src/api/client.ts`, `web/src/api/types.ts`: typed delete method and error contract.
- `web/src/features/studio/Sidebar.tsx`, `useStudio.ts`, `ConversationWorkspace.tsx`, `web/src/styles.css`: confirmation, pending state, selection/history refresh.
- `tests/integration/test_conversations.py`, new `tests/unit/test_artifact_store.py`, `web/src/api/client.test.ts`, `web/src/features/studio/studio.test.tsx`: focused coverage.
- `README.md`: document permanent deletion and active-run conflict.

## Task 1: Persist guarded deletion and artifact cleanup

**Files:**
- Modify: `src/content_pipeline/infrastructure/persistence/models.py`
- Create: `alembic/versions/0006_conversation_deletion.py`
- Modify: `src/content_pipeline/adapters/artifacts/filesystem.py`
- Create: `src/content_pipeline/application/conversations/__init__.py`
- Create: `src/content_pipeline/application/conversations/deletion.py`
- Modify: `src/content_pipeline/main.py`
- Test: `tests/unit/test_artifact_store.py`
- Test: `tests/integration/test_conversations.py`

**Interfaces:**
- `FilesystemArtifactStore.delete(artifact_id: str) -> None`: idempotent for a valid missing artifact; rejects malformed IDs and paths outside the configured root.
- `ConversationDeletionService.delete(conversation_id: str) -> None`: raises `ConversationNotFound` or `ConversationHasActiveRuns` before destructive mutation.
- `ConversationDeletionService.cleanup_pending_artifacts() -> int`: removes outbox rows only after idempotent file cleanup succeeds.
- The delete transaction records artifact IDs in a durable cleanup outbox before removing owner rows. Cleanup failures leave outbox rows for retry.

- [ ] **Step 1: Write failing artifact deletion tests**
  - Cover deleting an existing artifact, repeating deletion after files are gone, malformed IDs, and a path that resolves outside the configured root.
- [ ] **Step 2: Run focused tests and confirm failure**

```sh
uv run pytest -q tests/unit/test_artifact_store.py
```

Expected: failure because the store has no delete operation.

- [ ] **Step 3: Implement `FilesystemArtifactStore.delete(artifact_id: str) -> None`**
  - Validate with the same lowercase-hex ID rule as `open`; resolve payload and media paths under `root`; remove only those files and the empty artifact directory. Treat missing files as already deleted.
- [ ] **Step 4: Run artifact tests and confirm pass**

```sh
uv run pytest -q tests/unit/test_artifact_store.py
```

- [ ] **Step 5: Add deletion claim and cleanup outbox schema**
  - Add a persisted `deleting` flag to conversations and an `artifact_deletions` table keyed by artifact ID. Create `0006_conversation_deletion.py` with `down_revision = "0005_conversation_events"`, a false default, and downgrade.
- [ ] **Step 6: Add failing deletion-service integration tests**
  - Cover linked messages/events/actions, run and step attempts, image request/generation rows, artifact cleanup, shared artifact preservation, missing conversation, active `queued`/`running` runs, and cleanup failure/outbox retry.
- [ ] **Step 7: Run focused tests and confirm failure**

```sh
uv run pytest -q tests/integration/test_conversations.py
```

- [ ] **Step 8: Implement `ConversationDeletionService.delete` and `cleanup_pending_artifacts`**
  - Resolve run/image links from conversation events; collect and de-duplicate artifact IDs; in one guarded write transaction reject active runs, claim deletion, identify artifact IDs with no surviving database references, enqueue those IDs, delete linked records, and delete the conversation. Drain the outbox after commit; leave rows pending when cleanup fails.
- [ ] **Step 9: Wire startup retry and run focused tests**
  - Retry cleanup best-effort at startup; log failures and keep the API available with outbox rows for later retry.

```sh
uv run pytest -q tests/integration/test_conversations.py tests/unit/test_artifact_store.py tests/integration/test_migrations.py
```

Expected: deletion, ownership, retry, and migration tests pass; existing conversation tests remain green.

- [ ] **Step 10: Commit the task**

```sh
git add src/content_pipeline/infrastructure/persistence/models.py alembic/versions/0006_conversation_deletion.py src/content_pipeline/adapters/artifacts/filesystem.py src/content_pipeline/application/conversations src/content_pipeline/main.py tests/unit/test_artifact_store.py tests/integration/test_conversations.py
git commit -m "feat: add safe conversation deletion service"
```

## Task 2: Expose deletion safely through the API

**Files:**
- Modify: `src/content_pipeline/api/conversations.py`
- Modify: `src/content_pipeline/api/studio.py`
- Modify: `src/content_pipeline/api/image_generations.py`
- Modify: `src/content_pipeline/application/conversations/deletion.py`
- Test: `tests/integration/test_conversations.py`
- Test: `tests/integration/test_image_generations.py`

**Interfaces:**
- `DELETE /studio/conversations/{conversation_id}` returns `204 No Content`; `404` if missing; `409` if a linked run is queued/running or linked chat/image work is pending.
- Conversation-scoped write routes reject missing/deleting conversations before provider calls; deletion also rejects outstanding pending chat/image operations to prevent callbacks from recreating orphan records or files.

- [ ] **Step 1: Add failing route and pending-operation tests**
  - Verify success, 404, and 409; on 409 assert all records/files remain. Cover active run, pending chat message, pending image request, and rejected new chat/run/image-request creation with no provider call.
- [ ] **Step 2: Run targeted tests and confirm failure**

```sh
uv run pytest -q tests/integration/test_conversations.py tests/integration/test_image_generations.py
```

- [ ] **Step 3: Add the DELETE route and map service errors**
  - Inject the deletion service using the existing application pattern. Do not return deleted content or artifact paths.
 - [ ] **Step 4: Guard conversation writes and in-flight completion**
   - Enforce the persisted deletion claim in the same DB transaction as message, run, and image-request creation; reject before LLM/image calls. Ensure completion paths gracefully observe deletion rather than writing orphan records/artifacts.
- [ ] **Step 5: Run focused route tests**

```sh
uv run pytest -q tests/integration/test_conversations.py tests/integration/test_image_generations.py
```

- [ ] **Step 6: Commit the task**

```sh
git add src/content_pipeline/api/conversations.py src/content_pipeline/api/studio.py src/content_pipeline/api/image_generations.py src/content_pipeline/application/conversations/deletion.py tests/integration/test_conversations.py tests/integration/test_image_generations.py
git commit -m "feat: expose guarded conversation deletion"
```

## Task 3: Add confirmed permanent-delete UI

**Files:**
- Modify: `web/src/api/client.ts`
- Modify: `web/src/api/types.ts`
- Modify: `web/src/features/studio/Sidebar.tsx`
- Modify: `web/src/features/studio/useStudio.ts`
- Modify: `web/src/features/studio/ConversationWorkspace.tsx`
- Modify: `web/src/styles.css`
- Test: `web/src/api/client.test.ts`
- Test: `web/src/features/studio/studio.test.tsx`

**Interfaces:**
- `StudioApi.deleteConversation(conversationId: string): Promise<void>` calls `DELETE /studio/conversations/{encodedId}`.
- `StudioState.deleteConversation(conversationId: string): Promise<boolean>` removes the item and clears details only after success; failure leaves it intact and surfaces the error.

- [ ] **Step 1: Add failing client and interaction tests**
  - Assert encoded URL/method; confirmation names permanent deletion and linked data; cancel makes no request; 409 preserves the item and explains that active run/chat/image work must finish; success selects a remaining conversation or empty state.
- [ ] **Step 2: Run focused frontend tests and confirm failure**

```sh
cd web && npm test -- --run src/api/client.test.ts src/features/studio/studio.test.tsx
```

- [ ] **Step 3: Implement typed API method and state mutation**
  - Prevent duplicate requests while pending; retain current data and show the error on failure.
- [ ] **Step 4: Implement accessible confirmation UX**
  - Use existing semantic UI conventions; disclose irreversible scope; support keyboard cancel/confirm and focus behavior; expose the 409 message as an alert.
- [ ] **Step 5: Run focused frontend tests**

```sh
cd web && npm test -- --run src/api/client.test.ts src/features/studio/studio.test.tsx
```

- [ ] **Step 6: Commit the task**

```sh
git add web/src/api/client.ts web/src/api/types.ts web/src/features/studio/Sidebar.tsx web/src/features/studio/useStudio.ts web/src/features/studio/ConversationWorkspace.tsx web/src/styles.css web/src/api/client.test.ts web/src/features/studio/studio.test.tsx
git commit -m "feat: add confirmed conversation deletion"
```

## Task 4: Document and verify deletion delivery

**Files:**
- Modify: `README.md`
- Verify: migration, focused backend/frontend tests, Ruff, mypy, and frontend build.

- [ ] **Step 1: Document permanent deletion and active-work conflict**
- [ ] **Step 2: Run focused and project-defined checks**

```sh
uv run pytest -q tests/integration/test_conversations.py tests/integration/test_image_generations.py tests/integration/test_migrations.py tests/unit/test_artifact_store.py
uv run ruff check .
uv run ruff format --check .
uv run mypy src
cd web && npm run build
cd web && npm test -- --run src/api/client.test.ts src/features/studio/studio.test.tsx
```

Expected: all commands pass; tests use temporary DB/artifact roots and no provider calls.

- [ ] **Step 3: Commit documentation**

```sh
git add README.md
git commit -m "docs: describe permanent conversation deletion"
```
