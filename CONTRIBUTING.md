# Contributing

Thanks for helping with Image Studio. Read [the architecture overview](docs/architecture.md) first. This project keeps the local UI, storage and workflow runner and uses CKEY's OpenAI-compatible API for image generation and text prompt improvement.

## Run from source

Install the backend requirements and start the API server. Set `CKEY_API_KEY` in your shell environment using your normal secret-management method; do not put it in frontend variables or source files. Export the app's CKEY values from `.env` into this shell before starting the API server; do not print or copy the key into project files. For example, in a private shell session: `set -a; source ../.env; set +a`.

```sh
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
STUDIO_APP_DIR=/tmp/image-studio-dev \
STUDIO_DEFAULT_FOLDER="$(cd .. && pwd)/outputs" \
STUDIO_ALLOWED_ROOTS="$(cd .. && pwd)" \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 4748 --reload
```

In another terminal, start the frontend:

```sh
cd frontend
npm ci
STUDIO_API=http://127.0.0.1:4748 npm run dev
```

Open `http://localhost:5173`. `STUDIO_APP_DIR` isolates the development SQLite database, uploads, thumbnails and trash. `STUDIO_DEFAULT_FOLDER` and `STUDIO_ALLOWED_ROOTS` keep generated images in this project's `outputs/`. The API key remains in the backend environment.

## Check changes

- Run `npm run build` in `frontend/` for TypeScript checking and the production bundle.
- Run `python -m unittest discover -s tests -v` in `backend/` for local unit tests.
- Do not make a real CKEY request as a test unless the user explicitly approves the potentially billable call. Use mocked API responses for automated tests.
- Check both light and dark themes for user-visible UI changes.
- Update the docs when behavior or configuration changes.
- After every code change, run the relevant checks, then rebuild/recreate the local app from the current project source with `docker compose up -d --build` and verify with `./studio status`. Do not report deployment as complete unless the container/app status check succeeds.
- Before any command that can restart/recreate the app (`./studio setup`, `./studio start`, `./studio stop`, or Docker Compose recreation), inspect active runs. If one or more runs are queued or running, warn the user and wait for explicit approval before interrupting them.

## Where things go

| To change | Edit |
|---|---|
| A screen | `frontend/src/pages/` |
| Workflow canvas | `frontend/src/flow/` |
| Prompt composer and settings | `frontend/src/components/composer/` |
| Shared API types and client | `frontend/src/lib/api.ts` |
| HTTP route or request validation | `backend/app/api.py` |
| Workflow scheduling, run persistence or cancellation | `backend/app/executor.py` |
| CKEY Images/Chat Completions request mapping and transport | `backend/app/ckey_api.py` and `backend/app/image_requests.py` |
| File access, image normalization, PNG metadata or trash | `backend/app/files.py` |
| Project defaults | `.env.example`, `backend/app/config.py` and `docker-compose.yml` |
| Provider contract and model probes | `docs/provider-ckey.md`, `docs/ckey-model-test.md` |
| Local app commands | `studio` |

## Send a change

1. Fork the repository and create a branch.
2. Keep each pull request to one topic.
3. Describe the user-visible change and how you checked it. Add a screenshot for UI changes.
