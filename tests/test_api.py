import logging
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import wiseai.api as api_module
from wiseai.images import GeneratedImage
from wiseai.search import SearchResult
from wiseai.settings import Settings


class FakeLLM:
    async def ask(self, question: str, *, system_prompt: str | None = None) -> str:
        return f"Answer: {question}"


class FakeSearch:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        self.queries.append(query)
        return [
            SearchResult(
                title="Example source",
                url="https://example.com/source",
                content=f"Results for {query}; limit {max_results}.",
            )
        ]


class FakeImages:
    async def generate(self, prompt: str) -> GeneratedImage:
        return GeneratedImage(
            url="https://images.example/generated.png",
            b64_json="aGVsbG8=",
            revised_prompt=f"Revised: {prompt}",
        )


def make_client(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, FakeLLM, FakeSearch, FakeImages]:
    llm = FakeLLM()
    search = FakeSearch()
    images = FakeImages()
    monkeypatch.setattr(api_module, "LLMClient", lambda _: llm)
    monkeypatch.setattr(api_module, "WebSearchClient", lambda _: search)
    monkeypatch.setattr(api_module, "ImageGenerator", lambda _: images)
    return TestClient(api_module.create_app(settings)), llm, search, images


def test_swagger_and_openapi_document_all_routes(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(settings, monkeypatch)

    docs = client.get("/docs")
    schema = client.get("/openapi.json").json()

    assert docs.status_code == 200
    assert "swagger-ui" in docs.text
    assert schema["info"]["title"] == "API WiseAI"
    assert set(schema["paths"]) == {
        "/health",
        "/api/v1/qa",
        "/api/v1/search",
        "/api/v1/research",
        "/api/v1/images",
    }
    expected_operations = {
        ("/health", "get"): ("Trạng thái API", "Kiểm tra API đang hoạt động"),
        ("/api/v1/qa", "post"): ("Hỏi đáp", "Đặt câu hỏi cho mô hình văn bản"),
        ("/api/v1/search", "post"): ("Tìm kiếm web", "Tìm thông tin trên web"),
        ("/api/v1/research", "post"): (
            "Nghiên cứu",
            "Tìm nguồn và tổng hợp câu trả lời",
        ),
        ("/api/v1/images", "post"): ("Tạo ảnh", "Tạo một hình ảnh"),
    }
    for (path, method), (tag, summary) in expected_operations.items():
        operation = schema["paths"][path][method]
        assert operation["tags"] == [tag]
        assert operation["summary"] == summary
        assert operation["description"]
    question = schema["components"]["schemas"]["QuestionRequest"]["properties"][
        "question"
    ]
    assert question["title"] == "Câu hỏi"
    assert question["description"].startswith("Câu hỏi gửi đến")
    assert (
        schema["components"]["schemas"]["SearchRequest"]["properties"]["max_results"][
            "maximum"
        ]
        == 10
    )
    assert docs.headers["content-security-policy"]
    assert docs.headers["x-content-type-options"] == "nosniff"


def test_workbench_static_files_do_not_shadow_api_or_docs(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    (tmp_path / "index.html").write_text("<main>Workbench fixture</main>")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app.js").write_text("console.log('workbench');")
    brand = tmp_path / "brand"
    brand.mkdir()
    (brand / "wiseai-mark.svg").write_text("<svg></svg>")
    monkeypatch.setattr(api_module, "WEB_DIR", tmp_path)
    monkeypatch.setattr(api_module, "BRAND_DIR", brand)
    client, _, _, _ = make_client(settings, monkeypatch)

    assert "Workbench fixture" in client.get("/").text
    assert client.get("/assets/app.js").text == "console.log('workbench');"
    assert client.get("/brand/wiseai-mark.svg").text == "<svg></svg>"
    assert client.get("/assets/%2e%2e/index.html").status_code == 404
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/api/v1/qa", json={"question": "hello"}).status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/api/v1/not-a-route").status_code == 404


def test_endpoints_return_typed_results_and_sources(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(settings, monkeypatch)

    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/api/v1/qa", json={"question": "hello"}).json() == {
        "answer": "Answer: hello"
    }
    assert client.post(
        "/api/v1/search", json={"query": "topic", "max_results": 2}
    ).json() == {
        "results": [
            {
                "title": "Example source",
                "url": "https://example.com/source",
                "content": "Results for topic; limit 2.",
            }
        ]
    }
    research = client.post(
        "/api/v1/research", json={"query": "topic", "max_results": 3}
    ).json()
    assert research["answer"].startswith("Answer: Research question: topic")
    assert research["sources"][0]["url"] == "https://example.com/source"
    assert client.post("/api/v1/images", json={"prompt": "a fox"}).json() == {
        "image_url": "https://images.example/generated.png",
        "image_base64": "aGVsbG8=",
        "revised_prompt": "Revised: a fox",
    }


def test_request_validation_rejects_blank_or_oversized_input(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(settings, monkeypatch)

    assert client.post("/api/v1/qa", json={"question": "  "}).status_code == 422
    assert (
        client.post(
            "/api/v1/search", json={"query": "topic", "max_results": 11}
        ).status_code
        == 422
    )
    assert client.post("/api/v1/images", json={"prompt": "x" * 4001}).status_code == 422
    assert (
        client.post(
            "/api/v1/qa", json={"question": "hello", "unexpected": True}
        ).status_code
        == 422
    )


def test_missing_credentials_return_service_unavailable(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(
        replace(
            settings,
            llm_api_key=None,
            search_api_key=None,
            image_api_key=None,
        ),
        monkeypatch,
    )

    assert client.post("/api/v1/qa", json={"question": "hello"}).status_code == 503
    assert client.post("/api/v1/search", json={"query": "topic"}).status_code == 503
    assert client.post("/api/v1/research", json={"query": "topic"}).status_code == 503
    assert client.post("/api/v1/images", json={"prompt": "a fox"}).status_code == 503


def test_image_endpoint_uses_llm_key_fallback(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(replace(settings, image_api_key=None), monkeypatch)

    response = client.post("/api/v1/images", json={"prompt": "a fox"})

    assert response.status_code == 200


def test_request_logs_are_redacted_and_return_request_id(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _, _, _ = make_client(settings, monkeypatch)

    with caplog.at_level(logging.INFO, logger="wiseai.api"):
        response = client.post(
            "/api/v1/qa", json={"question": "private prompt sentinel"}
        )

    request_id = response.headers["x-request-id"]
    assert request_id in caplog.text
    assert "http_request_completed" in caplog.text
    assert "route=/api/v1/qa" in caplog.text
    assert "status=200" in caplog.text
    assert "private prompt sentinel" not in caplog.text


def test_unhandled_errors_are_logged_with_safe_route_and_request_id(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    app = api_module.create_app(settings)

    @app.get("/test-errors/{record_id}")
    async def fail_request(record_id: str) -> None:
        raise RuntimeError("private exception detail")

    client = TestClient(app)
    with caplog.at_level(logging.ERROR, logger="wiseai.api"):
        response = client.get("/test-errors/customer-secret")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error."}
    assert "route=/test-errors/{record_id}" in caplog.text
    assert "customer-secret" not in caplog.text
    assert "error_type=RuntimeError" in caplog.text
    assert response.headers["x-request-id"] in caplog.text
    assert "private exception detail" not in caplog.text


def test_provider_errors_are_sanitized(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    class BrokenLLM:
        async def ask(self, question: str, *, system_prompt: str | None = None) -> str:
            raise RuntimeError("provider secret must not reach the response")

    monkeypatch.setattr(api_module, "LLMClient", lambda _: BrokenLLM())
    client = TestClient(api_module.create_app(settings))

    with caplog.at_level(logging.ERROR, logger="wiseai.api"):
        response = client.post("/api/v1/qa", json={"question": "hello"})

    assert response.status_code == 502
    assert response.json() == {"detail": "The configured provider request failed."}
    assert "provider secret" not in response.text
    assert "operation=llm.ask" in caplog.text
    assert "error_type=RuntimeError" in caplog.text
    assert response.headers["x-request-id"] in caplog.text
    assert "provider secret" not in caplog.text


def test_content_workflow_routes_are_not_exposed(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(settings, monkeypatch)
    schema = client.get("/openapi.json").json()

    assert not any("content-studio" in path for path in schema["paths"])
    assert not any("content-runs" in path for path in schema["paths"])
    assert client.post("/api/v1/content-studio").status_code == 404
    assert client.get("/api/v1/content-runs/example").status_code == 404
    assert client.get("/api/v1/content-runs/example/assets/example").status_code == 404
