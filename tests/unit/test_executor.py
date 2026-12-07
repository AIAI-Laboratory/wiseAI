import asyncio
from collections.abc import Mapping
from typing import Any, cast

import pytest
from pydantic import BaseModel

from content_pipeline.application.pipeline.executor import (
    PipelineExecutor,
    RunAlreadyExecutingError,
    RunExecutionError,
)
from content_pipeline.application.pipeline.service import PipelineService
from content_pipeline.application.steps.definitions import build_default_registry
from content_pipeline.domain.contracts import (
    AnalysisInput,
    ContentRunOptions,
    GenerateImageInput,
    GenerateImagePromptsInput,
    GenerateImagePromptsOutput,
    GeneratePostsInput,
    GeneratePostsOutput,
    ImagePrompt,
    ImageVariantSpec,
    InputBrief,
    NormalizedBrief,
    OptimizedBrief,
    PlatformPost,
    PostTarget,
    ResearchApprovalInput,
    ResearchApprovalOutput,
    ResearchOutput,
)
from content_pipeline.domain.runs import ArtifactRef
from content_pipeline.infrastructure.persistence.repositories import StepAttempt


class Runs:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}
        self.states: dict[str, list[dict[str, Any]]] = {}
        self.stale = ["stale"]

    async def create_run(
        self,
        pipeline_version: int,
        config_snapshot: dict[str, Any],
        run_kind: str,
        status: str = "running",
    ) -> Any:
        run_id = f"run-{len(self.records) + 1}"
        self.records[run_id] = {
            "pipeline_version": pipeline_version,
            "config_snapshot": config_snapshot,
            "run_kind": run_kind,
            "status": status,
        }
        self.states[run_id] = []
        return type("Run", (), {"run_id": run_id})()

    async def save_step_state(
        self, run_id: str, step_id: str, state: dict[str, Any], position: int
    ) -> None:
        record = {"step_id": step_id, "position": position, **state}
        for index, existing in enumerate(self.states[run_id]):
            if (
                existing["step_id"] == step_id
                and existing["attempt"] == state["attempt"]
            ):
                self.states[run_id][index] = record
                break
        else:
            self.states[run_id].append(record)

    async def set_run_status(self, run_id: str, status: str) -> None:
        self.records[run_id]["status"] = status

    async def approve_research(
        self,
        run_id: str,
        research_version: int,
        approved_input: dict[str, Any],
        approved_output: dict[str, Any],
    ) -> bool:
        states = self.states[run_id]
        latest_research = max(
            (item for item in states if item["step_id"] == "research_web"),
            key=lambda item: item["attempt"],
            default=None,
        )
        gate = next(
            (
                item
                for item in states
                if item["step_id"] == "approve_research"
                and item["status"] == "awaiting_approval"
            ),
            None,
        )
        if (
            self.records[run_id]["status"] != "awaiting_approval"
            or latest_research is None
            or latest_research["attempt"] != research_version
            or latest_research["status"] != "succeeded"
            or latest_research["output"] != approved_input.get("research")
            or gate is None
            or gate.get("research_version") != research_version
        ):
            return False
        gate.update(
            {
                "status": "succeeded",
                "input": approved_input,
                "output": approved_output,
            }
        )
        self.records[run_id]["status"] = "running"
        return True

    async def restore_research_approval(
        self, run_id: str, research_version: int
    ) -> bool:
        return False

    async def claim_run_for_regeneration(self, run_id: str) -> bool:
        record = self.records[run_id]
        if record["status"] not in {
            "awaiting_approval",
            "failed",
            "succeeded",
            "interrupted",
        }:
            return False
        record["status"] = "running"
        return True

    async def claim_failed_run(self, run_id: str) -> bool:
        record = self.records[run_id]
        if record["status"] != "failed":
            return False
        record["status"] = "running"
        return True

    async def claim_manual_run(self, run_id: str, expected_status: str) -> bool:
        record = self.records[run_id]
        if (
            expected_status not in {"ready", "awaiting_review", "failed"}
            or record["status"] != expected_status
        ):
            return False
        record["status"] = "running"
        return True

    async def release_failed_run_claim(self, run_id: str) -> bool:
        record = self.records[run_id]
        if record["status"] != "running":
            return False
        record["status"] = "failed"
        return True

    async def get_run(self, run_id: str) -> Any:
        if run_id not in self.records:
            raise KeyError(run_id)
        return type(
            "Run",
            (),
            {
                **self.records[run_id],
                "run_id": run_id,
                "steps": [
                    type(
                        "Attempt",
                        (),
                        {
                            "step_id": item["step_id"],
                            "attempt": item["attempt"],
                            "state": item,
                        },
                    )()
                    for item in self.states[run_id]
                ],
            },
        )()

    async def mark_running_interrupted(self) -> int:
        return len(self.stale)


