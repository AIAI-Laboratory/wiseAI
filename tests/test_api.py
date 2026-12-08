import base64
import json
import logging
from dataclasses import replace
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import wiseai.api as api_module
from wiseai.api import ContentRunBodyLimitMiddleware
from wiseai.content_runs import MAX_REQUEST_BYTES, ContentRunStore
from wiseai.content_workflow import COPY_SYSTEM_PROMPT, PLAN_SYSTEM_PROMPT
from wiseai.images import GeneratedImage
from wiseai.search import SearchResult
from wiseai.settings import Settings


class FakeLLM:
    async def ask(self, question: str, *, system_prompt: str | None = None) -> str:
        return f"Answer: {question}"


class FakeSearch:
    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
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


class WorkflowLLM:
    def __init__(self) -> None:
        self.system_prompts: list[str | None] = []

    async def ask(self, question: str, *, system_prompt: str | None = None) -> str:
        self.system_prompts.append(system_prompt)
        if system_prompt == PLAN_SYSTEM_PROMPT:
            return json.dumps(
                {
                    "summary": "Reviewable campaign direction",
                    "platform_plans": [
                        {
                            "platform": "Instagram",
                            "angle": "Everyday use",
                            "caption_outline": "Introduce the product without claims.",
                            "call_to_action": "Learn more",
                            "image_concept": "An original still life.",
                            "image_prompt": "A minimal still life with soft daylight.",
                            "claims_for_review": [],
                        },
                        {
                            "platform": "LinkedIn",
                            "angle": "Product introduction",
                            "caption_outline": "Describe the product purpose.",
                            "call_to_action": "Learn more",
                            "image_concept": "An editorial still life.",
                            "image_prompt": "Editorial still life.",
                            "claims_for_review": [],
                        },
                    ],
                    "unresolved_risks": [],
                }
            )
        if system_prompt == COPY_SYSTEM_PROMPT:
            return json.dumps(
                {
                    "platform_copies": [
                        {
                            "platform": platform,
                            "caption": f"Draft for {platform}.",
                            "call_to_action": "Learn more",
                            "hashtags": [],
                        }
                        for platform in ("Instagram", "LinkedIn")
                    ]
                }
            )
        raise AssertionError("Unexpected model operation")


class GeneratedTestImages:
    def __init__(self) -> None:
        image = BytesIO()
        Image.new("RGB", (3, 2), color="green").save(image, format="PNG")
        self.image_base64 = base64.b64encode(image.getvalue()).decode()
        self.prompts: list[str] = []

    async def generate(self, prompt: str) -> GeneratedImage:
        self.prompts.append(prompt)
        return GeneratedImage(None, self.image_base64, prompt)


class FailingGeneratedImages:
    async def generate(self, prompt: str) -> GeneratedImage:
        raise RuntimeError("provider details must not reach the caller")


