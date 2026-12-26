# WiseAI Studio

WiseAI Studio is a local web app for multi-provider AI image generation, vision-grounded prompt planning, and node-based social-media workflows. The React web app and FastAPI server run in Docker at `http://127.0.0.1:8989`, powered by [LiteLLM](https://docs.litellm.ai/) so any OpenAI-compatible, OpenAI, Gemini, OpenRouter, or Azure provider can be configured from the UI (**API** modal) or `.env`.

## Rules for every task

- Start and stop the app through `./studio` (or `STUDIO_UID="$(id -u)" STUDIO_GID="$(id -g)" docker compose up -d --build`). Don't run `./studio logs` from an agent because it never exits; use `docker logs --tail 100 wiseai-studio` instead.
- Check for queued or running work (`GET http://127.0.0.1:8989/api/runs`) before rebuilding or restarting the container, since a restart interrupts active runs.
- Never print, log, or commit API keys from `.env` or SQLite (`./data/runtime/app/studio.db`).
- Never delete `./data/runtime`, `./outputs`, or legacy `~/Library/Application Support/ImageStudio` without asking the user first.
- Don't call real billable provider endpoints during automated verification unless the user asks for it.
- Run `make format && make check` after code changes; it checks syntax, `ruff`, `mypy`, backend unit tests, frontend `tsc --noEmit`, and `vite build`.
- Keep `docs/` in sync when changing routes, workflows, storage layout, or user-visible behavior.

## Where to look

| For | Read |
|---|---|
| Where code lives & storage layout | `docs/architecture.md` |
| HTTP routes, workflow schema, and SSE events | `docs/api.md`, with types in `frontend/src/lib/api.ts` |
| What each screen and setting does | `docs/product.md` |
| Install, configure providers, and troubleshoot | `docs/setup.md` |
| Development setup and checks | `CONTRIBUTING.md` |