class Artifacts:
    def __init__(self) -> None:
        self.recorded: list[tuple[str, ArtifactRef]] = []

    async def record(self, run_id: str, artifact_ref: ArtifactRef) -> None:
        self.recorded.append((run_id, artifact_ref))


class Configs:
    async def get_current(self) -> Any:
        return type("Config", (), {"config": {}})()

    async def save(self, config: dict[str, Any]) -> Any:
        return type("Config", (), {"config": config})()


class StatefulSteps:
    def __init__(self, fail_step: str | None = None) -> None:
        self.calls: list[tuple[str, Any, str]] = []
        self.fail_step = fail_step
        self.release: asyncio.Event | None = None
        self.two_image_calls: asyncio.Event | None = None

    def executors(self) -> Mapping[str, Any]:
        async def input_step(
            data: BaseModel, config: BaseModel, context: Any
        ) -> BaseModel:
            self.calls.append(("input", data, context.run_id))
            return data

        async def normalize(
            data: BaseModel, config: BaseModel, context: Any
        ) -> BaseModel:
            self.calls.append(("normalize_brief", data, context.run_id))
            if (
                self.fail_step == "normalize_brief"
                and sum(call[0] == "normalize_brief" for call in self.calls) == 1
            ):
                raise ValueError("invalid structured output")
            return NormalizedBrief(
                topic="topic",
                audience="audience",
                objective="objective",
                key_message="message",
                visual_direction="visual",
                constraints=[],
            )

        async def optimize(
            data: BaseModel, config: BaseModel, context: Any
        ) -> BaseModel:
            self.calls.append(("optimize_input", data, context.run_id))
            return OptimizedBrief(**data.model_dump(), optimized_brief="optimized")

        async def posts(data: BaseModel, config: BaseModel, context: Any) -> BaseModel:
            self.calls.append(("generate_posts", data, context.run_id))
            request = GeneratePostsInput.model_validate(data)
            return GeneratePostsOutput(
                posts=[
                    PlatformPost(
                        platform=target.platform,
                        format=target.format,
                        target_chars=target.target_chars,
                        text=f"Complete {target.platform} post",
                    )
                    for target in request.platforms
                ]
            )

        async def prompts(
            data: BaseModel, config: BaseModel, context: Any
        ) -> BaseModel:
            self.calls.append(("generate_image_prompts", data, context.run_id))
            request = GenerateImagePromptsInput.model_validate(data)
            return GenerateImagePromptsOutput(
                prompts=[
                    ImagePrompt(
                        variant_id=variant.variant_id,
                        prompt=f"{variant.variant_id} prompt",
                    )
                    for variant in request.image_variants
                ]
            )

        async def image(data: BaseModel, config: BaseModel, context: Any) -> BaseModel:
            self.calls.append(("generate_image", data, context.run_id))
            if self.release is not None:
                if (
                    self.two_image_calls is not None
                    and sum(call[0] == "generate_image" for call in self.calls) == 2
                ):
                    self.two_image_calls.set()
                await self.release.wait()
            from content_pipeline.application.steps.definitions import (
                ImageOutput,
                ImageVariantResult,
            )
            from content_pipeline.domain.contracts import GenerateImageInput

            value = GenerateImageInput.model_validate(data)
            return ImageOutput(
                variants=[
                    ImageVariantResult(
                        variant_id=variant.variant_id,
                        width=variant.width,
                        height=variant.height,
                        layout=variant.layout,
                        status="succeeded",
                        prompt=prompt.prompt,
                        artifact=ArtifactRef(
                            artifact_id=f"image-{variant.variant_id}",
                            media_type="image/png",
                        ),
                    )
                    for variant, prompt in zip(
                        value.image_variants, value.prompts, strict=True
                    )
                ]
            )

        async def research(
            data: BaseModel, config: BaseModel, context: Any
        ) -> BaseModel:
            self.calls.append(("research_web", data, context.run_id))
            return ResearchOutput(summary="evidence", sources=[])

        async def approve(
            data: BaseModel, config: BaseModel, context: Any
        ) -> BaseModel:
            self.calls.append(("approve_research", data, context.run_id))
            value = ResearchApprovalInput.model_validate(data)
            return ResearchApprovalOutput(approved=True, research=value.research)

        return {
            "input": input_step,
            "research_web": research,
            "approve_research": approve,
            "normalize_brief": normalize,
            "optimize_input": optimize,
            "generate_posts": posts,
            "generate_image_prompts": prompts,
            "generate_image": image,
        }


