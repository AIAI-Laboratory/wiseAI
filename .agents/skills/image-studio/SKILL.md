---
name: image-studio
description: Use when installing, starting, stopping, updating, troubleshooting, running from source, or calling the local Image Studio API; CKEY image and text requests may incur charges.
---

# Image Studio

Image Studio is a local React/FastAPI app backed by CKEY's OpenAI-compatible gateway at `https://api.xah.io/v1` by default. Image generation/editing uses the gateway's Images endpoints; prompt improvement uses Chat Completions. The app has no local model engine. Prompts and selected input images are sent to CKEY for generation, editing, Improve or Auto-improve.

## Read first

| To find | Read |
|---|---|
| CKEY key, endpoint, model configuration and troubleshooting | `docs/setup.md` |
| Local routes and request fields | `docs/api.md` |
| Probe models without modifying `.env` | `docs/ckey-model-test.md` |
| Screens and settings | `docs/product.md` |
| Architecture, local data, security | `docs/architecture.md` |
| Local HTTP routes | `docs/api.md` |
| CKEY provider contract | `docs/provider-ckey.md` |
| Running from source and checks | `CONTRIBUTING.md` |
| Project-wide security, verification and Git boundaries | `RULES.md` |

## Commands

Run from the repository root:

```sh
./studio setup
./studio start
./studio stop
./studio status
./studio logs
./studio open
```

`./studio logs` follows output and does not exit. Use `./studio status` for a one-shot local status check.

On first setup, `./studio setup` creates an ignored `.env` from `.env.example` and exits. The user adds `CKEY_API_KEY` to that file locally, then runs setup again. Never ask the user to paste the key into chat or a frontend field. The app status endpoint checks only whether a key is configured; it does not call CKEY.

After every code change, run the relevant checks and rebuild/recreate the local Docker app from the current project source with `docker compose up -d --build`, then verify it with `./studio status` (or the app's local status endpoint). Do not claim the running app contains the change until this succeeds.

Before `setup`, `start`, `stop`, or any Docker operation that recreates/restarts the app, check for active runs; restarting the app interrupts work. If any run is active, do not interrupt it silently: report the active run and ask the user to wait or explicitly approve interruption. Do not start a real image request as a health check.

## Paid and external requests

Generation, image edits, Remove background, Improve and Auto-improve call CKEY and may incur charges. Make such a request only when the user explicitly asks for that action. Do not use a real API call to verify a code change; use unit tests or a mock response. Never log the API key or include it in tool output.

CKEY documents an OpenAI-compatible base URL and model-specific request contracts. Use the configured model IDs from the user's CKEY account. Text-to-image is verified with the current model; `/images/edits` (including Remove background) is not yet verified. Multi-image edits are disabled by default and require `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` only after its contract confirms repeated `image` fields. Do not claim the selected model works for a route without a live check or explicit provider evidence.

## Run from source

Follow `CONTRIBUTING.md`. Keep `CKEY_API_KEY` in the backend environment; never expose it through Vite variables or frontend code. Use `STUDIO_APP_DIR` to isolate development app data.

## Checks

- Frontend: `npm run build` in `frontend/`.
- Backend: `python -m unittest discover -s tests -v` in `backend/`.
- For UI changes, check light and dark themes when the app is available.
- Update docs when behavior or setup changes.

Generated images should stay in this repository's ignored `outputs/` directory. Do not generate or save project images in home folders, `/tmp` or other locations unless the user explicitly asks.

No Qwen weights, ComfyUI, launchd service or local GPU are required by this project.
