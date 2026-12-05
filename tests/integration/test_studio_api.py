from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from content_pipeline.adapters.images.client import GeneratedImage
from content_pipeline.api.dependencies import DuplicateRunTaskError
from content_pipeline.domain.contracts import ResearchSource
from content_pipeline.infrastructure.persistence.database import Database
from content_pipeline.infrastructure.persistence.repositories import RunRepository
from content_pipeline.main import create_app
from content_pipeline.settings import StudioSettings


class FakeTextClient:
    def __init__(self) -> None:
        self.calls = 0

    async def chat(self, model_alias: str, messages: Any) -> Any:
        self.calls += 1
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))]
        )

    async def check_proxy(self) -> None:
        return None

    async def complete(self, model_alias: str, messages: Any) -> Any:
        self.calls += 1
        instruction = messages[0]["content"]
        request = json.loads(messages[1]["content"])
        if "Generate one platform-specific social copy" in instruction:
            content = {
                "caption": f"Complete {request['platforms'][0]['platform']} copy",
                "hashtags": ["one", "two", "three"],
                "cta": None,
            }
        elif "Write one complete social post" in instruction:
            content = {
                "posts": [
                    {
                        "platform": target["platform"],
                        "format": target["format"],
                        "target_chars": target["target_chars"],
                        "text": f"Complete {target['platform']} copy",
                    }
                    for target in request["platforms"]
                ]
            }
        elif "Generate image prompts" in instruction:
            content = {
                "prompts": [
                    {
                        "variant_id": variant["variant_id"],
                        "prompt": "A handmade ceramic cup in warm light",
                    }
                    for variant in request["image_variants"]
                ]
            }
        elif "Synthesize the supplied research snippets" in instruction:
            content = {
                "findings": [
                    {
                        "text": "Evidence from the test source",
                        "source_ids": ["test-source-1"],
                        "inference": False,
                    }
                ]
            }
        else:
            content = {
                "topic": "A ceramic cup",
                "audience": "Design buyers",
                "objective": "Show craftsmanship",
                "key_message": "Made by hand",
                "visual_direction": "Warm studio light",
                "constraints": [],
            }
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=json.dumps(content)))
            ]
        )


class FailOnceTextClient(FakeTextClient):
    def __init__(self) -> None:
        super().__init__()
        self.fail_next = True

    async def complete(self, model_alias: str, messages: Any) -> Any:
        if self.fail_next:
            self.fail_next = False
            raise ValueError("temporary provider failure")
        await asyncio.sleep(0.1)
        return await super().complete(model_alias, messages)


class FakeImageClient:
    def __init__(self) -> None:
        self.calls = 0

    async def generate(
        self, model_alias: str, prompt: str, n: int, size: str
    ) -> list[GeneratedImage]:
        self.calls += 1
        return [GeneratedImage(content=b"fake-png-bytes", crop_applied=False)]


class FakeResearchClient:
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


class FailOnceSquareImageClient(FakeImageClient):
    def __init__(self) -> None:
        super().__init__()
        self.failed = False

    async def generate(
        self, model_alias: str, prompt: str, n: int, size: str
    ) -> list[GeneratedImage]:
        if size == "1024x1024" and not self.failed:
            self.failed = True
            raise RuntimeError("temporary image provider failure")
        return await super().generate(model_alias, prompt, n, size)


def settings_for(tmp_path: Path) -> StudioSettings:
    return StudioSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'studio.db'}",
        artifact_root=str(tmp_path / "artifacts"),
    )


def prepare_schema(settings: StudioSettings) -> None:
    database = Database(settings.database_url)
    asyncio.run(database.create_schema())
    asyncio.run(database.dispose())


def make_app(
    tmp_path: Path,
    text_client: FakeTextClient | None = None,
    image_client: FakeImageClient | None = None,
) -> FastAPI:
    settings = settings_for(tmp_path)
    prepare_schema(settings)
    return create_app(
        settings=settings,
        text_client=text_client or FakeTextClient(),
        image_client=image_client or FakeImageClient(),
        research_client=FakeResearchClient(),
    )