def build(
    fail_step: str | None = None,
) -> tuple[PipelineExecutor, Runs, Artifacts, StatefulSteps]:
    runs = Runs()
    artifacts = Artifacts()
    steps = StatefulSteps(fail_step)
    registry = build_default_registry(steps.executors())
    return (
        PipelineExecutor(registry, cast(Any, runs), cast(Any, artifacts)),
        runs,
        artifacts,
        steps,
    )


def test_full_run_pauses_for_research_approval_before_analysis() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    prepared = asyncio.run(service.create_run("brief", {}))
    summary = asyncio.run(service.execute(prepared.run_id))

    assert summary.status == "awaiting_approval"
    assert [call[0] for call in steps.calls] == ["input", "research_web"]
    assert runs.states[prepared.run_id][-1]["step_id"] == "approve_research"
    assert runs.states[prepared.run_id][-1]["status"] == "awaiting_approval"


def test_full_run_executes_in_order_persists_steps_and_registers_image_artifact() -> (
    None
):
    executor, runs, artifacts, steps = build()
    service = PipelineService(executor, runs, Configs())

    options = ContentRunOptions(
        platforms=[
            PostTarget(platform="facebook", format="feed", target_chars=1200),
            PostTarget(platform="instagram", format="carousel", target_chars=1800),
        ],
        image_variants=[
            ImageVariantSpec(
                variant_id="hero",
                width=1200,
                height=800,
                layout="Wide product hero",
            ),
            ImageVariantSpec(
                variant_id="square",
                width=1024,
                height=1024,
                layout="Centered product",
            ),
        ],
    )
    prepared = asyncio.run(service.create_run("brief", {}, content_options=options))
    assert prepared.status == "running"
    assert runs.records[prepared.run_id]["pipeline_version"] == 2
    assert steps.calls == []
    pending = asyncio.run(service.execute(prepared.run_id))
    assert pending.status == "awaiting_approval"
    approved = asyncio.run(service.approve_research(prepared.run_id, 1))
    assert approved.status == "running"
    summary = asyncio.run(service.execute(prepared.run_id, "normalize_brief"))

    assert summary.status == "succeeded"
    assert runs.states[summary.run_id][1]["upstream_versions"] == {
        "input": {"attempt": 1, "version": 1}
    }
    assert [call[0] for call in steps.calls] == [
        "input",
        "research_web",
        "normalize_brief",
        "optimize_input",
        "generate_posts",
        "generate_image_prompts",
        "generate_image",
    ]
    assert [state["position"] for state in runs.states[summary.run_id]] == list(
        range(1, 9)
    )
    prompt_input = next(
        call[1] for call in steps.calls if call[0] == "generate_image_prompts"
    )
    prompt_request = GenerateImagePromptsInput.model_validate(prompt_input)
    assert [post.platform for post in prompt_request.posts] == ["facebook", "instagram"]
    assert [variant.variant_id for variant in prompt_request.image_variants] == [
        "hero",
        "square",
    ]
    image_input = steps.calls[-1][1]
    assert image_input == GenerateImageInput(
        prompts=[
            ImagePrompt(variant_id="hero", prompt="hero prompt"),
            ImagePrompt(variant_id="square", prompt="square prompt"),
        ],
        image_variants=options.image_variants,
    )
    assert artifacts.recorded == [
        (summary.run_id, ArtifactRef(artifact_id="image-hero", media_type="image/png")),
        (
            summary.run_id,
            ArtifactRef(artifact_id="image-square", media_type="image/png"),
        ),
    ]


