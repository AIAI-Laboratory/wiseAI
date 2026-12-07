import asyncio
from collections.abc import Mapping
from typing import Annotated, Any, Literal, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from content_pipeline.api.conversations import (
    _action,
    _check_action,
    _fingerprint,
    _run,
)
from content_pipeline.api.dependencies import (
    DuplicateRunTaskError,
    StudioRuntime,
    get_runtime,
)
from content_pipeline.application.pipeline.executor import RunExecutionError
from content_pipeline.domain.contracts import (
    ContentRunOptions,
    ImageVariantSpec,
    PostTarget,
)
from content_pipeline.infrastructure.persistence.models import (
    ConversationActionModel,
    ConversationEventModel,
    ConversationModel,
    RunModel,
)

router = APIRouter(prefix="/studio", tags=["studio"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PipelineStepResponse(StrictModel):
    id: str
    label: str
    position: int
    type: str
    version: int
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    config_schema: dict[str, Any]
    fields: list[dict[str, Any]]


class PipelineResponse(StrictModel):
    version: str
    steps: list[PipelineStepResponse]


class PipelineConfigRequest(StrictModel):
    steps: dict[str, dict[str, Any]] = Field(default_factory=dict)


class PipelineConfigResponse(StrictModel):
    steps: dict[str, dict[str, Any]]


class CreateRunRequest(StrictModel):
    brief: str = Field(min_length=1, max_length=20_000)
    config_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    content_options: ContentRunOptions | None = None
    platforms: list[str] | None = Field(default=None, min_length=1, max_length=4)
    overrides: dict[str, Any] = Field(default_factory=dict)
    execution_mode: Literal["automatic", "manual"] = "automatic"


class ConversationRunRequest(CreateRunRequest):
    client_request_id: str = Field(min_length=1, max_length=200)


class CreateStepTestRequest(StrictModel):
    step_id: str = Field(min_length=1)
    input_override: dict[str, Any] | None = None
    source_run_id: str | None = None
    config_override: dict[str, Any] = Field(default_factory=dict)
    platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None

    @model_validator(mode="after")
    def require_one_input_source(self) -> "CreateStepTestRequest":
        if (self.input_override is None) == (self.source_run_id is None):
            raise ValueError("provide exactly one of input_override or source_run_id")
        return self


class ManualStepRequest(StrictModel):
    expected_step_id: str = Field(min_length=1, max_length=100)
    approved_output: dict[str, Any] | None = None


class RunAcceptedResponse(StrictModel):
    run_id: str
    status: Literal["queued", "ready"]


class SafeErrorResponse(StrictModel):
    code: str
    message: str


class ArtifactReferenceResponse(StrictModel):
    artifact_id: str
    media_type: str


class StepStateResponse(StrictModel):
    status: Literal[
        "running", "succeeded", "failed", "skipped", "interrupted", "awaiting_approval"
    ]
    input: Any | None = None
    output: Any | None = None
    error: SafeErrorResponse | None = None
    started_at: str | None = None
    finished_at: str | None = None


class StepAttemptResponse(StrictModel):
    step_id: str
    attempt: int
    state: StepStateResponse
    artifacts: list[ArtifactReferenceResponse] = Field(default_factory=list)


class RunDetailResponse(StrictModel):
    run_id: str
    run_kind: str
    status: str
    steps: list[StepAttemptResponse]
    brief: str | None = None
    execution_mode: Literal["automatic", "manual"] = "automatic"
    content_options: ContentRunOptions | None = None


def _service_validation_error() -> HTTPException:
    return HTTPException(status_code=422, detail="Invalid request or configuration")


def _attempt_response(
    step_id: str, attempt: int, state: Mapping[str, Any]
) -> StepAttemptResponse:
    output = state.get("output")
    artifacts: list[ArtifactReferenceResponse] = []
    artifact_data = state.get("artifact_refs")
    if not isinstance(artifact_data, list):
        artifact_data = []
        if isinstance(output, Mapping):
            legacy_artifact = output.get("artifact")
            if isinstance(legacy_artifact, Mapping):
                artifact_data.append(legacy_artifact)
            variants = output.get("variants")
            if isinstance(variants, list):
                artifact_data.extend(
                    item["artifact"]
                    for item in variants
                    if isinstance(item, Mapping)
                    and isinstance(item.get("artifact"), Mapping)
                )
    for artifact in artifact_data:
        if not isinstance(artifact, Mapping):
            continue
        artifact_id, media_type = (
            artifact.get("artifact_id"),
            artifact.get("media_type"),
        )
        if isinstance(artifact_id, str) and isinstance(media_type, str):
            artifacts.append(
                ArtifactReferenceResponse(
                    artifact_id=artifact_id, media_type=media_type
                )
            )
    safe_error = None
    error_data = state.get("error")
    if isinstance(error_data, Mapping):
        code, message = error_data.get("code"), error_data.get("message")
        if isinstance(code, str) and isinstance(message, str):
            safe_error = SafeErrorResponse(code=code, message=message)
    try:
        safe_state = StepStateResponse(
            status=state.get("status", "failed"),
            input=state.get("input"),
            output=output,
            error=safe_error,
            started_at=state.get("started_at"),
            finished_at=state.get("finished_at"),
        )
    except ValidationError:
        safe_state = StepStateResponse(
            status="failed",
            input=state.get("input"),
            error=SafeErrorResponse(
                code="invalid_state", message="Step state is invalid"
            ),
        )
    return StepAttemptResponse(
        step_id=step_id, attempt=attempt, state=safe_state, artifacts=artifacts
    )


@router.get("/platforms")
async def get_platforms(request: Request) -> dict[str, Any]:
    return {
        "defaults": request.app.state.platform_catalog.defaults.model_dump(mode="json"),
        "platforms": request.app.state.platform_config.list_profiles(),
    }


@router.get("/pipeline", response_model=PipelineResponse)
async def get_pipeline(
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> PipelineResponse:
    return PipelineResponse.model_validate(await runtime.pipeline.get_pipeline())


@router.get("/pipeline/config", response_model=PipelineConfigResponse)
async def get_pipeline_config(
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> PipelineConfigResponse:
    return PipelineConfigResponse(steps=await runtime.pipeline.get_config())


@router.put("/pipeline/config", response_model=PipelineConfigResponse)
async def put_pipeline_config(
    payload: PipelineConfigRequest,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> PipelineConfigResponse:
    try:
        config = await runtime.pipeline.save_config(payload.steps)
    except (ValueError, ValidationError) as error:
        raise _service_validation_error() from error
    return PipelineConfigResponse(steps=config)


def _resolve_content_options(
    payload: CreateRunRequest, runtime: StudioRuntime
) -> tuple[ContentRunOptions | None, dict[str, Any]]:
    if payload.platforms is None:
        if payload.overrides:
            raise ValueError("platform overrides require platforms")
        return payload.content_options, {}
    if payload.content_options is not None:
        raise ValueError("provide either platforms or content_options")
    resolved = runtime.platform_config.resolve(payload.platforms, payload.overrides)
    targets = []
    variants = []
    for platform in payload.platforms:
        profile = resolved.platforms[platform]
        targets.append(
            PostTarget(
                platform=cast(
                    Literal["facebook", "instagram", "tiktok", "linkedin"], platform
                ),
                format="feed",
                target_chars=profile.copy_config.max_chars,
            )
        )
        width, height = (int(value) for value in profile.image.size.split("x"))
        for index in range(resolved.images_per_platform):
            variant_id = (
                f"{platform}-default" if index == 0 else f"{platform}-{index + 1}"
            )
            variants.append(
                ImageVariantSpec(
                    variant_id=variant_id,
                    width=width,
                    platform=cast(
                        Literal["facebook", "instagram", "tiktok", "linkedin"],
                        platform,
                    ),
                    height=height,
                    layout=profile.image.style_hint,
                )
            )
    return ContentRunOptions(
        platforms=targets, image_variants=variants
    ), payload.overrides


@router.post(
    "/runs", response_model=RunAcceptedResponse, status_code=status.HTTP_202_ACCEPTED
)
async def create_run(
    payload: CreateRunRequest, runtime: Annotated[StudioRuntime, Depends(get_runtime)]
) -> RunAcceptedResponse:
    try:
        content_options, platform_overrides = _resolve_content_options(payload, runtime)
        config = runtime.pipeline.validate_config(payload.config_overrides)
        if payload.execution_mode == "manual":
            summary = await runtime.pipeline.create_manual_run(
                payload.brief,
                content_options,
                config,
                platform_overrides,
            )
        else:
            summary = await runtime.pipeline.create_run(
                payload.brief,
                config,
                content_options,
                platform_overrides=platform_overrides,
            )
            runtime.coordinator.schedule(summary.run_id)
    except (ValueError, ValidationError) as error:
        raise _service_validation_error() from error
    except DuplicateRunTaskError as error:
        raise HTTPException(
            status_code=409, detail="Run is already scheduled"
        ) from error
    return RunAcceptedResponse(
        run_id=summary.run_id,
        status="ready" if payload.execution_mode == "manual" else "queued",
    )


@router.post("/conversations/{conversation_id}/runs", status_code=202)
async def create_conversation_run(
    conversation_id: str,
    payload: ConversationRunRequest,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> dict[str, Any]:
    try:
        content_options, platform_overrides = _resolve_content_options(payload, runtime)
    except ValueError as error:
        raise _service_validation_error() from error
    fingerprint_payload: dict[str, Any] = {
        "brief": payload.brief,
        "config_overrides": payload.config_overrides,
        "content_options": (
            content_options.model_dump(mode="json")
            if content_options is not None
            else None
        ),
        "platform_overrides": platform_overrides,
    }
    if "execution_mode" in payload.model_fields_set:
        fingerprint_payload["execution_mode"] = payload.execution_mode
    digest = _fingerprint(fingerprint_payload)
    async with runtime.database.session() as session:
        conversation = await session.get(ConversationModel, conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if conversation.deleting:
            raise HTTPException(status_code=409, detail="Conversation is being deleted")
        existing = await _action(session, conversation_id, payload.client_request_id)
        if existing is not None:
            _check_action(existing, "run", digest)
            run = await session.get(RunModel, existing.reference_id)
            assert run is not None
            return _run(run)
        try:
            config = runtime.pipeline.validate_config(payload.config_overrides)
            snapshot = await runtime.pipeline.prepare_run_snapshot(
                payload.brief,
                config,
                content_options,
                payload.execution_mode,
                platform_overrides,
            )
        except (ValueError, ValidationError) as error:
            raise _service_validation_error() from error
        run_status = "ready" if payload.execution_mode == "manual" else "queued"
        run_id = uuid4().hex
        run = RunModel(
            run_id=run_id,
            pipeline_version=2,
            config_snapshot=snapshot,
            run_kind="full",
            status=run_status,
        )
        session.add_all(
            [
                run,
                ConversationActionModel(
                    conversation_id=conversation_id,
                    client_request_id=payload.client_request_id,
                    kind="run",
                    payload_hash=digest,
                    reference_id=run_id,
                ),
                ConversationEventModel(
                    conversation_id=conversation_id,
                    kind="run",
                    reference_id=run_id,
                ),
            ]
        )
        commit = asyncio.create_task(session.commit())
        cancelled = False
        try:
            while True:
                try:
                    await asyncio.shield(commit)
                    break
                except asyncio.CancelledError:
                    if commit.cancelled():
                        raise
                    cancelled = True
        except IntegrityError:
            await session.rollback()
            if cancelled:
                raise asyncio.CancelledError
            existing = await _action(
                session, conversation_id, payload.client_request_id
            )
            if existing is None:
                raise
            _check_action(existing, "run", digest)
            run = await session.get(RunModel, existing.reference_id)
            assert run is not None
            return _run(run)
        if payload.execution_mode == "automatic":
            try:
                runtime.coordinator.schedule(run_id)
            except (Exception, asyncio.CancelledError):
                async with runtime.database.session() as recovery:
                    await recovery.execute(
                        update(RunModel)
                        .where(
                            RunModel.run_id == run_id,
                            RunModel.status == "queued",
                        )
                        .values(status="interrupted")
                    )
                    await recovery.commit()
                raise
            if cancelled:
                raise asyncio.CancelledError
        return _run(run)


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
async def get_run(
    run_id: str,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> RunDetailResponse:
    try:
        record, summary = await runtime.pipeline.get_run_snapshot(run_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    input_snapshot = record.config_snapshot.get("__input__")
    brief = input_snapshot.get("brief") if isinstance(input_snapshot, Mapping) else None
    content_options = record.config_snapshot.get("__content_options__")
    if content_options is not None:
        content_options = ContentRunOptions.model_validate(content_options)
    return RunDetailResponse(
        run_id=record.run_id,
        run_kind=record.run_kind,
        brief=brief if isinstance(brief, str) else None,
        status=summary.status,
        execution_mode=record.config_snapshot.get("__execution_mode__", "automatic"),
        content_options=content_options,
        steps=[
            _attempt_response(step.step_id, step.attempt, step.state)
            for step in record.steps
        ],
    )


@router.post("/runs/{run_id}/steps/next", response_model=RunDetailResponse)
async def advance_manual_step(
    run_id: str,
    payload: ManualStepRequest,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> RunDetailResponse:
    try:
        await runtime.pipeline.advance_manual_run(
            run_id, payload.expected_step_id, payload.approved_output
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    except RunExecutionError as error:
        raise HTTPException(status_code=409, detail="Run cannot advance") from error
    return await get_run(run_id, runtime)


@router.post(
    "/runs/{run_id}/image-variants/{variant_id}/retry",
    response_model=RunDetailResponse,
)
async def retry_image_variant(
    run_id: str,
    variant_id: str,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
    platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None,
) -> RunDetailResponse:
    try:
        await runtime.pipeline.retry_image_variant(run_id, variant_id, platform)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    except RunExecutionError as error:
        raise HTTPException(
            status_code=409, detail="Image variant cannot be retried"
        ) from error
    return await get_run(run_id, runtime)


@router.post(
    "/runs/{run_id}/resume",
    response_model=RunAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resume_run(
    run_id: str, runtime: Annotated[StudioRuntime, Depends(get_runtime)]
) -> RunAcceptedResponse:
    try:
        start_step_id = await runtime.pipeline.prepare_resume(run_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    except RunExecutionError as error:
        raise HTTPException(status_code=409, detail="Run cannot be resumed") from error
    try:
        runtime.coordinator.schedule(run_id, start_step_id)
    except DuplicateRunTaskError as error:
        await runtime.pipeline.release_resume_claim(run_id)
        raise HTTPException(
            status_code=409, detail="Run is already scheduled"
        ) from error
    return RunAcceptedResponse(run_id=run_id, status="queued")


@router.post(
    "/step-tests",
    response_model=RunAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_step_test(
    payload: CreateStepTestRequest,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> RunAcceptedResponse:
    try:
        summary = await runtime.pipeline.create_step_test(
            payload.step_id,
            payload.input_override,
            payload.source_run_id,
            payload.config_override,
            payload.platform,
        )
        runtime.coordinator.schedule(summary.run_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Source run not found") from error
    except (ValueError, ValidationError, RunExecutionError) as error:
        raise _service_validation_error() from error
    except DuplicateRunTaskError as error:
        raise HTTPException(
            status_code=409, detail="Run is already scheduled"
        ) from error
    return RunAcceptedResponse(run_id=summary.run_id, status="queued")