def await_run(client: TestClient, run_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/studio/runs/{run_id}")
        assert response.status_code == 200
        run: dict[str, Any] = response.json()
        if run["status"] in {"succeeded", "failed", "interrupted"}:
            return run
        time.sleep(0.01)
    raise AssertionError("run did not reach a terminal state")


def test_pipeline_metadata_has_seven_ordered_steps_and_safe_fields(tmp_path) -> None:
    with TestClient(make_app(tmp_path)) as client:
        response = client.get("/studio/pipeline")

    assert response.status_code == 200
    pipeline = response.json()
    assert [step["id"] for step in pipeline["steps"]] == [
        "input",
        "research_web",
        "normalize_brief",
        "optimize_input",
        "generate_posts",
        "generate_image_prompts",
        "generate_image",
    ]
    assert [step["position"] for step in pipeline["steps"]] == [1, 2, 3, 4, 5, 6, 7]
    assert "api_key" not in json.dumps(pipeline).lower()
    assert "upstream" not in json.dumps(pipeline).lower()


def test_platform_profiles_are_public_and_run_snapshot_is_resolved(tmp_path) -> None:
    with TestClient(make_app(tmp_path)) as client:
        profiles = client.get("/studio/platforms")
        response = client.post(
            "/studio/runs",
            json={
                "brief": "Launch a handmade cup",
                "platforms": ["instagram"],
                "overrides": {
                    "images_per_platform": 2,
                    "instagram": {"copy": {"max_chars": 1900}},
                },
            },
        )
        run = await_run(client, response.json()["run_id"])

    assert profiles.status_code == 200
    body = profiles.json()
    assert body["platforms"]["instagram"]["copy_config"]["max_chars"] == 1800
    assert "api_key" not in json.dumps(body).lower()
    assert response.status_code == 202
    assert run["status"] == "succeeded", [
        (step["step_id"], step["state"].get("error"))
        for step in run["steps"]
        if step["state"]["status"] == "failed"
    ]
    posts_step = next(
        step for step in run["steps"] if step["step_id"] == "generate_posts"
    )
    assert posts_step["state"]["input"]["platforms"][0]["target_chars"] == 1900
    prompts_step = next(
        step for step in run["steps"] if step["step_id"] == "generate_image_prompts"
    )
    images_step = next(
        step for step in run["steps"] if step["step_id"] == "generate_image"
    )
    assert [
        (item["platform"], item["variant_id"])
        for item in prompts_step["state"]["output"]["prompts"]
    ] == [
        ("instagram", "instagram-default"),
        ("instagram", "instagram-2"),
    ]
    assert [
        (item["platform"], item["variant_id"])
        for item in images_step["state"]["output"]["variants"]
    ] == [
        ("instagram", "instagram-default"),
        ("instagram", "instagram-2"),
    ]


def test_resume_retries_only_failed_platform_copy_branch(tmp_path) -> None:
    class FailInstagramUntilResume(FakeTextClient):
        def __init__(self) -> None:
            super().__init__()
            self.platform_calls: dict[str, int] = {}
            self.prompt_calls = 0
            self.prompt_platform_calls: dict[str, int] = {}
            self.fail_instagram = True

        async def complete(self, model_alias: str, messages: Any) -> Any:
            instruction = messages[0]["content"]
            if "Generate one platform-specific social copy" in instruction:
                platform = json.loads(messages[1]["content"])["platforms"][0][
                    "platform"
                ]
                self.platform_calls[platform] = self.platform_calls.get(platform, 0) + 1
                if platform == "instagram" and self.fail_instagram:
                    raise RuntimeError("transient provider failure")
            elif "Generate image prompts" in instruction:
                self.prompt_calls += 1
                platform = json.loads(messages[1]["content"])["image_variants"][0][
                    "platform"
                ]
                self.prompt_platform_calls[platform] = (
                    self.prompt_platform_calls.get(platform, 0) + 1
                )
            return await super().complete(model_alias, messages)

    text = FailInstagramUntilResume()
    image = FakeImageClient()
    with TestClient(make_app(tmp_path, text_client=text, image_client=image)) as client:
        accepted = client.post(
            "/studio/runs",
            json={
                "brief": "Launch a handmade cup",
                "platforms": ["facebook", "instagram"],
            },
        )
        initial = await_run(client, accepted.json()["run_id"])
        initial_platform_calls = dict(text.platform_calls)
        text.fail_instagram = False
        resumed = client.post(f"/studio/runs/{accepted.json()['run_id']}/resume")
        final = await_run(client, accepted.json()["run_id"])

    assert initial_platform_calls == {"facebook": 1, "instagram": 2}

    assert accepted.status_code == 202
    assert initial["status"] == "failed"
    assert resumed.status_code == 202
    assert final["status"] == "succeeded"
    assert text.platform_calls == {"facebook": 1, "instagram": 3}
    assert text.prompt_calls == 2
    assert text.prompt_platform_calls == {"facebook": 1, "instagram": 1}
    assert image.calls == 2


def test_resume_retries_only_failed_platform_prompt_branch(tmp_path) -> None:
    class FailInstagramPromptUntilResume(FakeTextClient):
        def __init__(self) -> None:
            super().__init__()
            self.prompt_calls: dict[str, int] = {}
            self.fail_instagram = True

        async def complete(self, model_alias: str, messages: Any) -> Any:
            instruction = messages[0]["content"]
            if "Generate image prompts" in instruction:
                platform = json.loads(messages[1]["content"])["image_variants"][0][
                    "platform"
                ]
                self.prompt_calls[platform] = self.prompt_calls.get(platform, 0) + 1
                if platform == "instagram" and self.fail_instagram:
                    raise RuntimeError("temporary prompt failure")
            return await super().complete(model_alias, messages)

    text = FailInstagramPromptUntilResume()
    image = FakeImageClient()
    with TestClient(make_app(tmp_path, text_client=text, image_client=image)) as client:
        accepted = client.post(
            "/studio/runs",
            json={
                "brief": "Launch a handmade cup",
                "platforms": ["facebook", "instagram"],
            },
        )
        initial = await_run(client, accepted.json()["run_id"])
        text.fail_instagram = False
        resumed = client.post(f"/studio/runs/{accepted.json()['run_id']}/resume")
        final = await_run(client, accepted.json()["run_id"])

    assert accepted.status_code == 202
    assert initial["status"] == "failed"
    assert resumed.status_code == 202
    assert final["status"] == "succeeded"
    assert text.prompt_calls == {"facebook": 1, "instagram": 3}
    assert image.calls == 2

    posts = max(
        (step for step in final["steps"] if step["step_id"] == "generate_posts"),
        key=lambda step: step["attempt"],
    )
    assert [post["platform"] for post in posts["state"]["output"]["posts"]] == [
        "facebook",
        "instagram",
    ]


def test_pipeline_config_round_trips_only_registry_config(tmp_path) -> None:
    with TestClient(make_app(tmp_path)) as client:
        initial = client.get("/studio/pipeline/config")
        saved = client.put("/studio/pipeline/config", json={"steps": {}})
        read_back = client.get("/studio/pipeline/config")
        invalid_alias = client.put(
            "/studio/pipeline/config",
            json={"steps": {"normalize_brief": {"model_alias": "attacker"}}},
        )

    assert initial.status_code == 200
    assert saved.status_code == 200
    assert read_back.json() == saved.json()
    assert invalid_alias.status_code == 422


def test_create_run_returns_accepted_then_exposes_ordered_safe_attempts(
    tmp_path,
) -> None:
    with TestClient(make_app(tmp_path)) as client:
        response = client.post("/studio/runs", json={"brief": "Make a handmade cup"})
        run_id = response.json()["run_id"]
        run = await_run(client, run_id)

        assert response.status_code == 202
        assert response.json()["status"] in {"running", "queued"}
        with sqlite3.connect(tmp_path / "studio.db") as connection:
            (pipeline_version,) = connection.execute(
                "SELECT pipeline_version FROM runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        assert pipeline_version == 2
        assert run["run_kind"] == "full"
        assert run["status"] == "succeeded"
        assert all(step["state"]["status"] == "succeeded" for step in run["steps"])
        assert [step["step_id"] for step in run["steps"]] == [
            "input",
            "research_web",
            "normalize_brief",
            "optimize_input",
            "generate_posts",
            "generate_image_prompts",
            "generate_image",
        ]
        serialized = json.dumps(run).lower()
        for forbidden in (
            "config_snapshot",
            "api_key",
            "upstream",
            str(tmp_path),
            "base64",
        ):
            assert forbidden not in serialized
        assert run["steps"][-1]["state"]["output"]["variants"][0]["artifact"][
            "artifact_id"
        ]


def test_version_one_run_snapshot_and_attempts_remain_readable(tmp_path) -> None:
    app = make_app(tmp_path)
    config_snapshot = {"__input__": {"brief": "Legacy campaign"}}
    state = {
        "attempt": 1,
        "status": "succeeded",
        "output": {"brief": "Legacy campaign"},
    }
    with sqlite3.connect(tmp_path / "studio.db") as connection:
        connection.execute(
            "INSERT INTO runs "
            "(run_id, pipeline_version, config_snapshot, run_kind, status) "
            "VALUES (?, ?, ?, ?, ?)",
            ("legacy-v1", 1, json.dumps(config_snapshot), "full", "succeeded"),
        )
        connection.execute(
            "INSERT INTO run_steps (run_id, step_id, position, attempt, state) "
            "VALUES (?, ?, ?, ?, ?)",
            ("legacy-v1", "input", 1, 1, json.dumps(state)),
        )

    with TestClient(app) as client:
        response = client.get("/studio/runs/legacy-v1")

    assert response.status_code == 200
    assert response.json()["brief"] == "Legacy campaign"
    assert response.json()["steps"] == [
        {
            "step_id": "input",
            "attempt": 1,
            "state": {
                "status": "succeeded",
                "input": None,
                "output": {"brief": "Legacy campaign"},
                "error": None,
                "started_at": None,
                "finished_at": None,
            },
            "artifacts": [],
        }
    ]


def test_manual_run_advances_one_step_and_rejects_stale_or_invalid_output(
    tmp_path,
) -> None:
    text = FakeTextClient()
    app = make_app(tmp_path, text)
    scheduled: list[str] = []
    app.state.studio_runtime.coordinator.schedule = lambda run_id, *_: scheduled.append(
        run_id
    )
    with TestClient(app) as client:
        created = client.post(
            "/studio/runs",
            json={"brief": "Original brief", "execution_mode": "manual"},
        )
        run_id = created.json()["run_id"]
        wrong_step = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={"expected_step_id": "normalize_brief"},
        )
        invalid_edit = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={
                "expected_step_id": "input",
                "approved_output": {"brief": "should not be accepted yet"},
            },
        )
        first_step = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={"expected_step_id": "input"},
        )
        duplicate_step = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={"expected_step_id": "input"},
        )
        edited_step = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={
                "expected_step_id": "normalize_brief",
                "approved_output": {"brief": "Edited brief"},
            },
        )
        final_run = client.get(f"/studio/runs/{run_id}").json()

    assert created.status_code == 202
    assert created.json()["status"] == "ready"
    assert wrong_step.status_code == invalid_edit.status_code == 409
    assert duplicate_step.status_code == 409
    assert first_step.status_code == edited_step.status_code == 200
    assert (
        first_step.json()["status"] == edited_step.json()["status"] == "awaiting_review"
    )
    assert final_run["steps"][0]["state"]["output"] == {"brief": "Edited brief"}
    assert final_run["steps"][1]["state"]["input"]["brief"] == "Edited brief"
    assert text.calls == 1
    assert scheduled == []


