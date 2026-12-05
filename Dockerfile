# syntax=docker/dockerfile:1

FROM node:22.16.0-alpine3.22 AS frontend-build
WORKDIR /build
COPY web/package.json web/package-lock.json ./web/
COPY public ./public
WORKDIR /build/web
RUN npm ci
COPY web/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM python:3.12-slim AS build
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

FROM python:3.12-slim AS runtime
WORKDIR /app
RUN groupadd --system --gid 10001 app && \
    useradd --system --uid 10001 --gid app --no-create-home app && \
    mkdir /data && chown 10001:10001 /data
COPY --from=build /app/.venv /app/.venv
COPY alembic.ini ./alembic.ini
COPY alembic ./alembic
COPY config ./config
COPY prompts ./prompts
COPY --from=frontend-build /build/web/dist ./web/dist
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDIO_DATABASE_URL=sqlite+aiosqlite:////data/studio.db \
    STUDIO_ARTIFACT_ROOT=/data/artifacts
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn content_pipeline.main:app --host 0.0.0.0 --port 8000"]
