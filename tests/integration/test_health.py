from fastapi.testclient import TestClient

from content_pipeline.main import app


def test_health_returns_ok_without_proxy_connection():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