def test_manual_step_endpoint_rejects_automatic_runs(tmp_path) -> None:
    text = FakeTextClient()
    app = make_app(tmp_path, text)
    scheduled: list[str] = []
    app.state.studio_runtime.coordinator.schedule = lambda run_id, *_: scheduled.append(
        run_id
    )
    with TestClient(app) as client:
        created = client.post("/studio/runs", json={"brief": "Automatic brief"})
        conflict = client.post(
            f"/studio/runs/{created.json()['run_id']}/steps/next",
            json={"expected_step_id": "input"},
        )

    assert created.status_code == 202
    assert conflict.status_code == 409
    assert text.calls == 0
    assert scheduled == [created.json()["run_id"]]


def test_manual_failed_run_retries_through_step_endpoint_only(tmp_path) -> None:
    text = FailOnceTextClient()
    app = make_app(tmp_path, text)
    scheduled: list[str] = []
    app.state.studio_runtime.coordinator.schedule = lambda run_id, *_: scheduled.append(
        run_id
    )
    with TestClient(app) as client:
        created = client.post(
            "/studio/runs",
            json={"brief": "Manual brief", "execution_mode": "manual"},
        )
        run_id = created.json()["run_id"]
        client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={"expected_step_id": "input"},
        )
        failed = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={"expected_step_id": "normalize_brief"},
        )
        resume = client.post(f"/studio/runs/{run_id}/resume")
        retried = client.post(
            f"/studio/runs/{run_id}/steps/next",
            json={"expected_step_id": "normalize_brief"},
        )

    assert failed.status_code == retried.status_code == 200
    assert failed.json()["status"] == "failed"
    assert resume.status_code == 409
    assert retried.json()["status"] == "awaiting_review"
    assert text.calls == 1
    assert scheduled == []


