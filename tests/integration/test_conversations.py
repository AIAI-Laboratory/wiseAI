import asyncio
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from content_pipeline.api.studio import (
    ConversationRunRequest,
    create_conversation_run,
)
from content_pipeline.application.conversations.deletion import (
    ConversationDeletionService,
)
from content_pipeline.domain.contracts import ResearchSource
from content_pipeline.infrastructure.persistence.database import Database
from content_pipeline.infrastructure.persistence.models import (
    ArtifactDeletionModel,
    ArtifactModel,
    ChatMessageModel,
    ConversationActionModel,
    ConversationEventModel,
    ConversationModel,
    ImageGenerationModel,
    ImageRequestModel,
    RunModel,
    RunStepModel,
)
from content_pipeline.main import create_app
from content_pipeline.settings import StudioSettings


class FakeText:
    def __init__(self) -> None:
        self.calls: list[Any] = []

    async def chat(self, model_alias: str, messages: Any) -> Any:
        self.calls.append((model_alias, list(messages)))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Phản hồi"))]
        )

    async def complete(self, model_alias: str, messages: Any) -> Any:
        raise AssertionError("Pipeline should not run during chat")


class FakeImage:
    async def generate(self, model_alias: str, prompt: str, n: int, size: str) -> Any:
        raise AssertionError("Image generation should not run during chat")


class FakeResearch:
    async def search(self, query: str, limit: int) -> list[ResearchSource]:
        return [
            ResearchSource(
                source_id="test-source-1",
                title="Test source",
                url="https://example.test/research",
                excerpt="A test-only research excerpt.",
                retrieved_at="2026-12-05T00:00:00Z",
            )
        ]


def make_app(tmp_path: Path, text: FakeText):
    settings = StudioSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'studio.db'}",
        artifact_root=str(tmp_path / "artifacts"),
    )
    database = Database(settings.database_url)
    asyncio.run(database.create_schema())
    asyncio.run(database.dispose())
    return create_app(
        settings=settings,
        text_client=text,
        image_client=FakeImage(),
        research_client=FakeResearch(),
    )


def test_chat_uses_previous_turns_and_survives_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    with TestClient(make_app(tmp_path, text)) as client:
        conversation = client.post("/studio/conversations", json={}).json()
        conversation_id = conversation["id"]
        first = client.post(
            f"/studio/conversations/{conversation_id}/messages",
            json={"content": "Chào"},
        )
        second = client.post(
            f"/studio/conversations/{conversation_id}/messages",
            json={"content": "Tiếp"},
        )
        assert first.status_code == second.status_code == 200
        assert text.calls[-1] == (
            "content-text",
            [
                {"role": "user", "content": "Chào"},
                {"role": "assistant", "content": "Phản hồi"},
                {"role": "user", "content": "Tiếp"},
            ],
        )
    with TestClient(make_app(tmp_path, text)) as client:
        messages = client.get(
            f"/studio/conversations/{conversation_id}/messages"
        ).json()
        assert [item["content"] for item in messages["items"]] == [
            "Chào",
            "Phản hồi",
            "Tiếp",
            "Phản hồi",
        ]
        assert (
            client.get("/studio/conversations").json()["items"][0]["id"]
            == conversation_id
        )
        assert client.get("/studio/runs").json()["items"] == []


