import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

from content_pipeline.application.pipeline.executor import (
    PipelineExecutor,
    RunAlreadyExecutingError,
    RunExecutionError,
)
from content_pipeline.application.pipeline.inputs import validate_step_input
from content_pipeline.application.steps.base import ArtifactWriter
from content_pipeline.application.steps.registry import StepRegistry
from content_pipeline.domain.contracts import (
    ContentRunOptions,
    InputBrief,
    PostTarget,
    ResearchApprovalInput,
    ResearchApprovalOutput,
    ResearchOutput,
)
from content_pipeline.domain.runs import ArtifactRef
from content_pipeline.domain.workflow import WORKFLOW_NODE_BY_ID, WorkflowNodeId
from content_pipeline.infrastructure.persistence.repositories import (
    PipelineConfig,
    RunRecord,
    StepAttempt,
)


class RunServiceRepository(Protocol):
    async def create_run(
        self,
        pipeline_version: int,
        config_snapshot: dict[str, Any],
        run_kind: str,
        status: str = "running",
    ) -> RunRecord: ...

    async def get_run(self, run_id: str) -> RunRecord: ...

    async def approve_research(
        self,
        run_id: str,
        research_version: int,
        approved_input: dict[str, Any],
        approved_output: dict[str, Any],
    ) -> bool: ...

    async def restore_research_approval(
        self, run_id: str, research_version: int
    ) -> bool: ...

    async def claim_run_for_regeneration(self, run_id: str) -> bool: ...

    async def claim_manual_run(self, run_id: str, expected_status: str) -> bool: ...

    async def claim_failed_run(self, run_id: str) -> bool: ...
    async def release_failed_run_claim(self, run_id: str) -> bool: ...
    async def set_run_status(self, run_id: str, status: str) -> None: ...
    async def save_step_state(
        self, run_id: str, step_id: str, state: dict[str, Any], position: int
    ) -> None: ...
    async def mark_running_interrupted(self) -> int: ...


class PipelineConfigSource(Protocol):
    async def get_current(self) -> PipelineConfig: ...
    async def save(self, config: dict[str, Any]) -> PipelineConfig: ...


class ArtifactRecorder(Protocol):
    async def record(self, run_id: str, artifact_ref: ArtifactRef) -> None: ...


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    status: str
    run_kind: str


