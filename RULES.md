# Project rules

## Scope

- The application is local-first for UI, workflow state and saved files. Image generation/editing and prompt improvement use CKEY's OpenAI-compatible gateway. Do not reintroduce ComfyUI, local model downloads or local inference without an explicit product decision.
- Keep the API key server-side in the ignored `.env` file or backend environment. Never put credentials in frontend code, tracked files, logs, screenshots or tool output.
- Prompts and selected reference images are sent to CKEY for generation, editing, Improve and Auto-improve. Requests may incur charges. Do not make real provider calls during implementation or verification unless the user explicitly approves the call.

## App lifecycle and data safety

- Use `./studio` for setup, start, stop, status, logs and open. `./studio logs` follows output and does not exit.
- Check for active runs before `setup`, `start` or `stop`; restarting the app interrupts work.
- Preserve the user's database, uploads, generated images, folders and runtime data. Never delete user files or model directories unless the user has explicitly authorized the exact paths to remove.
- New generated images must be saved under this repository's ignored `outputs/` folder by default. Do not save new project images in home folders, `/tmp` or other paths unless the user explicitly asks.
- This app does not use local model files. Do not install model weights or GPU services as part of ordinary setup.

## Verification

- Frontend changes: run `npm run build` in `frontend/` when dependencies are available.
- Backend changes: run `python -m unittest discover -s tests -v` in `backend/`; use mocked provider responses for API behavior.
- Do not claim a build or integration check passed if it was not run. Report unavailable dependencies or other verification limits.
- Update the relevant `docs/` files when behavior, setup or configuration changes.

## Git and change management

- Preserve existing user changes. Do not stash, reset, commit, push, change remotes or rewrite history unless requested.
- Keep changes focused and follow the existing code organization in `docs/architecture.md` and `CONTRIBUTING.md`.
