from __future__ import annotations

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from content_pipeline.adapters.artifacts.filesystem import FilesystemArtifactStore
from content_pipeline.adapters.images.client import ImageEditUnavailableError
from content_pipeline.api.dependencies import get_runtime
from content_pipeline.api.image_edits import router
from content_pipeline.infrastructure.persistence.database import Database


def image_bytes(format: str = "PNG", size: tuple[int, int] = (3, 3)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, "red").save(buffer, format=format)
    return buffer.getvalue()


class FakeImageEditsClient:
    def __init__(self, result: bytes) -> None:
        self.result = result
        self.calls: list[tuple[bytes, str, str, str]] = []
        self.error: Exception | None = None

    async def edit_image(
        self, image: bytes, media_type: str, prompt: str, mode: str
    ) -> bytes:
        self.calls.append((image, media_type, prompt, mode))
        if self.error:
            raise self.error
        return self.result


@pytest.fixture
def setup(tmp_path):
    app = FastAPI()
    app.include_router(router)
    store = FilesystemArtifactStore(tmp_path / "artifacts")
    database = Database(f"sqlite+aiosqlite:///{tmp_path / 'studio.db'}")
    asyncio.run(database.create_schema())
    app.dependency_overrides[get_runtime] = lambda: SimpleNamespace(
        artifact_store=store, database=database
    )
    backend = FakeImageEditsClient(image_bytes("WEBP"))
    app.state.image_edits_client = backend
    with TestClient(app) as client:
        yield client, backend, app
    asyncio.run(database.dispose())


def post_image(client, data: bytes, mode: str = "edit", prompt: str = "Change color"):
    return client.post(
        "/studio/image-edits",
        data={"prompt": prompt, "mode": mode},
        files={"image": ("untrusted.txt", data, "text/plain")},
    )


@pytest.mark.parametrize("mode", ["reference", "edit"])
@pytest.mark.parametrize(
    "format,media_type",
    [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")],
)
def test_edit_passes_image_and_mode_and_persists_output(
    setup, mode, format, media_type
):
    client, backend, _ = setup
    source = image_bytes(format)
    response = post_image(client, source, mode)
    assert response.status_code == 200
    assert backend.calls == [(source, media_type, "Change color", mode)]
    result = response.json()
    assert result["media_type"] == "image/webp"
    retrieved = client.get(f"/studio/image-edits/{result['artifact_id']}")
    assert retrieved.status_code == 200
    assert retrieved.headers["content-type"] == "image/webp"
    assert retrieved.content == backend.result


def test_image_history_lists_source_and_result(setup):
    client, _, _ = setup
    source = image_bytes()
    response = post_image(client, source, "reference", "Use this style")
    assert response.status_code == 200
    history = client.get("/studio/image-edits").json()
    assert history["items"][0]["artifact_id"] == response.json()["artifact_id"]
    assert history["items"][0]["mode"] == "reference"
    assert history["items"][0]["prompt"] == "Use this style"
    source_id = history["items"][0]["source_artifact_id"]
    assert client.get(f"/studio/image-edits/{source_id}").content == source


@pytest.mark.parametrize(
    "data", [b"", b"not an image", image_bytes()[:40], image_bytes("GIF")]
)
def test_rejects_invalid_or_unsupported_images(setup, data):
    client, backend, _ = setup
    response = post_image(client, data)
    assert response.status_code == 422
    assert not backend.calls


def test_rejects_image_above_byte_limit(setup):
    client, backend, _ = setup
    response = post_image(client, b"x" * (10 * 1024 * 1024 + 1))
    assert response.status_code == 413
    assert not backend.calls


def test_rejects_image_above_pixel_limit(setup):
    client, backend, _ = setup
    response = post_image(client, image_bytes(size=(5000, 5000)))
    assert response.status_code == 422
    assert not backend.calls


@pytest.mark.parametrize("mode,prompt", [("other", "hello"), ("edit", "   ")])
def test_rejects_invalid_fields(setup, mode, prompt):
    client, backend, _ = setup
    response = post_image(client, image_bytes(), mode, prompt)
    assert response.status_code == 422
    assert not backend.calls


def test_upstream_failure_is_sanitized(setup):
    client, backend, _ = setup
    backend.error = RuntimeError("secret provider token")
    response = post_image(client, image_bytes())
    assert response.status_code == 502
    assert "secret provider token" not in response.text


def test_unavailable_edit_route_is_reported(setup):
    client, backend, _ = setup
    backend.error = ImageEditUnavailableError("provider-specific details")
    response = post_image(client, image_bytes())
    assert response.status_code == 501
    assert "provider-specific details" not in response.text


def test_invalid_upstream_image_is_rejected(setup):
    client, backend, _ = setup
    backend.result = b"not an image"
    response = post_image(client, image_bytes())
    assert response.status_code == 502


def test_missing_backend_is_unavailable(setup):
    client, _, app = setup
    del app.state.image_edits_client
    assert post_image(client, image_bytes()).status_code == 503


@pytest.mark.parametrize("artifact_id", ["invalid", "0" * 32, "a" * 31 + "G"])
def test_invalid_or_missing_artifact_returns_not_found(setup, artifact_id):
    client, _, _ = setup
    assert client.get(f"/studio/image-edits/{artifact_id}").status_code == 404