def test_manual_run_advances_one_step_at_a_time_and_accepts_edited_output() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    ready = asyncio.run(service.create_manual_run("original brief", None, {}))

    assert ready.status == "ready"
    assert steps.calls == []

    paused = asyncio.run(service.advance_manual_run(ready.run_id, "input"))
    assert paused.status == "awaiting_review"
    assert [call[0] for call in steps.calls] == ["input"]

    paused = asyncio.run(
        service.advance_manual_run(
            ready.run_id,
            "research_web",
            approved_output={"brief": "Edited brief"},
        )
    )
    assert paused.status == "awaiting_review"
    assert steps.calls[-1][1] == InputBrief(brief="Edited brief")
    assert runs.states[ready.run_id][0]["output"] == {"brief": "Edited brief"}

    paused = asyncio.run(service.advance_manual_run(ready.run_id, "approve_research"))
    assert paused.status == "awaiting_review"
    paused = asyncio.run(service.advance_manual_run(ready.run_id, "normalize_brief"))
    assert paused.status == "awaiting_review"
    normalized_input = steps.calls[-1][1]
    assert isinstance(normalized_input, AnalysisInput)
    assert normalized_input.idea == InputBrief(brief="Edited brief")
    assert normalized_input.approved_research.approved

    for step_id in (
        "optimize_input",
        "generate_posts",
        "generate_image_prompts",
        "generate_image",
    ):
        paused = asyncio.run(service.advance_manual_run(ready.run_id, step_id))

    assert paused.status == "succeeded"
    assert len(steps.calls) == 8


def test_manual_advance_rejects_wrong_step_without_provider_calls() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    ready = asyncio.run(service.create_manual_run("brief", None, {}))

    with pytest.raises(RunExecutionError):
        asyncio.run(service.advance_manual_run(ready.run_id, "normalize_brief"))

    assert runs.records[ready.run_id]["status"] == "ready"
    assert steps.calls == []


def test_manual_advance_is_atomic() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    ready = asyncio.run(service.create_manual_run("brief", None, {}))

    async def advance_twice() -> tuple[object, object]:
        return await asyncio.gather(
            service.advance_manual_run(ready.run_id, "input"),
            service.advance_manual_run(ready.run_id, "input"),
            return_exceptions=True,
        )

    results = asyncio.run(advance_twice())
    assert sum(not isinstance(result, BaseException) for result in results) == 1
    assert sum(isinstance(result, RunExecutionError) for result in results) == 1
    assert [call[0] for call in steps.calls] == ["input"]
    assert runs.records[ready.run_id]["status"] == "awaiting_review"


def test_manual_retry_retries_failed_step_and_pauses_again() -> None:
    executor, runs, _, steps = build("normalize_brief")
    service = PipelineService(executor, runs, Configs())
    ready = asyncio.run(service.create_manual_run("brief", None, {}))
    asyncio.run(service.advance_manual_run(ready.run_id, "input"))
    asyncio.run(service.advance_manual_run(ready.run_id, "research_web"))
    asyncio.run(service.advance_manual_run(ready.run_id, "approve_research"))

    failed = asyncio.run(service.advance_manual_run(ready.run_id, "normalize_brief"))
    assert failed.status == "failed"

    steps.fail_step = None
    paused = asyncio.run(service.advance_manual_run(ready.run_id, "normalize_brief"))
    assert paused.status == "awaiting_review"
    assert [
        state["attempt"]
        for state in runs.states[ready.run_id]
        if state["step_id"] == "normalize_brief"
    ] == [1, 2]


def test_unhandled_executor_error_marks_run_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executor, runs, _, _ = build()
    service = PipelineService(executor, runs, Configs())
    prepared = asyncio.run(service.create_run("brief", {}))

    async def fail(_run_id: str, _start_step_id: str | None = None) -> None:
        raise RuntimeError("unexpected executor error")

    monkeypatch.setattr(executor, "run", fail)
    with pytest.raises(RuntimeError, match="unexpected executor error"):
        asyncio.run(service.execute(prepared.run_id))

    assert runs.records[prepared.run_id]["status"] == "failed"