def test_chat_rejects_empty_or_unknown_conversation(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    with TestClient(make_app(tmp_path, FakeText())) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        assert (
            client.post(
                f"/studio/conversations/{conversation_id}/messages",
                json={"content": "  "},
            ).status_code
            == 422
        )
        assert client.get("/studio/conversations/missing/messages").status_code == 404
        assert (
            client.post(
                "/studio/conversations/missing/messages", json={"content": "Hi"}
            ).status_code
            == 404
        )


def test_failed_chat_is_visible_but_not_reused_as_context(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    app = make_app(tmp_path, text)
    original_chat = text.chat

    async def fail(model_alias, messages):
        raise ValueError("provider secret")

    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        text.chat = fail
        response = client.post(
            f"/studio/conversations/{conversation_id}/messages",
            json={"content": "Thất bại"},
        )
        assert response.status_code == 502
        assert "provider secret" not in response.text
        assert (
            client.get(f"/studio/conversations/{conversation_id}/messages").json()[
                "items"
            ][0]["status"]
            == "failed"
        )
        text.chat = original_chat
        assert (
            client.post(
                f"/studio/conversations/{conversation_id}/messages",
                json={"content": "Thử lại"},
            ).status_code
            == 200
        )
        assert text.calls[-1][1] == [{"role": "user", "content": "Thử lại"}]


def test_timeline_pagination_and_chat_idempotency(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    with TestClient(make_app(tmp_path, text)) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        other = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/messages"
        payload = {"client_request_id": "request-1", "content": "Xin chào"}
        first = client.post(url, json=payload)
        second = client.post(url, json=payload)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        assert len(text.calls) == 1
        assert client.post(url, json={**payload, "content": "Khác"}).status_code == 409
        with sqlite3.connect(tmp_path / "studio.db") as connection:
            connection.execute(
                "UPDATE conversation_events SET created_at = '2026-01-01 00:00:00'"
            )
        page = client.get(
            f"/studio/conversations/{conversation_id}/events", params={"limit": 1}
        ).json()
        next_page = client.get(
            f"/studio/conversations/{conversation_id}/events",
            params={"after_id": page["next_after_id"], "limit": 1},
        ).json()
        assert page["items"][0]["data"]["content"] == "Xin chào"
        assert next_page["items"][0]["data"]["content"] == "Phản hồi"
        assert next_page["items"][0]["id"] > page["items"][0]["id"]
        assert next_page["next_after_id"] is None
        assert (
            client.get(
                f"/studio/conversations/{conversation_id}/events", params={"limit": 0}
            ).status_code
            == 422
        )
        assert client.get(f"/studio/conversations/{other}/events").json()["items"] == []
        assert client.get("/studio/conversations/missing/events").status_code == 404


def test_conversation_run_retries_do_not_create_another_run(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    with TestClient(make_app(tmp_path, FakeText())) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/runs"
        payload = {
            "client_request_id": "run-key",
            "brief": "Hello",
            "config_overrides": {},
        }
        first = client.post(url, json=payload)
        second = client.post(url, json=payload)
        assert first.status_code == second.status_code == 202
        assert first.json()["run_id"] == second.json()["run_id"]
        assert (
            client.post(url, json={**payload, "brief": "Different"}).status_code == 409
        )
        assert (
            client.post("/studio/conversations/missing/runs", json=payload).status_code
            == 404
        )
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert [event["kind"] for event in events["items"]] == ["run"]
        assert events["items"][0]["data"]["run_id"] == first.json()["run_id"]


def test_conversation_run_idempotency_includes_content_options(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    monkeypatch.setattr(
        app.state.studio_runtime.coordinator, "schedule", lambda *_: None
    )
    content_options = {
        "platforms": [{"platform": "facebook", "format": "feed", "target_chars": 1200}],
        "image_variants": [
            {"variant_id": "hero", "width": 1024, "height": 1024, "layout": "Hero"}
        ],
    }
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/runs"
        payload = {
            "client_request_id": "options-key",
            "brief": "Hello",
            "config_overrides": {},
            "content_options": content_options,
        }

        first = client.post(url, json=payload)
        repeated = client.post(url, json=payload)
        changed = client.post(
            url,
            json={
                **payload,
                "content_options": {
                    **content_options,
                    "platforms": [
                        {"platform": "facebook", "format": "feed", "target_chars": 900}
                    ],
                },
            },
        )

    assert first.status_code == repeated.status_code == 202
    assert first.json()["run_id"] == repeated.json()["run_id"]
    assert changed.status_code == 409


def test_manual_conversation_run_is_ready_without_scheduling(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    app = make_app(tmp_path, text)
    scheduled: list[str] = []
    monkeypatch.setattr(
        app.state.studio_runtime.coordinator,
        "schedule",
        lambda run_id, *_: scheduled.append(run_id),
    )
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/runs"
        payload = {
            "client_request_id": "manual-run-key",
            "brief": "A manual brief",
            "config_overrides": {},
            "execution_mode": "manual",
        }
        created = client.post(url, json=payload)
        repeated = client.post(url, json=payload)
        detail = client.get(f"/studio/runs/{created.json()['run_id']}").json()

    assert created.status_code == repeated.status_code == 202
    assert created.json()["status"] == repeated.json()["status"] == "ready"
    assert created.json()["run_id"] == repeated.json()["run_id"]
    assert detail["execution_mode"] == "manual"
    assert detail["status"] == "ready"
    assert text.calls == []
    assert scheduled == []


def test_failed_image_request_retains_source_and_does_not_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    calls = []

    async def fail(image, media_type, prompt):
        calls.append((image, media_type, prompt))
        raise RuntimeError("secret provider key")

    app.state.image_generation_client.generate_from_reference = fail
    buffer = BytesIO()
    Image.new("RGB", (3, 3), "red").save(buffer, format="PNG")
    source = buffer.getvalue()
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/image-requests"
        fields = {"client_request_id": "image-key", "prompt": "Create image"}

        def send(data=fields):
            return client.post(url, data=data, files={"image": ("image.png", source)})

        first = send()
        assert first.status_code == send().status_code == 502
        assert "secret provider key" not in first.text
        assert calls == [(source, "image/png", "Create image")]
        assert send({**fields, "prompt": "different"}).status_code == 409
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        item = events["items"][0]["data"]
        assert item["status"] == "failed"
        assert item["result_artifact_id"] is None
        assert (
            client.get(
                f"/studio/image-generations/{item['source_artifact_id']}"
            ).content
            == source
        )


def test_chat_and_event_roll_back_together(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    app = make_app(tmp_path, text)
    with sqlite3.connect(tmp_path / "studio.db") as connection:
        connection.execute(
            "CREATE TRIGGER reject_event BEFORE INSERT ON conversation_events "
            "BEGIN SELECT RAISE(ABORT, 'reject event'); END"
        )
    with TestClient(app, raise_server_exceptions=False) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        response = client.post(
            f"/studio/conversations/{conversation_id}/messages",
            json={"client_request_id": "one", "content": "Hello"},
        )
        assert response.status_code == 500
        messages = client.get(f"/studio/conversations/{conversation_id}/messages")
        assert messages.json() == {"items": []}
        assert not text.calls


def test_concurrent_chat_retry_across_app_instances_calls_provider_once(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    started = threading.Event()
    release = threading.Event()
    text = FakeText()
    original_chat = text.chat

    async def blocking_chat(model_alias, messages):
        started.set()
        await asyncio.to_thread(release.wait, 3)
        return await original_chat(model_alias, messages)

    text.chat = blocking_chat
    app1 = make_app(tmp_path, text)
    app2 = make_app(tmp_path, text)
    with TestClient(app1) as first, TestClient(app2) as second:
        conversation_id = first.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/messages"
        payload = {"client_request_id": "concurrent", "content": "Hello"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            running = pool.submit(first.post, url, json=payload)
            try:
                assert started.wait(3)
                retry = second.post(url, json=payload)
                assert retry.status_code == 200
                assert retry.json()["user"]["status"] == "pending"
            finally:
                release.set()
            assert running.result(timeout=3).status_code == 200
        assert len(text.calls) == 1
        events = first.get(f"/studio/conversations/{conversation_id}/events").json()
        assert len(events["items"]) == 2


def test_pending_actions_are_interrupted_on_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    with sqlite3.connect(tmp_path / "studio.db") as connection:
        connection.execute("INSERT INTO conversations (id, title) VALUES ('c', 'old')")
        connection.execute(
            "INSERT INTO chat_messages (conversation_id, role, content, status) "
            "VALUES ('c', 'user', 'waiting', 'pending')"
        )
        connection.execute(
            "INSERT INTO image_requests (id, prompt, mode, status) "
            "VALUES ('i', 'p', 'edit', 'pending')"
        )
        connection.execute(
            "INSERT INTO conversation_events (conversation_id, kind, reference_id) "
            "VALUES ('c', 'chat', '1'), ('c', 'image', 'i')"
        )
    with TestClient(app) as client:
        events = client.get("/studio/conversations/c/events").json()["items"]
        assert [event["data"]["status"] for event in events] == [
            "interrupted",
            "interrupted",
        ]


def test_image_generation_is_retrievable_and_regenerates_as_new_output(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "blue").save(buffer, format="PNG")
    source = buffer.getvalue()
    calls = []

    async def generate(image, media_type, prompt):
        calls.append((image, media_type, prompt))
        return source

    app.state.image_generation_client.generate_from_reference = generate
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/image-requests"
        payload = {"client_request_id": "first-request", "prompt": "Create blue"}

        def send(data):
            return client.post(
                url, data=data, files={"image": ("source.png", source, "image/png")}
            )

        first = send(payload)
        assert first.status_code == 200
        image = first.json()
        assert image["status"] == "succeeded"
        assert "mode" not in image
        assert (
            client.get(
                f"/studio/image-generations/{image['result_artifact_id']}"
            ).content
            == source
        )
        assert (
            client.get(
                f"/studio/image-generations/{image['source_artifact_id']}"
            ).content
            == source
        )
        retry = send(payload)
        assert retry.json()["id"] == image["id"]
        regenerated = send(
            {"client_request_id": "regenerate-request", "prompt": "Create blue"}
        ).json()
        assert regenerated["id"] != image["id"]
        assert regenerated["result_artifact_id"] != image["result_artifact_id"]
        assert calls == [
            (source, "image/png", "Create blue"),
            (source, "image/png", "Create blue"),
        ]
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert len(events["items"]) == 2
        conflict = client.post(
            f"/studio/conversations/{conversation_id}/messages",
            json={"client_request_id": "first-request", "content": "hello"},
        )
        assert conflict.status_code == 409


def test_image_validation_and_missing_conversation_do_not_save_artifacts(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    fields = {"client_request_id": "k", "prompt": "p"}
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        invalid = client.post(
            f"/studio/conversations/{conversation_id}/image-requests",
            data=fields,
            files={"image": ("invalid.png", b"not an image")},
        )
        missing = client.post(
            "/studio/conversations/missing/image-requests",
            data=fields,
            files={"image": ("invalid.png", b"not an image")},
        )
        assert invalid.status_code == 422
        assert missing.status_code == 404
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert events["items"] == []
        assert not (tmp_path / "artifacts").exists()


@pytest.mark.parametrize("kind", ["run", "image"])
def test_link_transaction_failure_does_not_start_work(tmp_path, monkeypatch, kind):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    app = make_app(tmp_path, text)
    with sqlite3.connect(tmp_path / "studio.db") as connection:
        connection.execute(
            "CREATE TRIGGER reject_event BEFORE INSERT ON conversation_events "
            "BEGIN SELECT RAISE(ABORT, 'reject event'); END"
        )
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "red").save(buffer, format="PNG")
    with TestClient(app, raise_server_exceptions=False) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        if kind == "run":
            response = client.post(
                f"/studio/conversations/{conversation_id}/runs",
                json={"client_request_id": "k", "brief": "hello"},
            )
        else:
            response = client.post(
                f"/studio/conversations/{conversation_id}/image-requests",
                data={"client_request_id": "k", "prompt": "p"},
                files={"image": ("source.png", buffer.getvalue(), "image/png")},
            )
        assert response.status_code == 500
        assert (
            client.get(f"/studio/conversations/{conversation_id}/events").json()[
                "items"
            ]
            == []
        )
        assert client.get("/studio/runs").json()["items"] == []
        assert not (tmp_path / "artifacts").exists()
        assert not text.calls


def test_chat_timeout_retry_keeps_failed_message_without_second_call(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    calls = 0

    async def timeout(model_alias, messages):
        nonlocal calls
        calls += 1
        raise TimeoutError("secret timeout")

    text.chat = timeout
    with TestClient(make_app(tmp_path, text)) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/messages"
        payload = {"client_request_id": "timeout", "content": "hello"}
        first = client.post(url, json=payload)
        retry = client.post(url, json=payload)
        assert first.status_code == retry.status_code == 502
        assert "secret timeout" not in first.text
        assert calls == 1
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert [item["data"]["status"] for item in events["items"]] == ["failed"]


def test_run_scheduling_failure_records_interrupted(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())

    def fail_schedule(run_id):
        raise RuntimeError("scheduler unavailable")

    monkeypatch.setattr(app.state.studio_runtime.coordinator, "schedule", fail_schedule)
    with TestClient(app, raise_server_exceptions=False) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/runs"
        payload = {"client_request_id": "schedule", "brief": "hello"}
        assert client.post(url, json=payload).status_code == 500
        retry = client.post(url, json=payload)
        assert retry.status_code == 202
        assert retry.json()["status"] == "interrupted"
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert events["items"][0]["data"]["status"] == "interrupted"


@pytest.mark.parametrize("restarted", [False, True])
def test_source_storage_failure_retries_same_event_atomically(
    tmp_path, monkeypatch, restarted
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    store = app.state.studio_runtime.artifact_store
    original_save = store.save
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "red").save(buffer, format="PNG")
    source = buffer.getvalue()
    calls = []

    def fail_save(*args):
        raise OSError("secret filesystem path")

    async def generate_from_reference(image, media_type, prompt):
        calls.append(image)
        return source

    app.state.image_generation_client.generate_from_reference = generate_from_reference
    monkeypatch.setattr(store, "save", fail_save)
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        url = f"/studio/conversations/{conversation_id}/image-requests"
        fields = {"client_request_id": "key", "prompt": "p"}

        def send():
            return client.post(url, data=fields, files={"image": ("a.png", source)})

        failed = send()
        assert failed.status_code == 503
        assert "secret filesystem path" not in failed.text
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert events["items"][0]["data"]["status"] == "failed"
        assert events["items"][0]["data"]["source_artifact_id"] is None
        image_id = events["items"][0]["data"]["id"]
        event_id = events["items"][0]["id"]
        conflict = client.post(
            url,
            data={**fields, "prompt": "different"},
            files={"image": ("a.png", source)},
        )
        assert conflict.status_code == 409
        assert calls == []
        if restarted:
            with sqlite3.connect(tmp_path / "studio.db") as connection:
                connection.execute(
                    "UPDATE image_requests SET status = 'interrupted', "
                    "error = NULL, error_status = NULL WHERE id = ?",
                    (image_id,),
                )
        started = threading.Event()
        release = threading.Event()

        def delayed_save(*args):
            started.set()
            release.wait(3)
            return original_save(*args)

        monkeypatch.setattr(store, "save", delayed_save)
        with ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(send)
            try:
                assert started.wait(3)
                duplicate = send()
                assert duplicate.status_code == 200
                assert duplicate.json()["id"] == image_id
                assert duplicate.json()["status"] == "pending"
            finally:
                release.set()
            retry = running.result(timeout=3)
        assert retry.status_code == 200
        assert retry.json()["status"] == "succeeded"
        assert retry.json()["id"] == image_id
        events = client.get(f"/studio/conversations/{conversation_id}/events").json()
        assert [event["id"] for event in events["items"]] == [event_id]
        assert events["items"][0]["data"]["status"] == "succeeded"
        assert calls == [source]


def test_run_commit_finishes_and_schedules_after_request_cancellation(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    with sqlite3.connect(tmp_path / "studio.db") as connection:
        connection.execute("INSERT INTO conversations (id, title) VALUES ('c', 'old')")
    runtime = app.state.studio_runtime
    original_commit = AsyncSession.commit

    async def scenario():
        committed = asyncio.Event()
        release = asyncio.Event()
        scheduled = asyncio.Event()

        async def delayed_commit(session):
            await original_commit(session)
            committed.set()
            await release.wait()

        async def execute(run_id, start_step_id=None):
            scheduled.set()

        monkeypatch.setattr(AsyncSession, "commit", delayed_commit)
        monkeypatch.setattr(runtime.pipeline, "execute", execute)
        task = asyncio.create_task(
            create_conversation_run(
                "c",
                ConversationRunRequest(client_request_id="key", brief="hello"),
                runtime,
            )
        )
        await asyncio.wait_for(committed.wait(), timeout=3)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.wait_for(scheduled.wait(), timeout=3)
        await runtime.coordinator.shutdown()
        await runtime.database.dispose()

    asyncio.run(scenario())
    with sqlite3.connect(tmp_path / "studio.db") as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM conversation_events WHERE kind = 'run'"
        ).fetchone() == (1,)


def test_conversation_deletion_removes_linked_rows_and_only_unshared_artifacts(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    app = make_app(tmp_path, FakeText())
    runtime = app.state.studio_runtime
    store = runtime.artifact_store
    run_artifact = store.save("run", b"run", "image/png")
    image_source = store.save("image", b"source", "image/png")
    image_result = store.save("image", b"result", "image/png")
    unrelated_artifact = store.save("other", b"other", "image/png")

    async def seed():
        async with runtime.database.session() as session:
            session.add_all(
                [
                    ConversationModel(id="deleted", title="Delete me"),
                    ConversationModel(id="kept", title="Keep me"),
                    RunModel(
                        run_id="linked",
                        pipeline_version=1,
                        config_snapshot={},
                        run_kind="manual",
                        status="succeeded",
                    ),
                    RunModel(
                        run_id="unrelated",
                        pipeline_version=1,
                        config_snapshot={},
                        run_kind="manual",
                        status="succeeded",
                    ),
                    RunStepModel(
                        run_id="linked",
                        step_id="generate_image",
                        position=1,
                        attempt=1,
                        state={"artifact_id": run_artifact.artifact_id},
                    ),
                    ArtifactModel(
                        artifact_id=run_artifact.artifact_id,
                        run_id="linked",
                        media_type="image/png",
                    ),
                    ArtifactModel(
                        artifact_id=unrelated_artifact.artifact_id,
                        run_id="unrelated",
                        media_type="image/png",
                    ),
                    ChatMessageModel(
                        id=100, conversation_id="deleted", role="user", content="x"
                    ),
                    ConversationActionModel(
                        conversation_id="deleted",
                        client_request_id="chat-action",
                        kind="chat",
                        payload_hash="hash",
                        reference_id="100",
                    ),
                    ConversationEventModel(
                        conversation_id="deleted", kind="chat", reference_id="100"
                    ),
                    ConversationEventModel(
                        conversation_id="deleted", kind="run", reference_id="linked"
                    ),
                    ImageRequestModel(
                        id="image-request",
                        prompt="draw",
                        mode="reference",
                        source_artifact_id=image_source.artifact_id,
                        source_media_type="image/png",
                        result_artifact_id=image_result.artifact_id,
                        result_media_type="image/png",
                        status="succeeded",
                    ),
                    ConversationEventModel(
                        conversation_id="deleted",
                        kind="image",
                        reference_id="image-request",
                    ),
                    ImageGenerationModel(
                        artifact_id=image_result.artifact_id,
                        media_type="image/png",
                        source_artifact_id=image_source.artifact_id,
                        source_media_type="image/png",
                        prompt="draw",
                        mode="reference",
                    ),
                    ImageGenerationModel(
                        artifact_id=unrelated_artifact.artifact_id,
                        media_type="image/png",
                        source_artifact_id=image_source.artifact_id,
                        source_media_type="image/png",
                        prompt="retain shared source",
                        mode="reference",
                    ),
                ]
            )
            await session.commit()

    asyncio.run(seed())
    service = ConversationDeletionService(runtime.database, store)
    asyncio.run(service.delete("deleted"))

    async def assert_deleted():
        async with runtime.database.session() as session:
            assert await session.get(ConversationModel, "deleted") is None
            assert await session.get(ConversationModel, "kept") is not None
            assert await session.get(RunModel, "linked") is None
            assert await session.get(RunModel, "unrelated") is not None
            assert await session.get(ArtifactModel, run_artifact.artifact_id) is None
            assert (
                await session.get(ArtifactModel, unrelated_artifact.artifact_id)
                is not None
            )
            assert await session.get(ImageRequestModel, "image-request") is None
            assert (
                await session.get(ImageGenerationModel, image_result.artifact_id)
                is None
            )
            assert await session.get(ChatMessageModel, 100) is None
            assert (
                await session.get(ArtifactDeletionModel, run_artifact.artifact_id)
                is None
            )

    asyncio.run(assert_deleted())
    with pytest.raises(KeyError):
        store.open(run_artifact.artifact_id)
    with pytest.raises(KeyError):
        store.open(image_result.artifact_id)
    with store.open(image_source.artifact_id)[0] as source:
        assert source.read() == b"source"
    with store.open(unrelated_artifact.artifact_id)[0] as other:
        assert other.read() == b"other"


@pytest.mark.parametrize("status", ["queued", "running"])
def test_conversation_deletion_rejects_active_runs_without_mutation(tmp_path, status):
    app = make_app(tmp_path, FakeText())
    runtime = app.state.studio_runtime

    async def seed():
        async with runtime.database.session() as session:
            session.add_all(
                [
                    ConversationModel(id="active", title="Active"),
                    RunModel(
                        run_id="running",
                        pipeline_version=1,
                        config_snapshot={},
                        run_kind="manual",
                        status=status,
                    ),
                    ConversationEventModel(
                        conversation_id="active", kind="run", reference_id="running"
                    ),
                ]
            )
            await session.commit()

    with TestClient(app) as client:
        asyncio.run(seed())
        assert client.delete("/studio/conversations/active").status_code == 409
        assert client.delete("/studio/conversations/missing").status_code == 404

    async def assert_unchanged():
        async with runtime.database.session() as session:
            assert await session.get(ConversationModel, "active") is not None
            assert await session.get(RunModel, "running") is not None

    asyncio.run(assert_unchanged())


def test_conversation_delete_route_returns_no_content(tmp_path):
    app = make_app(tmp_path, FakeText())
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]
        response = client.delete(f"/studio/conversations/{conversation_id}")
        assert response.status_code == 204
        assert response.content == b""
        assert (
            client.get(f"/studio/conversations/{conversation_id}/messages").status_code
            == 404
        )


@pytest.mark.parametrize("kind", ["chat", "image"])
def test_conversation_deletion_rejects_pending_operations_without_mutation(
    tmp_path, kind
):
    app = make_app(tmp_path, FakeText())
    runtime = app.state.studio_runtime
    image = runtime.artifact_store.save("image-generations", b"pending", "image/png")

    async def seed():
        async with runtime.database.session() as session:
            session.add(ConversationModel(id="pending", title="Pending"))
            if kind == "chat":
                session.add(
                    ChatMessageModel(
                        conversation_id="pending",
                        role="user",
                        content="pending",
                        status="pending",
                    )
                )
            else:
                session.add_all(
                    [
                        ImageRequestModel(
                            id="pending-image",
                            prompt="pending",
                            mode="reference",
                            status="pending",
                            source_artifact_id=image.artifact_id,
                            source_media_type="image/png",
                        ),
                        ConversationEventModel(
                            conversation_id="pending",
                            kind="image",
                            reference_id="pending-image",
                        ),
                    ]
                )
            await session.commit()

    async def assert_unchanged():
        async with runtime.database.session() as session:
            assert await session.get(ConversationModel, "pending") is not None
            if kind == "chat":
                assert await session.get(ChatMessageModel, 1) is not None
            else:
                assert await session.get(ImageRequestModel, "pending-image") is not None
        with runtime.artifact_store.open(image.artifact_id)[0] as stored:
            assert stored.read() == b"pending"

    with TestClient(app) as client:
        asyncio.run(seed())
        assert client.delete("/studio/conversations/pending").status_code == 409
    asyncio.run(assert_unchanged())


def test_deleting_conversation_rejects_new_chat_and_run_before_work(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")
    text = FakeText()
    app = make_app(tmp_path, text)
    with TestClient(app) as client:
        conversation_id = client.post("/studio/conversations", json={}).json()["id"]

        async def claim():
            async with app.state.studio_runtime.database.session() as session:
                conversation = await session.get(ConversationModel, conversation_id)
                conversation.deleting = True
                await session.commit()

        asyncio.run(claim())
        chat = client.post(
            f"/studio/conversations/{conversation_id}/messages",
            json={"content": "Hello"},
        )
        run = client.post(
            f"/studio/conversations/{conversation_id}/runs",
            json={"brief": "Create", "client_request_id": "deleting-run"},
        )
        assert chat.status_code == run.status_code == 409
        assert not text.calls
        buffer = BytesIO()
        Image.new("RGB", (2, 2), "red").save(buffer, format="PNG")
        image_calls = []

        async def generate(*args):
            image_calls.append(args)

        app.state.image_generation_client.generate_from_reference = generate
        image_request = client.post(
            f"/studio/conversations/{conversation_id}/image-requests",
            data={"prompt": "Create", "client_request_id": "deleting-image"},
            files={"image": ("source.png", buffer.getvalue(), "image/png")},
        )
        assert image_request.status_code == 409
        assert not image_calls
        assert (
            client.get(f"/studio/conversations/{conversation_id}/events").json()[
                "items"
            ]
            == []
        )


def test_conversation_deletion_retries_outbox_after_artifact_failure(tmp_path):
    app = make_app(tmp_path, FakeText())
    runtime = app.state.studio_runtime
    store = runtime.artifact_store
    artifact = store.save("run", b"pending", "image/png")

    async def seed():
        async with runtime.database.session() as session:
            session.add_all(
                [
                    ConversationModel(id="retry", title="Retry"),
                    RunModel(
                        run_id="retry-run",
                        pipeline_version=1,
                        config_snapshot={},
                        run_kind="manual",
                        status="succeeded",
                    ),
                    ArtifactModel(
                        artifact_id=artifact.artifact_id,
                        run_id="retry-run",
                        media_type="image/png",
                    ),
                    ConversationEventModel(
                        conversation_id="retry",
                        kind="run",
                        reference_id="retry-run",
                    ),
                ]
            )
            await session.commit()

    asyncio.run(seed())
    service = ConversationDeletionService(runtime.database, store)
    original_delete = store.delete

    def fail_once(artifact_id):
        raise OSError("filesystem unavailable")

    store.delete = fail_once
    asyncio.run(service.delete("retry"))

    async def assert_pending():
        async with runtime.database.session() as session:
            assert (
                await session.get(ArtifactDeletionModel, artifact.artifact_id)
                is not None
            )

    asyncio.run(assert_pending())
    store.delete = original_delete
    assert asyncio.run(service.cleanup_pending_artifacts()) == 1
    assert asyncio.run(service.cleanup_pending_artifacts()) == 0
    with pytest.raises(KeyError):
        store.open(artifact.artifact_id)
