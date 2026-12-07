from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from content_pipeline.main import create_app
from content_pipeline.settings import StudioSettings


def make_client(frontend_dist: Path) -> TestClient:
    return TestClient(
        create_app(
            settings=StudioSettings(
                database_url="sqlite+aiosqlite:///:memory:",
                artifact_root=str(frontend_dist.parent / "artifacts"),
            ),
            frontend_dist=frontend_dist,
        )
    )


def test_built_frontend_and_assets_are_served_from_api_app(tmp_path: Path) -> None:
    frontend_dist = tmp_path / "dist"
    assets_dir = frontend_dist / "assets"
    assets_dir.mkdir(parents=True)
    (frontend_dist / "index.html").write_text("<main>Studio preview</main>")
    (assets_dir / "app.css").write_text(".preview { color: navy; }")
    client = make_client(frontend_dist)
    try:
        page = client.get("/")
        asset = client.get("/assets/app.css")
    finally:
        client.close()

    assert page.status_code == 200
    assert "Studio preview" in page.text
    assert asset.status_code == 200
    assert ".preview" in asset.text


def test_frontend_does_not_shadow_api_docs_or_health_routes(tmp_path: Path) -> None:
    frontend_dist = tmp_path / "dist"
    frontend_dist.mkdir()
    (frontend_dist / "index.html").write_text("<main>Studio preview</main>")
    client = make_client(frontend_dist)
    try:
        docs = client.get("/docs")
        schema = client.get("/openapi.json")
        health = client.get("/health")
        pipeline = client.get("/studio/pipeline")
    finally:
        client.close()

    assert docs.status_code == 200
    assert "Swagger UI" in docs.text
    assert schema.status_code == 200
    assert "paths" in schema.json()
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert pipeline.status_code == 200
    assert pipeline.json()["steps"]


def test_missing_api_route_does_not_return_frontend_index(tmp_path: Path) -> None:
    frontend_dist = tmp_path / "dist"
    frontend_dist.mkdir()
    (frontend_dist / "index.html").write_text("<main>Studio preview</main>")
    client = make_client(frontend_dist)
    try:
        response = client.get("/studio/not-a-route")
    finally:
        client.close()

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "Studio preview" not in response.text


def test_api_remains_available_without_frontend_build(tmp_path: Path) -> None:
    client = make_client(tmp_path / "missing-dist")
    try:
        page = client.get("/")
        health = client.get("/health")
    finally:
        client.close()

    assert page.status_code == 404
    assert health.status_code == 200


def test_cors_allows_local_vite_but_rejects_other_browser_origins(
    tmp_path: Path,
) -> None:
    client = make_client(tmp_path / "missing-dist")
    try:
        allowed = client.options(
            "/studio/runs",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        rejected = client.options(
            "/studio/runs",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "POST",
            },
        )
    finally:
        client.close()

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert rejected.status_code == 400
    assert "access-control-allow-origin" not in rejected.headers


def test_default_frontend_path_uses_current_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend_dist = tmp_path / "web" / "dist"
    assets_dir = frontend_dist / "assets"
    assets_dir.mkdir(parents=True)
    (frontend_dist / "index.html").write_text("<main>Docker preview</main>")
    platform_config = Path.cwd() / "config" / "platforms.yaml"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "smoke-test")
    client = TestClient(
        create_app(
            settings=StudioSettings(
                database_url="sqlite+aiosqlite:///:memory:",
                artifact_root=str(tmp_path / "artifacts"),
                platform_config_path=str(platform_config),
            )
        )
    )
    try:
        page = client.get("/")
    finally:
        client.close()

    assert page.status_code == 200
    assert "Docker preview" in page.text