def test_failure_stops_then_retries_failed_step() -> None:
    executor, runs, _, steps = build("normalize_brief")
    service = PipelineService(executor, runs, Configs())

    summary = asyncio.run(service.create_run("brief", {}))
    pending = asyncio.run(service.execute(summary.run_id))
    assert pending.status == "awaiting_approval"
    asyncio.run(service.approve_research(summary.run_id, 1))
    summary = asyncio.run(service.execute(summary.run_id, "normalize_brief"))

    failed = [
        state for state in runs.states[summary.run_id] if state["status"] == "failed"
    ]
    assert failed[0]["error"]["code"] == "validation_error"
    assert failed[0]["upstream_versions"] == {
        "input": {"attempt": 1, "version": 1},
        "approve_research": {"attempt": 1, "version": 1},
    }
    assert [
        state["step_id"]
        for state in runs.states[summary.run_id]
        if state["status"] == "skipped"
    ] == [
        "optimize_input",
        "generate_posts",
        "generate_image_prompts",
        "generate_image",
    ]
    steps.fail_step = None
    asyncio.run(service.resume(summary.run_id))
    assert [call[0] for call in steps.calls].count("input") == 1
    assert [call[0] for call in steps.calls].count("normalize_brief") == 2
    assert [
        state["attempt"]
        for state in runs.states[summary.run_id]
        if state["step_id"] == "normalize_brief"
    ] == [1, 2]
    with pytest.raises(RunExecutionError):
        asyncio.run(service.prepare_resume(summary.run_id))


def test_prepare_resume_claims_failed_run_once() -> None:
    executor, runs, _, _ = build("normalize_brief")
    service = PipelineService(executor, runs, Configs())
    prepared = asyncio.run(service.create_run("brief", {}))
    asyncio.run(service.execute(prepared.run_id))
    asyncio.run(service.approve_research(prepared.run_id, 1))
    failed = asyncio.run(service.execute(prepared.run_id, "normalize_brief"))

    assert failed.status == "failed"
    assert asyncio.run(service.prepare_resume(prepared.run_id)) == "normalize_brief"
    assert runs.records[prepared.run_id]["status"] == "running"
    with pytest.raises(RunExecutionError):
        asyncio.run(service.prepare_resume(prepared.run_id))


def test_isolated_step_test_uses_override_without_mutating_source_run() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    runs.records["source"] = {
        "pipeline_version": 1,
        "config_snapshot": {},
        "run_kind": "full",
    }
    runs.states["source"] = []
    input_override = AnalysisInput(
        idea=InputBrief(brief="override"),
        approved_research=ResearchApprovalOutput(
            approved=True,
            research=ResearchOutput(summary="evidence", sources=[]),
        ),
    )

    summary = asyncio.run(
        service.create_step_test(
            "normalize_brief",
            input_override,
            "source",
            {},
        )
    )
    assert summary.status == "running"
    assert steps.calls == []
    summary = asyncio.run(
        service.execute(summary.run_id, start_step_id="normalize_brief")
    )

    assert summary.status == "succeeded"
    assert steps.calls == [("normalize_brief", input_override, summary.run_id)]
    assert runs.states["source"] == []


def test_upstream_image_step_test_uses_variant_prompt_and_dimensions() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    runs.records["source"] = {
        "pipeline_version": 1,
        "config_snapshot": {},
        "run_kind": "full",
    }
    runs.states["source"] = [
        {
            "step_id": "generate_image_prompts",
            "position": 5,
            "status": "succeeded",
            "output": {"prompts": [{"variant_id": "default", "prompt": "prompt one"}]},
            "attempt": 1,
        }
    ]

    summary = asyncio.run(
        service.create_step_test("generate_image", None, "source", {})
    )
    assert summary.status == "running"
    assert steps.calls == []
    summary = asyncio.run(
        service.execute(summary.run_id, start_step_id="generate_image")
    )
    assert summary.status == "succeeded"
    assert steps.calls[0][1] == GenerateImageInput(
        prompts=[ImagePrompt(variant_id="default", prompt="prompt one")],
        image_variants=[
            ImageVariantSpec(
                variant_id="default",
                width=1024,
                height=1024,
                layout="Square composition",
            )
        ],
    )


def test_explicit_image_input_preserves_variant_dimensions() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())
    request = GenerateImageInput(
        prompts=[ImagePrompt(variant_id="default", prompt="explicit")],
        image_variants=[
            ImageVariantSpec(
                variant_id="default", width=512, height=768, layout="Portrait"
            )
        ],
    )
    prepared = asyncio.run(
        service.create_step_test(
            "generate_image",
            request.model_dump(mode="json"),
            None,
            {},
        )
    )
    asyncio.run(service.execute(prepared.run_id, start_step_id="generate_image"))
    assert steps.calls[0][1] == request