def test_run_and_step_test_inputs_are_strictly_validated(tmp_path) -> None:
    secret = "sk-test-secret-must-not-be-echoed"
    with TestClient(make_app(tmp_path)) as client:
        invalid_run = client.post("/studio/runs", json={"brief": ""})
        unknown_field = client.post(
            "/studio/runs", json={"brief": "Valid brief", "model_alias": "unsafe"}
        )
        secret_field = client.post(
            "/studio/runs", json={"brief": "Valid brief", "api_key": secret}
        )
        invalid_step_test = client.post(
            "/studio/step-tests",
            json={"step_id": "normalize_brief", "input_override": {"wrong": "x"}},
        )
        unknown_step = client.post(
            "/studio/step-tests",
            json={"step_id": "unknown", "input_override": {"brief": "A cup"}},
        )

    assert invalid_run.status_code == 422
    assert unknown_field.status_code == 422
    assert secret_field.status_code == 422
    assert secret not in secret_field.text
    assert invalid_step_test.status_code == 422
    assert unknown_step.status_code == 422


def test_run_detail_restores_safe_content_options(tmp_path) -> None:
    content_options = {
        "platforms": [
            {"platform": "facebook", "format": "feed", "target_chars": 1200},
            {"platform": "instagram", "format": "carousel", "target_chars": 800},
        ],
        "image_variants": [
            {
                "variant_id": "hero",
                "width": 1200,
                "height": 800,
                "layout": "Subject left, clear space for title on right",
                "platform": None,
            }
        ],
    }
    with TestClient(make_app(tmp_path)) as client:
        accepted = client.post(
            "/studio/runs",
            json={"brief": "A handmade cup", "content_options": content_options},
        )
        assert accepted.status_code == 202
        run = await_run(client, accepted.json()["run_id"])

    assert run["brief"] == "A handmade cup"
    assert run["execution_mode"] == "automatic"
    assert run["content_options"] == content_options
    serialized = json.dumps(run).lower()
    assert "config_snapshot" not in serialized
    assert "api_key" not in serialized


