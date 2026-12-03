# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM python:3.12-slim AS build
WORKDIR /build
COPY --from=uv /uv /usr/local/bin/uv
COPY docker/litellm/requirements.txt ./requirements.txt
RUN python -m venv /opt/venv && \
    uv pip install --python /opt/venv/bin/python --no-cache -r requirements.txt

FROM python:3.12-slim AS runtime
WORKDIR /app
RUN groupadd --system --gid 10001 litellmapp && \
    useradd --system --uid 10001 --gid litellmapp --no-create-home litellmapp
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 4000
ENTRYPOINT ["litellm"]