def test_different_runs_overlap_and_same_run_is_rejected() -> None:
    async def scenario() -> None:
        executor, runs, _, steps = build()
        steps.release = asyncio.Event()
        steps.two_image_calls = asyncio.Event()
        for run_id in ("r1", "r2"):
            runs.records[run_id] = {
                "pipeline_version": 1,
                "config_snapshot": {},
                "run_kind": "full",
            }
            runs.states[run_id] = [
                {
                    "step_id": "generate_image_prompts",
                    "position": 4,
                    "attempt": 1,
                    "status": "succeeded",
                    "output": {
                        "prompts": [
                            {
                                "variant_id": "default",
                                "prompt": "concurrency prompt",
                            }
                        ]
                    },
                }
            ]
        first = asyncio.create_task(executor.run("r1", start_step_id="generate_image"))
        second = asyncio.create_task(executor.run("r2", start_step_id="generate_image"))
        assert steps.two_image_calls is not None
        await asyncio.wait_for(steps.two_image_calls.wait(), timeout=2)
        with pytest.raises(RunAlreadyExecutingError):
            await executor.run("r1", start_step_id="generate_image")
        steps.release.set()
        await asyncio.gather(first, second)

    asyncio.run(scenario())


def test_stale_running_runs_are_marked_interrupted_without_execution() -> None:
    executor, runs, _, steps = build()
    service = PipelineService(executor, runs, Configs())

    count = asyncio.run(service.mark_stale_runs_interrupted())

    assert count == 1
    assert steps.calls == []


def test_run_step_rejects_stale_downstream_attempt() -> None:
    async def scenario() -> None:
        executor, runs, _, steps = build()
        runs.records["stale"] = {
            "pipeline_version": 2,
            "config_snapshot": {"__input__": {"brief": "cup"}},
            "run_kind": "full",
            "status": "succeeded",
        }
        runs.states["stale"] = [
            {
                "step_id": "input",
                "position": 0,
                "attempt": 1,
                "status": "succeeded",
                "output": {"brief": "cup"},
            },
            {
                "step_id": "research_web",
                "position": 1,
                "attempt": 1,
                "status": "succeeded",
                "output": {"sources": []},
                "upstream_versions": {"input": {"attempt": 1, "version": 1}},
            },
            {
                "step_id": "approve_research",
                "position": 2,
                "attempt": 1,
                "status": "succeeded",
                "output": {"approved": True},
                "upstream_versions": {"research_web": {"attempt": 1, "version": 1}},
            },
            {
                "step_id": "normalize_brief",
                "position": 3,
                "attempt": 1,
                "status": "succeeded",
                "output": {},
                "upstream_versions": {"approve_research": {"attempt": 1, "version": 1}},
            },
            {
                "step_id": "optimize_input",
                "position": 4,
                "attempt": 1,
                "status": "succeeded",
                "output": {},
                "upstream_versions": {"approve_research": {"attempt": 1, "version": 1}},
            },
            {
                "step_id": "generate_posts",
                "position": 5,
                "attempt": 1,
                "status": "succeeded",
                "output": {"posts": []},
                "upstream_versions": {"optimize_input": {"attempt": 1, "version": 1}},
            },
            {
                "step_id": "optimize_input",
                "position": 4,
                "attempt": 2,
                "status": "succeeded",
                "output": {},
                "upstream_versions": {"approve_research": {"attempt": 1, "version": 1}},
            },
        ]
        with pytest.raises(RunExecutionError, match="stale"):
            await executor.run_step("stale", "generate_image_prompts")
        assert steps.calls == []

    asyncio.run(scenario())


def test_upstream_reference_tracks_latest_failed_attempt() -> None:
    executor, _, _, _ = build()
    attempts = [
        StepAttempt("optimize_input", 1, {"status": "succeeded"}),
        StepAttempt("optimize_input", 2, {"status": "failed"}),
    ]
    assert executor._upstream_versions("generate_posts", attempts) == {
        "optimize_input": {"attempt": 2, "version": 1}
    }