def test_content_run_options_reject_invalid_request_before_schedule(tmp_path) -> None:
    text_client = FakeTextClient()
    with TestClient(make_app(tmp_path, text_client)) as client:
        response = client.post(
            "/studio/runs",
            json={
                "brief": "A handmade cup",
                "content_options": {
                    "platforms": [
                        {"platform": "facebook", "format": "feed", "target_chars": 300}
                    ],
                    "image_variants": [],
                },
            },
        )

    assert response.status_code == 422
    assert text_client.calls == 0


def test_step_test_accepts_explicit_and_upstream_input_without_mutating_source(
    tmp_path,
) -> None:
    with TestClient(make_app(tmp_path)) as client:
        full = client.post("/studio/runs", json={"brief": "Build a ceramic cup"})
        source_id = full.json()["run_id"]
        source_before = await_run(client, source_id)
        explicit = client.post(
            "/studio/step-tests",
            json={"step_id": "normalize_brief", "input_override": {"brief": "A cup"}},
        )
        upstream = client.post(
            "/studio/step-tests",
            json={"step_id": "generate_image", "source_run_id": source_id},
        )
        prompt_test = client.post(
            "/studio/step-tests",
            json={"step_id": "generate_image_prompts", "source_run_id": source_id},
        )
        assert prompt_test.status_code == 202
        upstream_run = await_run(client, upstream.json()["run_id"])
        explicit_run = await_run(client, explicit.json()["run_id"])
        prompt_test_run = await_run(client, prompt_test.json()["run_id"])
        source_after = client.get(f"/studio/runs/{source_id}").json()

    assert explicit.status_code == 202
    assert upstream.status_code == 202
    assert explicit_run["run_kind"] == "step_test"
    assert [attempt["step_id"] for attempt in explicit_run["steps"]] == [
        "normalize_brief"
    ]
    assert [attempt["step_id"] for attempt in upstream_run["steps"]] == [
        "generate_image"
    ]
    image_input = upstream_run["steps"][0]["state"]["input"]
    assert image_input == {
        "prompts": [
            {
                "variant_id": "default",
                "prompt": "A handmade ceramic cup in warm light",
                "platform": None,
                "status": "succeeded",
                "attempts": 1,
            }
        ],
        "prompt_failures": [],
        "image_variants": [
            {
                "variant_id": "default",
                "width": 1024,
                "height": 1024,
                "layout": "Square composition",
                "platform": None,
            }
        ],
    }
    prompt_input = prompt_test_run["steps"][0]["state"]["input"]
    assert prompt_input["optimized_brief"]["optimized_brief"]
    assert prompt_input["posts"] == []
    assert prompt_input["image_variants"][0]["variant_id"] == "default"
    assert (
        prompt_test_run["steps"][0]["state"]["output"]["prompts"][0]["variant_id"]
        == "default"
    )
    assert source_after == source_before