class InvalidPlanLLM:
    async def ask(self, question: str, *, system_prompt: str | None = None) -> str:
        return '{"unexpected": true}'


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
        "/api/v1/content-runs",
        "/api/v1/content-runs/{run_id}",
        "/api/v1/content-runs/{run_id}/phase-2",
        "/api/v1/content-runs/{run_id}/phase-3",
        "/api/v1/content-runs/{run_id}/assets/{asset_id}",
    }
    expected_operations = {
        ("/health", "get"): ("Trạng thái API", "Kiểm tra API đang hoạt động"),
        ("/api/v1/qa", "post"): ("Mô hình AI", "Đặt câu hỏi cho mô hình văn bản"),
        ("/api/v1/search", "post"): ("Tìm kiếm web", "Tìm thông tin trên web"),
        ("/api/v1/research", "post"): (
            "Nghiên cứu",
            "Tìm nguồn và tổng hợp câu trả lời",
        ),
        ("/api/v1/images", "post"): ("Mô hình AI", "Tạo một hình ảnh"),
        ("/api/v1/content-runs", "post"): (
            "Quy trình nội dung",
            "Giai đoạn 1: Nhập thông tin nội dung",
        ),
        ("/api/v1/content-runs/{run_id}", "get"): (
            "Quy trình nội dung",
            "Xem kết quả lượt xử lý",
        ),
        ("/api/v1/content-runs/{run_id}/phase-2", "post"): (
            "Quy trình nội dung",
            "Giai đoạn 2: Lập kế hoạch sáng tạo",
        ),
        ("/api/v1/content-runs/{run_id}/phase-3", "post"): (
            "Quy trình nội dung",
            "Giai đoạn 3: Tạo nội dung và ảnh",
        ),
        ("/api/v1/content-runs/{run_id}/assets/{asset_id}", "get"): (
            "Quy trình nội dung",
            "Tải ảnh đã lưu",
        ),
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


def test_content_run_persists_session_before_search_and_returns_bundle(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    root = tmp_path / "runs"
    monkeypatch.setattr(api_module, "ContentRunStore", lambda: ContentRunStore(root))

    class InspectSearch:
        async def search(
            self, query: str, *, max_results: int = 5
        ) -> list[SearchResult]:
            run_dirs = list(root.iterdir())
            assert len(run_dirs) == 1
            manifest_path = run_dirs[0] / "phase-1" / "run-manifest.json"
            assert json.loads(manifest_path.read_text())["status"] == "phase_1_running"
            return [
                SearchResult(
                    title="Source",
                    url="https://example.com/product",
                    content="Search excerpt",
                )
            ]

    monkeypatch.setattr(api_module, "WebSearchClient", lambda _: InspectSearch())
    monkeypatch.setattr(api_module, "LLMClient", lambda _: FakeLLM())
    monkeypatch.setattr(api_module, "ImageGenerator", lambda _: FakeImages())
    client = TestClient(api_module.create_app(settings))
    brief = {
        "product_name": "Product",
        "objective": "Introduce the product",
        "platforms": ["Instagram"],
        "post_type": "single_image",
        "audience": "Adults",
        "language": "vi",
        "source_urls": ["https://example.com/user-source"],
    }
    image = BytesIO()
    Image.new("RGB", (2, 2), color="red").save(image, format="PNG")

    response = client.post(
        "/api/v1/content-runs",
        data={"brief": json.dumps(brief)},
        files={"images": ("../../private.png", image.getvalue(), "image/png")},
    )

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "needs_review"
    assert result["sources"][0]["status"] == "search_excerpt_unverified"
    assert result["sources"][1]["status"] == "not_fetched"
    assert result["assets"][0]["metadata_may_be_present"] is True
    phase_dir = root / result["run_id"] / "phase-1"
    assert (phase_dir / "normalized-brief.json").is_file()
    assert (phase_dir / "assets" / result["assets"][0]["path"].split("/")[-1]).is_file()
    assert "private.png" not in result["assets"][0]["path"]

    saved = client.get(f"/api/v1/content-runs/{result['run_id']}")
    assert saved.status_code == 200
    assert saved.json()["sources"] == result["sources"]
    assert saved.json()["brief"]["product_name"] == "Product"


def test_three_phase_content_workflow_persists_reviewed_outputs(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    root = tmp_path / "runs"
    workflow_llm = WorkflowLLM()
    generated_images = GeneratedTestImages()
    monkeypatch.setattr(api_module, "ContentRunStore", lambda: ContentRunStore(root))
    monkeypatch.setattr(api_module, "LLMClient", lambda _: workflow_llm)
    monkeypatch.setattr(api_module, "WebSearchClient", lambda _: FakeSearch())
    monkeypatch.setattr(api_module, "ImageGenerator", lambda _: generated_images)
    client = TestClient(api_module.create_app(settings))
    brief = {
        "product_name": "Product",
        "objective": "Introduce the product",
        "platforms": ["Instagram", "LinkedIn"],
        "post_type": "single_image",
        "audience": "Adults",
        "language": "vi",
    }
    phase_one = client.post(
        "/api/v1/content-runs", data={"brief": json.dumps(brief)}
    ).json()
    run_id = phase_one["run_id"]

    assert (
        client.post(
            f"/api/v1/content-runs/{run_id}/phase-2",
            json={"approve_phase_1": False, "authorize_text_model": True},
        ).status_code
        == 422
    )
    phase_two = client.post(
        f"/api/v1/content-runs/{run_id}/phase-2",
        json={"approve_phase_1": True, "authorize_text_model": True},
    )
    assert phase_two.status_code == 200
    assert phase_two.json()["phase"] == 2
    assert phase_two.json()["status"] == "needs_review"
    assert {
        "No verified product facts were supplied.",
        "No brand guide was supplied.",
        "Platform export requirements are unverified.",
    } <= set(phase_two.json()["creative_plan"]["unresolved_risks"])
    assert phase_two.json()["phase_metadata"]["2"]["model"] == settings.llm_model
    assert phase_two.json()["caller_intent"]["phase_2"]["phase_1_approved"] is True
    assert len(workflow_llm.system_prompts) == 1

    assert (
        client.post(
            f"/api/v1/content-runs/{run_id}/phase-3",
            json={
                "approve_plan": True,
                "authorize_provider_calls": True,
                "image_platforms": ["Unplanned"],
            },
        ).status_code
        == 422
    )
    phase_three = client.post(
        f"/api/v1/content-runs/{run_id}/phase-3",
        json={
            "approve_plan": True,
            "authorize_provider_calls": True,
            "image_platforms": ["Instagram"],
        },
    )

    assert phase_three.status_code == 200
    result = phase_three.json()
    assert result["status"] == "completed"
    assert result["phase_metadata"]["3"]["model"] == settings.llm_model
    assert result["caller_intent"]["phase_3"]["image_platforms"] == ["Instagram"]
    assert result["phase_statuses"] == {
        "1": "needs_review",
        "2": "needs_review",
        "3": "completed",
    }
    assert [copy["platform"] for copy in result["generated_copy"]] == [
        "Instagram",
        "LinkedIn",
    ]
    image_record = result["generated_images"][0]
    assert image_record["status"] == "saved"
    assert image_record["origin"] == "generated"
    assert generated_images.prompts == [
        result["creative_plan"]["platform_plans"][0]["image_prompt"]
    ]

    download = client.get(
        f"/api/v1/content-runs/{run_id}/assets/{image_record['asset_id']}"
    )
    assert download.status_code == 200
    assert download.headers["content-type"] == "image/png"
    assert download.content.startswith(b"\x89PNG")

    saved = client.get(f"/api/v1/content-runs/{run_id}")
    assert saved.json()["generated_copy"] == result["generated_copy"]
    assert saved.json()["generated_images"] == result["generated_images"]


def test_invalid_plan_output_marks_phase_failed_and_preserves_run(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setattr(
        api_module,
        "ContentRunStore",
        lambda: ContentRunStore(tmp_path / "runs"),
    )
    monkeypatch.setattr(api_module, "LLMClient", lambda _: InvalidPlanLLM())
    monkeypatch.setattr(api_module, "WebSearchClient", lambda _: FakeSearch())
    client = TestClient(api_module.create_app(settings))
    brief = {
        "product_name": "Product",
        "objective": "Introduce the product",
        "platforms": ["Instagram"],
        "post_type": "single_image",
        "audience": "Adults",
        "language": "vi",
    }
    created = client.post(
        "/api/v1/content-runs", data={"brief": json.dumps(brief)}
    ).json()
    run_id = created["run_id"]

    response = client.post(
        f"/api/v1/content-runs/{run_id}/phase-2",
        json={"approve_phase_1": True, "authorize_text_model": True},
    )

    assert response.status_code == 502
    assert response.headers["x-content-run-id"] == run_id
    assert "unexpected" not in response.text
    saved = client.get(f"/api/v1/content-runs/{run_id}").json()
    assert saved["phase_statuses"]["1"] == "needs_review"
    assert saved["phase_statuses"]["2"] == "failed"
    assert saved["creative_plan"] is None


def test_image_failure_preserves_generated_copy(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    workflow_llm = WorkflowLLM()
    monkeypatch.setattr(
        api_module,
        "ContentRunStore",
        lambda: ContentRunStore(tmp_path / "runs"),
    )
    monkeypatch.setattr(api_module, "LLMClient", lambda _: workflow_llm)
    monkeypatch.setattr(api_module, "WebSearchClient", lambda _: FakeSearch())
    monkeypatch.setattr(
        api_module, "ImageGenerator", lambda _: FailingGeneratedImages()
    )
    client = TestClient(api_module.create_app(settings))
    brief = {
        "product_name": "Product",
        "objective": "Introduce the product",
        "platforms": ["Instagram", "LinkedIn"],
        "post_type": "single_image",
        "audience": "Adults",
        "language": "vi",
    }
    run = client.post("/api/v1/content-runs", data={"brief": json.dumps(brief)}).json()
    run_id = run["run_id"]
    client.post(
        f"/api/v1/content-runs/{run_id}/phase-2",
        json={"approve_phase_1": True, "authorize_text_model": True},
    )

    response = client.post(
        f"/api/v1/content-runs/{run_id}/phase-3",
        json={
            "approve_plan": True,
            "authorize_provider_calls": True,
            "image_platforms": ["Instagram"],
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "partially_completed"
    assert len(response.json()["generated_copy"]) == 2
    assert response.json()["generated_images"][0]["status"] == "failed"
    assert "provider details" not in response.text
    saved = client.get(f"/api/v1/content-runs/{run_id}").json()
    assert saved["generated_copy"] == response.json()["generated_copy"]
    assert saved["phase_statuses"]["3"] == "partially_completed"


def test_content_run_failure_keeps_retrievable_session(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    root = tmp_path / "runs"
    monkeypatch.setattr(api_module, "ContentRunStore", lambda: ContentRunStore(root))

    class BrokenSearch:
        async def search(
            self, query: str, *, max_results: int = 5
        ) -> list[SearchResult]:
            raise RuntimeError("provider secret")

    monkeypatch.setattr(api_module, "WebSearchClient", lambda _: BrokenSearch())
    monkeypatch.setattr(api_module, "LLMClient", lambda _: FakeLLM())
    monkeypatch.setattr(api_module, "ImageGenerator", lambda _: FakeImages())
    client = TestClient(api_module.create_app(settings))
    brief = {
        "product_name": "Product",
        "objective": "Introduce the product",
        "platforms": ["Instagram"],
        "post_type": "single_image",
        "audience": "Adults",
        "language": "vi",
    }

    response = client.post("/api/v1/content-runs", data={"brief": json.dumps(brief)})

    assert response.status_code == 502
    assert "provider secret" not in response.text
    run_id = response.headers["x-content-run-id"]
    saved = client.get(f"/api/v1/content-runs/{run_id}")
    assert saved.status_code == 200
    assert saved.json()["status"] == "failed"


async def test_content_run_stream_limit_handles_missing_content_length() -> None:
    messages = iter(
        [{"type": "http.request", "body": b"too large", "more_body": False}]
    )
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    async def app(scope, receive, send):
        await receive()

    middleware = ContentRunBodyLimitMiddleware(app, max_bytes=4)
    await middleware(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/content-runs",
            "headers": [],
        },
        receive,
        send,
    )

    assert sent[0]["status"] == 413


async def test_stream_limit_keeps_request_id_header(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api_module, "MAX_REQUEST_BYTES", 4)
    app = api_module.create_app(settings)
    body = (
        b"--boundary\r\n"
        b'Content-Disposition: form-data; name="brief"\r\n\r\n'
        b"{}\r\n--boundary--\r\n"
    )
    messages = iter([{"type": "http.request", "body": body, "more_body": False}])
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/content-runs",
        "raw_path": b"/api/v1/content-runs",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-type", b"multipart/form-data; boundary=boundary")],
        "client": ("test", 123),
        "server": ("test", 80),
        "state": {},
    }
    await app(scope, receive, send)

    response = sent[0]
    assert response["status"] == 413
    assert b"x-request-id" in dict(response["headers"])


def test_content_run_rejects_declared_oversized_request(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _, _ = make_client(settings, monkeypatch)

    response = client.post(
        "/api/v1/content-runs",
        content=b"",
        headers={"content-length": str(MAX_REQUEST_BYTES + 1)},
    )

    assert response.status_code == 413
    assert response.headers["x-request-id"]


def test_invalid_content_brief_does_not_create_a_run(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    root = tmp_path / "runs"
    monkeypatch.setattr(api_module, "ContentRunStore", lambda: ContentRunStore(root))
    client, _, _, _ = make_client(settings, monkeypatch)

    response = client.post(
        "/api/v1/content-runs", data={"brief": json.dumps({"product_name": "X"})}
    )

    assert response.status_code == 422
    assert not root.exists()