class PipelineService:
    def __init__(
        self,
        executor: PipelineExecutor,
        runs: RunServiceRepository,
        configs: PipelineConfigSource,
        platform_config: Any | None = None,
        artifact_writer: ArtifactWriter | None = None,
        artifact_recorder: ArtifactRecorder | None = None,
    ) -> None:
        self._executor = executor
        self._runs = runs
        self._configs = configs
        self._platform_config = platform_config
        self._artifact_writer = artifact_writer
        self._artifact_recorder = artifact_recorder

    def validate_config(
        self, step_configs: Mapping[str, object]
    ) -> dict[str, dict[str, object]]:
        definitions = {
            definition.step_id: definition
            for definition in self._executor.registry.pipeline().steps
        }
        if step_configs.keys() - definitions.keys():
            raise ValueError("unknown step configuration")
        validated_config: dict[str, dict[str, object]] = {}
        for step_id, raw in step_configs.items():
            if not isinstance(raw, Mapping):
                raise ValueError(f"invalid configuration for {step_id}")
            definition = definitions[step_id]
            validated = definition.config_model.model_validate(raw)
            validated_config[step_id] = validated.model_dump(mode="json")
        return validated_config

    @property
    def registry(self) -> StepRegistry:
        return self._executor.registry

    async def get_pipeline(self) -> dict[str, object]:
        return self._executor.registry.public_metadata()

    async def get_config(self) -> dict[str, dict[str, object]]:
        current = (await self._configs.get_current()).config
        steps: dict[str, dict[str, object]] = {}
        for definition in self._executor.registry.pipeline().steps:
            raw = current.get(definition.step_id, {})
            if not isinstance(raw, Mapping):
                raw = {}
            validated = definition.config_model.model_validate(raw)
            steps[definition.step_id] = validated.model_dump(mode="json")
        return steps

    async def save_config(
        self, step_configs: Mapping[str, object]
    ) -> dict[str, dict[str, object]]:
        definitions = {
            definition.step_id: definition
            for definition in self._executor.registry.pipeline().steps
        }
        if step_configs.keys() - definitions.keys():
            raise ValueError("unknown step configuration")
        validated_config: dict[str, dict[str, object]] = {}
        for step_id, definition in definitions.items():
            raw = step_configs.get(step_id, {})
            if not isinstance(raw, Mapping):
                raise ValueError(f"invalid configuration for {step_id}")
            validated = definition.config_model.model_validate(raw)
            validated_config[step_id] = validated.model_dump(mode="json")
        await self._configs.save(validated_config)
        return validated_config

    async def get_run_snapshot(self, run_id: str) -> tuple[RunRecord, RunSummary]:
        record = await self._runs.get_run(run_id)
        return record, RunSummary(record.run_id, record.status, record.run_kind)

    async def create_run(
        self,
        brief: str,
        config_overrides: Mapping[str, object],
        content_options: ContentRunOptions | None = None,
        execution_mode: Literal["automatic", "manual"] = "automatic",
        platform_overrides: Mapping[str, object] | None = None,
    ) -> RunSummary:
        config_snapshot = await self.prepare_run_snapshot(
            brief,
            config_overrides,
            content_options,
            execution_mode,
            platform_overrides,
        )
        run = await self._runs.create_run(
            pipeline_version=2,
            config_snapshot=config_snapshot,
            run_kind="full",
        )
        return await self._summary(run.run_id)

    async def create_manual_run(
        self,
        brief: str,
        options: ContentRunOptions | None,
        config_overrides: Mapping[str, object],
        platform_overrides: Mapping[str, object] | None = None,
    ) -> RunSummary:
        config_snapshot = await self.prepare_run_snapshot(
            brief, config_overrides, options, "manual", platform_overrides
        )
        run = await self._runs.create_run(
            pipeline_version=2,
            config_snapshot=config_snapshot,
            run_kind="full",
            status="ready",
        )
        return await self._summary(run.run_id)

    async def advance_manual_run(
        self,
        run_id: str,
        expected_step_id: str,
        approved_output: object | None = None,
    ) -> RunSummary:
        record = await self._runs.get_run(run_id)
        if (
            record.run_kind != "full"
            or record.config_snapshot.get("__execution_mode__") != "manual"
        ):
            raise RunExecutionError("run is not manual")
        if record.status not in {"ready", "awaiting_review", "failed"}:
            raise RunExecutionError("manual run cannot advance from its current state")

        steps = self._executor.registry.pipeline().steps
        latest: dict[str, StepAttempt] = {}
        for attempt in record.steps:
            previous = latest.get(attempt.step_id)
            if previous is None or attempt.attempt > previous.attempt:
                latest[attempt.step_id] = attempt

        next_index = next(
            (
                index
                for index, step in enumerate(steps)
                if latest.get(step.step_id) is None
                or latest[step.step_id].state.get("status") != "succeeded"
            ),
            None,
        )
        if next_index is None:
            raise RunExecutionError("manual run has no remaining step")
        next_step = steps[next_index]
        next_attempt = latest.get(next_step.step_id)
        if record.status == "failed":
            if next_attempt is None or next_attempt.state.get("status") != "failed":
                raise RunExecutionError("manual run has no failed step to retry")
        elif next_attempt is not None:
            raise RunExecutionError("manual run has a non-reviewable step state")
        if expected_step_id != next_step.step_id:
            raise RunExecutionError("manual step is stale or out of order")
        if record.status == "failed" and next_step.step_id == "generate_image":
            raise RunExecutionError(
                "failed image variants must be retried individually"
            )

        approved_state: tuple[StepAttempt, dict[str, Any]] | None = None
        if approved_output is not None:
            if next_index == 0:
                raise RunExecutionError("the first step has no output to approve")
            previous_step = steps[next_index - 1]
            previous_attempt = latest.get(previous_step.step_id)
            if (
                previous_attempt is None
                or previous_attempt.state.get("status") != "succeeded"
            ):
                raise RunExecutionError("the prior step has no successful output")
            try:
                validated_output = previous_step.output_model.model_validate(
                    approved_output
                )
            except ValidationError as error:
                raise RunExecutionError("approved output is invalid") from error
            approved_state = (
                previous_attempt,
                validated_output.model_dump(mode="json"),
            )

        if not await self._runs.claim_manual_run(run_id, record.status):
            raise RunExecutionError("manual run is already advancing")
        try:
            if approved_state is not None:
                previous_attempt, output = approved_state
                state = dict(previous_attempt.state)
                state["output"] = output
                await self._runs.save_step_state(
                    run_id,
                    steps[next_index - 1].step_id,
                    state,
                    steps[next_index - 1].position,
                )
            await self._executor.run_step(run_id, expected_step_id)
            summary = await self._summary(run_id)
            status = (
                "failed"
                if summary.status == "failed"
                else "succeeded"
                if summary.status == "succeeded"
                else "awaiting_review"
            )
            await self._runs.set_run_status(run_id, status)
        except Exception:
            await self._runs.set_run_status(run_id, "failed")
            raise
        return RunSummary(summary.run_id, status, summary.run_kind)

    async def approve_research(self, run_id: str, research_version: int) -> RunSummary:
        record = await self._runs.get_run(run_id)
        if (
            record.run_kind != "full"
            or record.config_snapshot.get("__execution_mode__") != "automatic"
        ):
            raise RunExecutionError("research approval requires an automatic run")
        if record.status != "awaiting_approval":
            raise RunExecutionError("run is not awaiting research approval")

        latest_research = max(
            (attempt for attempt in record.steps if attempt.step_id == "research_web"),
            key=lambda attempt: attempt.attempt,
            default=None,
        )
        if (
            latest_research is None
            or latest_research.attempt != research_version
            or latest_research.state.get("status") != "succeeded"
        ):
            raise RunExecutionError("research version is stale or unsuccessful")

        pending_gate = max(
            (
                attempt
                for attempt in record.steps
                if attempt.step_id == "approve_research"
            ),
            key=lambda attempt: attempt.attempt,
            default=None,
        )
        if (
            pending_gate is None
            or pending_gate.state.get("status") != "awaiting_approval"
            or pending_gate.state.get("research_version") != research_version
        ):
            raise RunExecutionError("run has no pending approval for this version")

        try:
            research = ResearchOutput.model_validate(
                latest_research.state.get("output")
            )
            approval_input = ResearchApprovalInput(research=research)
            resource_artifact = None
            if self._artifact_writer is not None:
                resource_artifact = self._artifact_writer.save(
                    run_id,
                    json.dumps(
                        {
                            "summary": research.summary,
                            "sources": [
                                source.model_dump(mode="json")
                                for source in research.sources
                            ],
                        },
                        ensure_ascii=False,
                        indent=2,
                    ).encode("utf-8"),
                    "application/json",
                )
                if self._artifact_recorder is not None:
                    await self._artifact_recorder.record(run_id, resource_artifact)
            approval_output = ResearchApprovalOutput(
                approved=True,
                research=research,
                resource_artifact=resource_artifact,
            )
        except ValidationError as error:
            raise RunExecutionError("research output is invalid") from error

        if not await self._runs.approve_research(
            run_id,
            research_version,
            approval_input.model_dump(mode="json"),
            approval_output.model_dump(mode="json"),
        ):
            raise RunExecutionError("research approval is stale or already claimed")
        return await self._summary(run_id)

    async def restore_research_approval(
        self, run_id: str, research_version: int
    ) -> None:
        if not await self._runs.restore_research_approval(run_id, research_version):
            raise RunExecutionError("research approval could not be restored")

    async def regenerate_node(self, run_id: str, node_id: WorkflowNodeId) -> RunSummary:
        record = await self._runs.get_run(run_id)
        if (
            record.run_kind != "full"
            or record.pipeline_version < 2
            or record.config_snapshot.get("__execution_mode__") != "automatic"
        ):
            raise RunExecutionError("node regeneration requires an automatic workflow")
        if node_id not in {"research", "analysis", "content", "image"}:
            raise RunExecutionError(f"workflow node cannot be regenerated: {node_id}")
        if record.status in {"queued", "running"}:
            raise RunExecutionError("run is already advancing")

        node = WORKFLOW_NODE_BY_ID[node_id]
        if any(
            not self._executor.node_is_current(dependency, record.steps)
            for dependency in node.dependencies
        ):
            raise RunExecutionError(
                "workflow node prerequisites are stale or incomplete"
            )
        if not await self._runs.claim_run_for_regeneration(run_id):
            raise RunExecutionError("run is already advancing")

        try:
            await self._executor.regenerate_node(run_id, node_id)
            summary = await self._summary(run_id)
            await self._runs.set_run_status(run_id, summary.status)
        except RunAlreadyExecutingError as error:
            await self._runs.set_run_status(run_id, record.status)
            raise RunExecutionError("run is already advancing") from error
        except Exception:
            await self._runs.set_run_status(run_id, "failed")
            raise
        return summary

    async def prepare_run_snapshot(
        self,
        brief: str,
        config_overrides: Mapping[str, object],
        content_options: ContentRunOptions | None = None,
        execution_mode: Literal["automatic", "manual"] = "automatic",
        platform_overrides: Mapping[str, object] | None = None,
    ) -> dict[str, Any]:
        input_data = InputBrief(brief=brief).model_dump(mode="json")
        current_config = (await self._configs.get_current()).config
        snapshot = {
            "__input__": input_data,
            "__execution_mode__": execution_mode,
            "steps": self._merge_config(current_config, config_overrides),
        }
        if content_options is not None:
            snapshot["__content_options__"] = content_options.model_dump(mode="json")
            if self._platform_config is not None:
                platform_names = [
                    target.platform for target in content_options.platforms
                ]
                resolved = self._platform_config.resolve(
                    platform_names, platform_overrides or {}
                )
                snapshot["__platform_config__"] = resolved.snapshot()
        return snapshot

    async def create_step_test(
        self,
        step_id: str,
        input_override: object | None,
        source_run_id: str | None,
        config_override: Mapping[str, object],
        platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None,
    ) -> RunSummary:
        try:
            definition = self._executor.registry.get(step_id)
        except KeyError as error:
            raise RunExecutionError(f"unknown step: {step_id}") from error
        if input_override is None:
            if source_run_id is None:
                raise RunExecutionError(
                    "a step test requires input_override or source_run_id"
                )
            raw_input = await self._resolve_source_input(step_id, source_run_id)
        else:
            raw_input = self._serialize_input(input_override)

        platform_snapshot: dict[str, Any] | None = None
        if platform is not None:
            if step_id != "generate_posts" or self._platform_config is None:
                raise RunExecutionError(
                    "platform selection is supported for generate_posts tests"
                )
            if not isinstance(raw_input, Mapping):
                raise RunExecutionError("platform copy test input must be an object")
            resolved = self._platform_config.resolve([platform])
            profile = resolved.platforms[platform]
            raw_input = dict(raw_input)
            raw_input["platforms"] = [
                PostTarget(
                    platform=platform,
                    format="feed",
                    target_chars=profile.copy_config.max_chars,
                ).model_dump(mode="json")
            ]
            platform_snapshot = resolved.snapshot()

        raw_input = validate_step_input(definition, raw_input).model_dump(mode="json")
        current_config = (await self._configs.get_current()).config
        merged = self._merge_config(current_config, {step_id: config_override})
        config_snapshot: dict[str, Any] = {
            "__step_input__": raw_input,
            "__step_id__": step_id,
            "steps": merged,
        }
        if platform_snapshot is not None:
            config_snapshot["__platform_config__"] = platform_snapshot
        run = await self._runs.create_run(
            pipeline_version=1,
            config_snapshot=config_snapshot,
            run_kind="step_test",
        )
        return await self._summary(run.run_id)

    async def execute(
        self, run_id: str, start_step_id: str | None = None
    ) -> RunSummary:
        await self._runs.set_run_status(run_id, "running")
        try:
            await self._executor.run(run_id, start_step_id)
            summary = await self._summary(run_id)
        except Exception:
            await self._runs.set_run_status(run_id, "failed")
            raise
        await self._runs.set_run_status(run_id, summary.status)
        return summary

    async def resume(self, run_id: str) -> None:
        start_step_id = await self.prepare_resume(run_id)
        await self.execute(run_id, start_step_id)

    async def retry_image_variant(
        self,
        run_id: str,
        variant_id: str,
        platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None,
    ) -> RunSummary:
        record = await self._runs.get_run(run_id)
        if record.run_kind != "full" or record.status != "failed":
            raise RunExecutionError("run has no failed image variants")
        if platform is not None:
            platform_config = record.config_snapshot.get("__platform_config__")
            profiles = (
                platform_config.get("platforms")
                if isinstance(platform_config, Mapping)
                else None
            )
            if not isinstance(profiles, Mapping) or platform not in profiles:
                raise RunExecutionError("platform is not selected for this run")
            if not variant_id.startswith(f"{platform}-"):
                raise RunExecutionError("image variant does not belong to platform")
        attempts = [
            attempt for attempt in record.steps if attempt.step_id == "generate_image"
        ]
        if not attempts:
            raise RunExecutionError("run has no generated image variants")
        latest = max(attempts, key=lambda item: item.attempt)
        output = latest.state.get("output")
        variants = output.get("variants") if isinstance(output, Mapping) else None
        if latest.state.get("status") != "failed" or not isinstance(variants, list):
            raise RunExecutionError("run has no failed image variants")
        variant = next(
            (
                item
                for item in variants
                if isinstance(item, Mapping) and item.get("variant_id") == variant_id
            ),
            None,
        )
        if variant is None:
            raise RunExecutionError("unknown image variant")
        if platform is not None and variant.get("platform") != platform:
            raise RunExecutionError("image variant does not belong to platform")
        if variant.get("status") != "failed":
            raise RunExecutionError("image variant has not failed")
        if not await self._runs.claim_failed_run(run_id):
            raise RunExecutionError("run is already advancing")
        try:
            await self._executor.retry_image_variant(run_id, variant_id)
            summary = await self._summary(run_id)
            await self._runs.set_run_status(run_id, summary.status)
        except Exception:
            await self._runs.set_run_status(run_id, "failed")
            raise
        return summary

    async def prepare_resume(self, run_id: str) -> str:
        record = await self._runs.get_run(run_id)
        if record.config_snapshot.get("__execution_mode__") == "manual":
            raise RunExecutionError("manual runs must advance through step review")
        if record.status != "failed":
            raise RunExecutionError("run is not failed")
        latest_attempts: dict[str, StepAttempt] = {}
        for attempt in record.steps:
            previous = latest_attempts.get(attempt.step_id)
            if previous is None or attempt.attempt > previous.attempt:
                latest_attempts[attempt.step_id] = attempt

        for definition in self._executor.registry.pipeline().steps:
            latest_attempt = latest_attempts.get(definition.step_id)
            if (
                latest_attempt is not None
                and latest_attempt.state.get("status") == "failed"
            ):
                if definition.step_id == "generate_image":
                    raise RunExecutionError(
                        "failed image variants must be retried individually"
                    )
                if not await self._runs.claim_failed_run(run_id):
                    raise RunExecutionError("run is not failed")
                return definition.step_id
        raise RunExecutionError("run has no failed step to resume")

    async def release_resume_claim(self, run_id: str) -> None:
        if not await self._runs.release_failed_run_claim(run_id):
            raise RunExecutionError("run claim could not be released")

    async def mark_stale_runs_interrupted(self) -> int:
        return await self._runs.mark_running_interrupted()

    async def _resolve_source_input(self, step_id: str, source_run_id: str) -> object:
        steps = self._executor.registry.pipeline().steps
        index = next(
            (index for index, item in enumerate(steps) if item.step_id == step_id),
            None,
        )
        if index is None:
            raise RunExecutionError(f"unknown step: {step_id}")
        if index == 0:
            raise RunExecutionError("the first step has no upstream input")
        source = await self._runs.get_run(source_run_id)
        upstream_id = steps[index - 1].step_id

        def source_output(upstream_step_id: str) -> Mapping[str, Any]:
            candidates = [
                attempt
                for attempt in source.steps
                if attempt.step_id == upstream_step_id
                and attempt.state.get("status") == "succeeded"
            ]
            if not candidates:
                raise RunExecutionError(
                    f"source run has no successful output for {upstream_step_id}"
                )
            output = max(candidates, key=lambda attempt: attempt.attempt).state.get(
                "output"
            )
            if not isinstance(output, Mapping):
                raise RunExecutionError(
                    f"source output for {upstream_step_id} is invalid"
                )
            return output

        if step_id == "normalize_brief":
            return {
                "idea": source_output("input"),
                "approved_research": source_output("approve_research"),
            }

        content_options = source.config_snapshot.get("__content_options__", {})
        if not isinstance(content_options, Mapping):
            content_options = {}
        if step_id == "generate_posts":
            return {
                "optimized_brief": source_output("optimize_input"),
                "platforms": content_options.get("platforms", []),
            }
        if step_id == "generate_image_prompts":
            post_output = source_output("generate_posts")
            posts = post_output.get("posts", [])
            if isinstance(posts, list):
                posts = [
                    {key: value for key, value in post.items() if key != "actual_chars"}
                    if isinstance(post, Mapping)
                    else post
                    for post in posts
                ]
            image_variants = content_options.get("image_variants")
            if not isinstance(image_variants, list) or not image_variants:
                image_variants = [
                    {
                        "variant_id": "default",
                        "width": 1024,
                        "height": 1024,
                        "layout": "Square composition",
                    }
                ]
            return {
                "optimized_brief": source_output("optimize_input"),
                "posts": posts,
                "image_variants": image_variants,
            }
        if step_id == "generate_image":
            prompt_output = source_output("generate_image_prompts")
            image_variants = content_options.get("image_variants")
            if not isinstance(image_variants, list) or not image_variants:
                image_variants = [
                    {
                        "variant_id": "default",
                        "width": 1024,
                        "height": 1024,
                        "layout": "Square composition",
                    }
                ]
            return {
                "prompts": prompt_output.get("prompts", []),
                "image_variants": image_variants,
            }
        return source_output(upstream_id)

    @staticmethod
    def _serialize_input(value: object) -> object:
        if isinstance(value, BaseModel):
            return value.model_dump(mode="json")
        return value

    @staticmethod
    def _merge_config(
        current: Mapping[str, Any], overrides: Mapping[str, object]
    ) -> dict[str, object]:
        result: dict[str, object] = dict(current)
        result.update(overrides)
        return result

    async def _summary(self, run_id: str) -> RunSummary:
        record = await self._runs.get_run(run_id)
        return self._summary_for_record(record)

    def _summary_for_record(self, record: RunRecord) -> RunSummary:
        latest: dict[str, Mapping[str, Any]] = {}
        for attempt in record.steps:
            latest[attempt.step_id] = attempt.state
        statuses = {state.get("status") for state in latest.values()}
        if not latest:
            status = record.status
        elif "awaiting_approval" in statuses:
            status = "awaiting_approval"
        elif "failed" in statuses:
            status = "failed"
        elif "interrupted" in statuses:
            status = "interrupted"
        else:
            required = (
                [step.step_id for step in self._executor.registry.pipeline().steps]
                if record.run_kind == "full"
                else list(latest)
            )
            status = (
                "succeeded"
                if required
                and all(
                    latest.get(step_id, {}).get("status") == "succeeded"
                    for step_id in required
                )
                else "running"
            )
        return RunSummary(record.run_id, status, record.run_kind)