def test_resume_returns_conflicts_for_unknown_or_nonfailed_runs(tmp_path) -> None:
    with TestClient(make_app(tmp_path)) as client:
        unknown = client.post("/studio/runs/not-a-run/resume")
        created = client.post("/studio/runs", json={"brief": "A valid brief"})
        completed = await_run(client, created.json()["run_id"])
        conflict = client.post(f"/studio/runs/{completed['run_id']}/resume")

    assert unknown.status_code == 404
    assert conflict.status_code == 409


def test_resume_schedule_conflict_restores_failed_status(tmp_path) -> None:
    app = make_app(tmp_path, FailOnceTextClient())
    with TestClient(app) as client:
        created = client.post("/studio/runs", json={"brief": "A valid brief"})
        run_id = created.json()["run_id"]
        failed = await_run(client, run_id)
        coordinator = app.state.studio_runtime.coordinator

        def reject_schedule(
            conflicting_run_id: str, _start_step_id: str | None = None
        ) -> None:
            raise DuplicateRunTaskError(conflicting_run_id)

        coordinator.schedule = reject_schedule
        conflict = client.post(f"/studio/runs/{run_id}/resume")
        current = client.get(f"/studio/runs/{run_id}").json()

    assert failed["status"] == "failed"
    assert conflict.status_code == 409
    assert current["status"] == "failed"


def test_resume_queues_retry_and_completes_failed_run(tmp_path) -> None:
    text_client = FailOnceTextClient()
    with TestClient(make_app(tmp_path, text_client)) as client:
        created = client.post("/studio/runs", json={"brief": "A valid brief"})
        run_id = created.json()["run_id"]
        failed = await_run(client, run_id)
        resumed = client.post(f"/studio/runs/{run_id}/resume")
        succeeded = await_run(client, run_id)

    assert failed["status"] == "failed"
    assert resumed.status_code == 202
    assert resumed.json()["status"] == "queued"
    assert succeeded["status"] == "succeeded"


