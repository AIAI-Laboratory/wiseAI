import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime

from pydantic import BaseModel, ValidationError

from content_pipeline.adapters.images.client import ImageResponseError
from content_pipeline.application.pipeline.inputs import validate_step_input
from content_pipeline.application.steps.definitions import ImageOutput
from content_pipeline.application.steps.registry import StepRegistry
from content_pipeline.domain.contracts import (
    GenerateImageInput,
    GenerateImagePromptsOutput,
    GeneratePostsOutput,
)
from content_pipeline.domain.pipeline import StepDefinition
from content_pipeline.domain.runs import ArtifactRef, StepContext
from content_pipeline.domain.workflow import (
    STEP_TO_WORKFLOW_NODE,
    WORKFLOW_NODE_BY_ID,
    WorkflowNodeId,
    is_attempt_stale,
)
from content_pipeline.infrastructure.persistence.repositories import (
    ArtifactRepository,
    RunRepository,
    StepAttempt,
)


class RunAlreadyExecutingError(RuntimeError):
    """Raised when a run is already executing in this process."""


class RunExecutionError(RuntimeError):
    """Raised for invalid run or step execution requests."""


class PipelineExecutor:
    def __init__(
        self,
        registry: StepRegistry,
        runs: RunRepository,
        artifacts: ArtifactRepository,
    ) -> None:
        self._registry = registry
        self._runs = runs
        self._artifacts = artifacts
        self._locks: dict[str, asyncio.Lock] = {}

    @property
    def registry(self) -> StepRegistry:
        return self._registry

    def _upstream_versions(
        self, step_id: str, attempts: list[StepAttempt]
    ) -> dict[str, dict[str, int]]:
        node_id = STEP_TO_WORKFLOW_NODE.get(step_id)
        if node_id is None:
            return {}
        references: dict[str, dict[str, int]] = {}
        for dependency_id in WORKFLOW_NODE_BY_ID[node_id].dependencies:
            upstream_step_id = WORKFLOW_NODE_BY_ID[dependency_id].step_ids[-1]
            upstream_attempts = [
                attempt for attempt in attempts if attempt.step_id == upstream_step_id
            ]
            if not upstream_attempts:
                continue
            upstream_attempt = max(upstream_attempts, key=lambda item: item.attempt)
            references[upstream_step_id] = {
                "attempt": upstream_attempt.attempt,
                "version": self._registry.get(upstream_step_id).version,
            }
        return references

    async def run(self, run_id: str, start_step_id: str | None = None) -> None:
        await self._run_locked(run_id, start_step_id, only_step=False)

    def _attempt_is_current(
        self, step_id: str, attempt: StepAttempt, attempts: list[StepAttempt]
    ) -> bool:
        node_id = STEP_TO_WORKFLOW_NODE.get(step_id)
        if node_id is None:
            return True
        node = WORKFLOW_NODE_BY_ID[node_id]
        if any(
            not self.node_is_current(dependency, attempts)
            for dependency in node.dependencies
        ):
            return False
        if not node.dependencies:
            return True
        references = attempt.state.get("upstream_versions")
        return isinstance(references, Mapping) and not is_attempt_stale(
            attempt.state, self._upstream_versions(step_id, attempts)
        )

    def node_is_current(
        self, node_id: WorkflowNodeId, attempts: list[StepAttempt]
    ) -> bool:
        node = WORKFLOW_NODE_BY_ID[node_id]
        latest_by_step = {
            step_id: max(
                (attempt for attempt in attempts if attempt.step_id == step_id),
                key=lambda attempt: attempt.attempt,
                default=None,
            )
            for step_id in node.step_ids
        }
        return all(
            attempt is not None
            and attempt.state.get("status") == "succeeded"
            and self._attempt_is_current(step_id, attempt, attempts)
            for step_id, attempt in latest_by_step.items()
        ) and len(latest_by_step) == len(node.step_ids)

    def _require_current_dependencies(
        self, step_id: str, attempts: list[StepAttempt]
    ) -> None:
        node_id = STEP_TO_WORKFLOW_NODE.get(step_id)
        if node_id is None:
            return
        node = WORKFLOW_NODE_BY_ID[node_id]
        for dependency in node.dependencies:
            if not self.node_is_current(dependency, attempts):
                raise RunExecutionError(
                    f"{step_id} depends on stale or incomplete {dependency}"
                )
        step_index = node.step_ids.index(step_id)
        if step_index > 0:
            previous_step_id = node.step_ids[step_index - 1]
            previous_attempt = max(
                (
                    attempt
                    for attempt in attempts
                    if attempt.step_id == previous_step_id
                ),
                key=lambda attempt: attempt.attempt,
                default=None,
            )
            if (
                previous_attempt is None
                or not self._attempt_is_current(
                    previous_step_id, previous_attempt, attempts
                )
                or previous_attempt.state.get("status") != "succeeded"
            ):
                raise RunExecutionError(
                    f"{step_id} depends on stale or incomplete {previous_step_id}"
                )

    async def regenerate_node(self, run_id: str, node_id: WorkflowNodeId) -> None:
        if node_id == "research":
            start_step_id, end_step_id, pause_after_research = (
                "research_web",
                "research_web",
                True,
            )
        elif node_id == "analysis":
            start_step_id, end_step_id, pause_after_research = (
                "normalize_brief",
                "optimize_input",
                False,
            )
        elif node_id == "content":
            start_step_id, end_step_id, pause_after_research = (
                "generate_posts",
                "generate_posts",
                False,
            )
        elif node_id == "image":
            start_step_id, end_step_id, pause_after_research = (
                "generate_image_prompts",
                "generate_image",
                False,
            )
        else:
            raise RunExecutionError(f"workflow node cannot be regenerated: {node_id}")

        lock = self._locks.setdefault(run_id, asyncio.Lock())
        if lock.locked():
            raise RunAlreadyExecutingError(f"run is already executing: {run_id}")
        async with lock:
            await self._execute(
                run_id,
                start_step_id,
                only_step=node_id == "research",
                end_step_id=end_step_id,
                pause_after_research=pause_after_research,
                reuse_previous_output=False,
            )

    async def run_step(self, run_id: str, step_id: str) -> None:
        await self._run_locked(run_id, step_id, only_step=True)

    async def retry_image_variant(self, run_id: str, variant_id: str) -> None:
        lock = self._locks.setdefault(run_id, asyncio.Lock())
        if lock.locked():
            raise RunAlreadyExecutingError(f"run is already executing: {run_id}")
        async with lock:
            record = await self._runs.get_run(run_id)
            attempts = [
                attempt
                for attempt in record.steps
                if attempt.step_id == "generate_image"
            ]
            if not attempts:
                raise RunExecutionError("run has no generated image variants")
            previous = max(attempts, key=lambda item: item.attempt)
            if previous.state.get("status") != "failed":
                raise RunExecutionError("run has no failed image variants")
            try:
                input_data = GenerateImageInput.model_validate(previous.state["input"])
                previous_output = ImageOutput.model_validate(previous.state["output"])
            except (KeyError, ValidationError) as error:
                raise RunExecutionError("failed image state is invalid") from error
            prior_by_id = {item.variant_id: item for item in previous_output.variants}
            failed = prior_by_id.get(variant_id)
            if failed is None:
                raise RunExecutionError("unknown image variant")
            if failed.status != "failed":
                raise RunExecutionError("image variant has not failed")

            step = self._registry.get("generate_image")
            config_by_step = record.config_snapshot.get("steps", {})
            config_data = (
                config_by_step.get(step.step_id, {})
                if isinstance(config_by_step, Mapping)
                else {}
            )
            config = step.config_model.model_validate(config_data)
            attempt = max(item.attempt for item in attempts) + 1
            started_at = datetime.now(UTC).isoformat()
            result = await step.execute(
                input_data,
                config,
                StepContext(
                    run_id=run_id,
                    step_id=step.step_id,
                    upstream_outputs={},
                    config=config_data if isinstance(config_data, Mapping) else {},
                    retry_variant_id=variant_id,
                    retry_attempt=failed.attempt + 1,
                ),
            )
            output = ImageOutput.model_validate(result.model_dump(mode="python"))
            if len(output.variants) != 1 or output.variants[0].variant_id != variant_id:
                raise RunExecutionError("image retry returned an invalid variant")
            updated = [
                output.variants[0] if item.variant_id == variant_id else item
                for item in previous_output.variants
            ]
            merged = ImageOutput(variants=updated)
            artifact_refs = [
                item.artifact.model_dump(mode="json")
                for item in output.variants
                if item.artifact is not None
            ]
            for item in output.variants:
                if item.artifact is not None:
                    await self._artifacts.record(run_id, item.artifact)
            remaining_failed = any(item.status == "failed" for item in merged.variants)
            state: dict[str, object] = {
                "attempt": attempt,
                "status": "failed" if remaining_failed else "succeeded",
                "input": input_data.model_dump(mode="json"),
                "output": merged.model_dump(mode="json"),
                "upstream_versions": self._upstream_versions(
                    step.step_id, record.steps
                ),
                "artifact_refs": artifact_refs,
                "started_at": started_at,
                "finished_at": datetime.now(UTC).isoformat(),
            }
            if remaining_failed:
                state["error"] = {
                    "code": "image_variants_failed",
                    "message": "One or more image variants still need retry",
                }
            await self._runs.save_step_state(run_id, step.step_id, state, step.position)

    async def _run_locked(
        self, run_id: str, start_step_id: str | None, only_step: bool
    ) -> None:
        lock = self._locks.setdefault(run_id, asyncio.Lock())
        if lock.locked():
            raise RunAlreadyExecutingError(f"run is already executing: {run_id}")
        async with lock:
            await self._execute(run_id, start_step_id, only_step)

    async def _execute(
        self,
        run_id: str,
        start_step_id: str | None,
        only_step: bool = False,
        *,
        end_step_id: str | None = None,
        pause_after_research: bool = False,
        reuse_previous_output: bool = True,
    ) -> None:
        record = await self._runs.get_run(run_id)
        attempts = list(record.steps)
        steps = self._registry.pipeline().steps
        index_by_id = {step.step_id: index for index, step in enumerate(steps)}
        if start_step_id is None and record.run_kind == "step_test":
            selected_step = record.config_snapshot.get("__step_id__")
            if isinstance(selected_step, str):
                start_step_id = selected_step
        if start_step_id is None:
            start_index = 0
        else:
            try:
                start_index = index_by_id[start_step_id]
            except KeyError as error:
                raise RunExecutionError(f"unknown step: {start_step_id}") from error
        config_snapshot = record.config_snapshot
        config_by_step = config_snapshot.get("steps", {})
        if not isinstance(config_by_step, Mapping):
            config_by_step = {}
        outputs: dict[str, object] = {}
        previous_outputs: dict[str, object] = {}
        attempt_numbers: dict[str, int] = {}
        for previous in attempts:
            previous_state = previous.state
            attempt_numbers[previous.step_id] = max(
                attempt_numbers.get(previous.step_id, 0), previous.attempt
            )
            output = previous_state.get("output")
            if isinstance(output, dict):
                previous_outputs[previous.step_id] = output
            if previous_state.get("status") == "succeeded" and isinstance(output, dict):
                outputs[previous.step_id] = output

        if end_step_id is None:
            end_index = len(steps) - 1
        else:
            try:
                end_index = index_by_id[end_step_id]
            except KeyError as error:
                raise RunExecutionError(f"unknown step: {end_step_id}") from error
            if end_index < start_index:
                raise RunExecutionError("end step precedes start step")
        execution_steps = (
            steps[start_index : start_index + 1]
            if record.run_kind == "step_test" or only_step
            else steps[start_index : end_index + 1]
        )
        for offset, step in enumerate(execution_steps):
            index = start_index + offset
            if record.run_kind != "step_test" and record.pipeline_version >= 2:
                self._require_current_dependencies(step.step_id, attempts)
            is_step_test_input = (
                index == start_index and "__step_input__" in config_snapshot
            )
            if is_step_test_input:
                raw_input: object = config_snapshot["__step_input__"]
            elif index == 0:
                raw_input = config_snapshot.get("__input__")
            elif step.step_id == "approve_research":
                raw_input = {"research": outputs.get("research_web")}
            elif step.step_id == "normalize_brief":
                approved = outputs.get("approve_research")
                original = outputs.get("input")
                if isinstance(approved, Mapping) and isinstance(original, Mapping):
                    raw_input = {"idea": original, "approved_research": approved}
                else:
                    raw_input = None
            elif step.step_id in (
                "generate_posts",
                "generate_image_prompts",
                "generate_image",
            ):
                content_options = config_snapshot.get("__content_options__", {})
                if not isinstance(content_options, Mapping):
                    content_options = {}
                if step.step_id == "generate_posts":
                    raw_input = {
                        "optimized_brief": outputs.get("optimize_input"),
                        "platforms": content_options.get("platforms", []),
                    }
                elif step.step_id == "generate_image_prompts":
                    post_output = outputs.get("generate_posts", {})
                    posts = (
                        post_output.get("posts", [])
                        if isinstance(post_output, Mapping)
                        else []
                    )
                    if isinstance(posts, list):
                        posts = [
                            {
                                key: value
                                for key, value in post.items()
                                if key != "actual_chars"
                            }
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
                    raw_input = {
                        "optimized_brief": outputs.get("optimize_input"),
                        "posts": posts,
                        "image_variants": image_variants,
                    }
                else:
                    prompt_output = outputs.get("generate_image_prompts", {})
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
                    raw_input = {
                        "prompts": (
                            prompt_output.get("prompts", [])
                            if isinstance(prompt_output, Mapping)
                            else []
                        ),
                        "prompt_failures": (
                            prompt_output.get("failures", [])
                            if isinstance(prompt_output, Mapping)
                            else []
                        ),
                        "image_variants": image_variants,
                    }
            else:
                raw_input = outputs.get(steps[index - 1].step_id)
            if raw_input is None:
                await self._save_skipped(
                    run_id, step, attempt_numbers.get(step.step_id, 0) + 1
                )
                for later_step in execution_steps[offset + 1 :]:
                    await self._save_skipped(
                        run_id,
                        later_step,
                        attempt_numbers.get(later_step.step_id, 0) + 1,
                    )
                return

            step_config = config_by_step.get(step.step_id, {})
            if not isinstance(step_config, Mapping):
                step_config = {}
            context_config: dict[str, object] = dict(step_config)
            platform_config = config_snapshot.get("__platform_config__")
            if isinstance(platform_config, Mapping):
                context_config.update(platform_config)
            attempt = attempt_numbers.get(step.step_id, 0) + 1
            started_at = datetime.now(UTC).isoformat()
            try:
                input_data = validate_step_input(step, raw_input)
                config = step.config_model.model_validate(step_config)
                input_snapshot = input_data.model_dump(mode="json")
                await self._runs.save_step_state(
                    run_id,
                    step.step_id,
                    {
                        "attempt": attempt,
                        "status": "running",
                        "input": input_snapshot,
                        "upstream_versions": self._upstream_versions(
                            step.step_id, attempts
                        ),
                        "started_at": started_at,
                    },
                    step.position,
                )
                result = await step.execute(
                    input_data,
                    config,
                    StepContext(
                        run_id=run_id,
                        step_id=step.step_id,
                        upstream_outputs=outputs,
                        config=context_config,
                        previous_output=(
                            previous_outputs.get(step.step_id)
                            if reuse_previous_output
                            else None
                        ),
                    ),
                )
                if not isinstance(result, step.output_model):
                    result_data = result.model_dump(mode="python")
                    result = step.output_model.model_validate(result_data)
                if isinstance(result, ImageOutput):
                    artifact_refs = [
                        item.artifact
                        for item in result.variants
                        if item.artifact is not None
                    ]
                else:
                    artifact_ref = getattr(result, "artifact", None)
                    artifact_refs = (
                        [artifact_ref] if isinstance(artifact_ref, ArtifactRef) else []
                    )
                    resource_artifact = getattr(result, "resource_artifact", None)
                    if isinstance(resource_artifact, ArtifactRef):
                        artifact_refs.append(resource_artifact)
                previously_recorded: set[str] = set()
                previous_output = previous_outputs.get(step.step_id)
                if isinstance(previous_output, Mapping):
                    previous_variants = previous_output.get("variants", [])
                    if isinstance(previous_variants, list):
                        previously_recorded = {
                            artifact["artifact_id"]
                            for item in previous_variants
                            if isinstance(item, Mapping)
                            and isinstance((artifact := item.get("artifact")), Mapping)
                            and isinstance(artifact.get("artifact_id"), str)
                        }
                for artifact_ref in artifact_refs:
                    if artifact_ref.artifact_id not in previously_recorded:
                        await self._artifacts.record(run_id, artifact_ref)
                output_snapshot = result.model_dump(mode="json")
                image_failed = isinstance(result, ImageOutput) and any(
                    item.status == "failed" for item in result.variants
                )
                platform_failed = isinstance(result, GeneratePostsOutput) and bool(
                    result.failures
                )
                prompt_failed = isinstance(result, GenerateImagePromptsOutput) and bool(
                    result.failures
                )
                step_status = (
                    "failed"
                    if image_failed or platform_failed or prompt_failed
                    else "succeeded"
                )
                state: dict[str, object] = {
                    "attempt": attempt,
                    "status": step_status,
                    "input": input_snapshot,
                    "output": output_snapshot,
                    "upstream_versions": self._upstream_versions(
                        step.step_id, attempts
                    ),
                    "artifact_refs": [
                        item.model_dump(mode="json") for item in artifact_refs
                    ],
                    "started_at": started_at,
                    "finished_at": datetime.now(UTC).isoformat(),
                }
                if image_failed:
                    state["error"] = {
                        "code": "image_variants_failed",
                        "message": "One or more image variants failed",
                    }
                elif platform_failed:
                    state["error"] = {
                        "code": "platform_generation_failed",
                        "message": "One or more platform branches failed",
                    }
                elif prompt_failed:
                    state["error"] = {
                        "code": "platform_prompt_generation_failed",
                        "message": "One or more platform prompt branches failed",
                    }
                await self._runs.save_step_state(
                    run_id,
                    step.step_id,
                    state,
                    step.position,
                )
                attempts.append(StepAttempt(step.step_id, attempt, state))
                attempt_numbers[step.step_id] = attempt
                if image_failed:
                    for later_step in execution_steps[offset + 1 :]:
                        await self._save_skipped(
                            run_id,
                            later_step,
                            attempt_numbers.get(later_step.step_id, 0) + 1,
                        )
                    return
                outputs[step.step_id] = output_snapshot
                if (
                    step.step_id == "research_web"
                    and record.run_kind == "full"
                    and (not only_step or pause_after_research)
                    and config_snapshot.get("__execution_mode__") != "manual"
                ):
                    approval_step = self._registry.get("approve_research")
                    pending_attempt = attempt_numbers.get("approve_research", 0) + 1
                    await self._runs.save_step_state(
                        run_id,
                        "approve_research",
                        {
                            "attempt": pending_attempt,
                            "status": "awaiting_approval",
                            "input": {"research": output_snapshot},
                            "research_version": attempt,
                            "upstream_versions": self._upstream_versions(
                                "approve_research", attempts
                            ),
                            "started_at": datetime.now(UTC).isoformat(),
                        },
                        approval_step.position,
                    )
                    return
            except Exception as error:
                code, message = self._error_details(error)
                await self._runs.save_step_state(
                    run_id,
                    step.step_id,
                    {
                        "attempt": attempt,
                        "status": "failed",
                        "input": self._safe_input(raw_input),
                        "upstream_versions": self._upstream_versions(
                            step.step_id, attempts
                        ),
                        "error": {"code": code, "message": message},
                        "started_at": started_at,
                        "finished_at": datetime.now(UTC).isoformat(),
                    },
                    step.position,
                )
                for later_step in execution_steps[offset + 1 :]:
                    await self._save_skipped(
                        run_id,
                        later_step,
                        attempt_numbers.get(later_step.step_id, 0) + 1,
                    )
                return

    async def _save_skipped(
        self, run_id: str, step: StepDefinition, attempt: int
    ) -> None:
        finished_at = datetime.now(UTC).isoformat()
        await self._runs.save_step_state(
            run_id,
            step.step_id,
            {
                "attempt": attempt,
                "status": "skipped",
                "started_at": finished_at,
                "finished_at": finished_at,
            },
            step.position,
        )

    @staticmethod
    def _safe_input(value: object) -> object:
        if isinstance(value, BaseModel):
            return value.model_dump(mode="json")
        return value

    @staticmethod
    def _error_details(error: Exception) -> tuple[str, str]:
        if isinstance(error, ImageResponseError):
            return "image_error", str(error)
        if isinstance(error, ValidationError):
            return "validation_error", str(error)
        if isinstance(error, (ValueError, TypeError)):
            return "validation_error", str(error)
        return "internal_error", "Step failed unexpectedly"