def test_failed_image_variant_retries_without_replacing_successful_variant(
    tmp_path,
) -> None:
    options = {
        "platforms": [{"platform": "facebook", "format": "feed", "target_chars": 1200}],
        "image_variants": [
            {
                "variant_id": "hero",
                "width": 1200,
                "height": 800,
                "layout": "Wide",
            },
            {
                "variant_id": "square",
                "width": 1024,
                "height": 1024,
                "layout": "Square",
            },
        ],
    }
    with TestClient(
        make_app(tmp_path, image_client=FailOnceSquareImageClient())
    ) as client:
        created = client.post(
            "/studio/runs",
            json={"brief": "A handmade cup", "content_options": options},
        )
        run_id = created.json()["run_id"]
        failed = await_run(client, run_id)
        first_variants = failed["steps"][-1]["state"]["output"]["variants"]
        hero_artifact = next(
            item["artifact"]["artifact_id"]
            for item in first_variants
            if item["variant_id"] == "hero"
        )
        assert (
            next(
                item["status"]
                for item in first_variants
                if item["variant_id"] == "square"
            )
            == "failed"
        )

        retried = client.post(f"/studio/runs/{run_id}/image-variants/square/retry")

    assert retried.status_code == 200
    retry_variants = retried.json()["steps"][-1]["state"]["output"]["variants"]
    assert retried.json()["status"] == "succeeded"
    assert (
        next(
            item["artifact"]["artifact_id"]
            for item in retry_variants
            if item["variant_id"] == "hero"
        )
        == hero_artifact
    )
    assert (
        next(
            item["status"] for item in retry_variants if item["variant_id"] == "square"
        )
        == "succeeded"
    )


def test_image_retry_rejects_platform_variant_mismatch(tmp_path) -> None:
    class FailTikTokImageOnce(FakeImageClient):
        def __init__(self) -> None:
            super().__init__()
            self.failed = False

        async def generate(
            self, model_alias: str, prompt: str, n: int, size: str
        ) -> list[GeneratedImage]:
            if size == "1024x1536" and not self.failed:
                self.failed = True
                raise RuntimeError("temporary provider failure")
            return await super().generate(model_alias, prompt, n, size)

    image = FailTikTokImageOnce()
    with TestClient(make_app(tmp_path, image_client=image)) as client:
        accepted = client.post(
            "/studio/runs",
            json={
                "brief": "Launch a handmade cup",
                "platforms": ["facebook", "tiktok"],
            },
        )
        run_id = accepted.json()["run_id"]
        run = await_run(client, run_id)
        mismatch = client.post(
            f"/studio/runs/{run_id}/image-variants/"
            "tiktok-default/retry?platform=facebook"
        )
        retry = client.post(
            f"/studio/runs/{run_id}/image-variants/tiktok-default/retry?platform=tiktok"
        )

    assert run["status"] == "failed"
    assert mismatch.status_code == 409
    assert retry.status_code == 200
    assert retry.json()["status"] == "succeeded"
    assert image.calls == 2


def test_step_test_can_select_one_platform_copy_profile(tmp_path) -> None:
    input_override = {
        "optimized_brief": {
            "topic": "A ceramic cup",
            "audience": "Design buyers",
            "objective": "Show craft",
            "key_message": "Made by hand",
            "visual_direction": "Warm light",
            "constraints": [],
            "optimized_brief": "A handmade ceramic cup",
        }
    }
    with TestClient(make_app(tmp_path)) as client:
        accepted = client.post(
            "/studio/step-tests",
            json={
                "step_id": "generate_posts",
                "input_override": input_override,
                "platform": "instagram",
            },
        )
        run = await_run(client, accepted.json()["run_id"])

    assert accepted.status_code == 202
    posts_step = run["steps"][0]
    assert posts_step["state"]["input"]["platforms"] == [
        {"platform": "instagram", "format": "feed", "target_chars": 1800}
    ]
    assert [post["platform"] for post in posts_step["state"]["output"]["posts"]] == [
        "instagram"
    ]


def test_registered_artifact_streams_bytes_and_unknown_id_is_not_found(
    tmp_path,
) -> None:
    with TestClient(make_app(tmp_path)) as client:
        created = client.post("/studio/runs", json={"brief": "A valid brief"})
        run = await_run(client, created.json()["run_id"])
        artifact_id = run["steps"][-1]["state"]["output"]["variants"][0]["artifact"][
            "artifact_id"
        ]
        artifact = client.get(f"/studio/artifacts/{artifact_id}")
        missing = client.get("/studio/artifacts/00000000000000000000000000000000")

    assert artifact.status_code == 200
    assert artifact.content == b"fake-png-bytes"
    assert artifact.headers["content-type"] == "image/png"
    assert missing.status_code == 404


def test_startup_interrupts_prepared_runs_and_running_attempts_without_replay(
    tmp_path,
) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings.database_url)
    text = FakeTextClient()

    async def seed() -> tuple[str, str]:
        await database.create_schema()
        runs = RunRepository(database)
        prepared = await runs.create_run(1, {"steps": {}}, "full")
        running = await runs.create_run(1, {"steps": {}}, "full")
        await runs.save_step_state(
            running.run_id,
            "normalize_brief",
            {
                "attempt": 1,
                "status": "running",
                "input": {"brief": "secret-safe"},
                "started_at": "2026-12-01T00:00:00Z",
            },
            2,
        )
        return prepared.run_id, running.run_id

    prepared_id, running_id = asyncio.run(seed())
    asyncio.run(database.dispose())
    app = create_app(
        settings=settings,
        text_client=text,
        image_client=FakeImageClient(),
        research_client=FakeResearchClient(),
    )
    with TestClient(app) as client:
        prepared = client.get(f"/studio/runs/{prepared_id}").json()
        running = client.get(f"/studio/runs/{running_id}").json()

    assert prepared["status"] == "interrupted"
    assert running["status"] == "interrupted"
    assert running["steps"][0]["state"]["status"] == "interrupted"
    assert text.calls == 0


def test_litellm_health_endpoint_reports_proxy_readiness(tmp_path) -> None:
    with TestClient(make_app(tmp_path)) as client:
        response = client.get("/health/llm")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "litellm"}


def test_litellm_check_endpoint_probes_both_models_without_exposing_outputs(
    tmp_path,
) -> None:
    text = FakeTextClient()
    image = FakeImageClient()
    app = make_app(tmp_path, text_client=text, image_client=image)
    with TestClient(app) as client:
        response = client.post("/health/llm/check", json={})

    assert response.status_code == 200
    assert response.json() == {
        "proxy": "ok",
        "models": {
            "content-text": {"status": "ok", "error": None},
            "content-image": {"status": "ok", "error": None},
        },
    }
    assert text.calls == 1
    assert image.calls == 1


def test_litellm_check_endpoint_rejects_unknown_model_alias(tmp_path) -> None:
    with TestClient(make_app(tmp_path)) as client:
        response = client.post(
            "/health/llm/check", json={"models": ["unexpected-model"]}
        )

    assert response.status_code == 422


def test_litellm_model_failure_is_reported_without_upstream_details(tmp_path) -> None:
    class FailingImageClient(FakeImageClient):
        async def generate(
            self, model_alias: str, prompt: str, n: int, size: str
        ) -> list[GeneratedImage]:
            raise RuntimeError("credential must never be exposed")

    app = make_app(tmp_path, image_client=FailingImageClient())
    with TestClient(app) as client:
        response = client.post("/health/llm/check", json={"models": ["content-image"]})

    assert response.status_code == 200
    assert response.json() == {
        "proxy": "ok",
        "models": {
            "content-image": {
                "status": "error",
                "error": "model_check_failed",
            }
        },
    }
    assert "credential" not in response.text


def test_litellm_proxy_unavailable_returns_service_unavailable(tmp_path) -> None:
    class OfflineTextClient(FakeTextClient):
        async def check_proxy(self) -> None:
            raise RuntimeError("upstream secret")

    app = make_app(tmp_path, text_client=OfflineTextClient())
    with TestClient(app) as client:
        response = client.get("/health/llm")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "service": "litellm"}
