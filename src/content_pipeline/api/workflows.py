from collections.abc import Mapping
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from content_pipeline.api.dependencies import (
    DuplicateRunTaskError,
    StudioRuntime,
    get_runtime,
)
from content_pipeline.application.pipeline.executor import RunExecutionError
from content_pipeline.domain.workflow import (
    WORKFLOW_NODE_BY_ID,
    WORKFLOW_NODES,
    WorkflowNodeId,
)
from content_pipeline.infrastructure.persistence.repositories import (
    RunRecord,
    StepAttempt,
)

router = APIRouter(prefix="/studio", tags=["workflow"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResearchApprovalRequest(StrictModel):
    research_version: Annotated[StrictInt, Field(gt=0)]


class WorkflowAttemptResponse(StrictModel):
    step_id: str
    attempt: int
    status: str
    input: Any | None = None
    output: Any | None = None
    state: dict[str, Any]
    stale: bool = False
    upstream_versions: dict[str, dict[str, int]] = Field(default_factory=dict)


class WorkflowNodeResponse(StrictModel):
    id: WorkflowNodeId
    dependencies: list[WorkflowNodeId]
    status: str
    latest_version: int | None = None
    available_versions: list[int]
    attempts: list[WorkflowAttemptResponse]


class WorkflowResponse(StrictModel):
    run_id: str
    status: str
    nodes: list[WorkflowNodeResponse]


def _workflow_response(record: RunRecord, registry: Any) -> WorkflowResponse:
    by_step: dict[str, list[StepAttempt]] = {}
    for attempt in record.steps:
        by_step.setdefault(attempt.step_id, []).append(attempt)

    nodes: list[WorkflowNodeResponse] = []
    node_statuses: dict[WorkflowNodeId, str] = {}

    legacy_without_research = record.pipeline_version < 2 and record.run_kind == "full"

    latest_attempt_by_step = {
        step_id: max(attempts, key=lambda item: item.attempt)
        for step_id, attempts in by_step.items()
    }

    def attempt_is_stale(node: Any, attempt: StepAttempt) -> bool:
        if (
            legacy_without_research
            or not node.dependencies
            or attempt.state.get("status") != "succeeded"
        ):
            return False
        references = attempt.state.get("upstream_versions")
        if not isinstance(references, Mapping):
            return True
        expected: dict[str, dict[str, int]] = {}
        for dependency in node.dependencies:
            if node_statuses.get(dependency) != "succeeded":
                return True
            upstream_step_id = WORKFLOW_NODE_BY_ID[dependency].step_ids[-1]
            upstream_attempt = latest_attempt_by_step.get(upstream_step_id)
            if (
                upstream_attempt is None
                or upstream_attempt.state.get("status") != "succeeded"
            ):
                return True
            expected[upstream_step_id] = {
                "attempt": upstream_attempt.attempt,
                "version": registry.get(upstream_step_id).version,
            }
        return dict(references) != expected

    def dependencies_succeeded(node: Any) -> bool:
        return all(
            node_statuses.get(dependency) == "succeeded"
            or (
                legacy_without_research
                and dependency in {"research", "approval"}
                and node_statuses.get(dependency) == "skipped"
            )
            for dependency in node.dependencies
        )

    for node in WORKFLOW_NODES:
        attempts = [
            attempt for step_id in node.step_ids for attempt in by_step.get(step_id, [])
        ]
        latest_by_step = {
            step_id: latest_attempt_by_step[step_id]
            for step_id in node.step_ids
            if step_id in latest_attempt_by_step
        }
        attempts.sort(key=lambda attempt: (attempt.attempt, attempt.step_id))
        statuses = [
            str(latest_by_step[step_id].state.get("status", "unknown"))
            for step_id in node.step_ids
            if step_id in latest_by_step
        ]
        if (
            legacy_without_research
            and node.node_id in {"research", "approval"}
            and not latest_by_step
        ):
            node_status = "skipped"
        elif "running" in statuses:
            node_status = "running"
        elif "awaiting_approval" in statuses:
            node_status = "awaiting_approval"
        elif "failed" in statuses:
            node_status = "failed"
        elif "interrupted" in statuses:
            node_status = "interrupted"
        elif "skipped" in statuses:
            node_status = "skipped" if dependencies_succeeded(node) else "locked"
        elif len(latest_by_step) == len(node.step_ids) and all(
            value == "succeeded" for value in statuses
        ):
            node_status = (
                "stale"
                if any(
                    attempt_is_stale(node, latest_by_step[step_id])
                    for step_id in node.step_ids
                )
                else "succeeded"
            )
        elif latest_by_step and any(
            attempt_is_stale(node, latest_by_step[step_id])
            for step_id in latest_by_step
        ):
            node_status = "stale"
        elif latest_by_step:
            node_status = (
                "locked"
                if not dependencies_succeeded(node)
                else record.status
                if record.status in {"failed", "interrupted"}
                else "running"
                if record.status == "running"
                else "ready"
            )
        elif dependencies_succeeded(node):
            node_status = "ready"
        else:
            node_status = "locked"
        node_statuses[node.node_id] = node_status
        nodes.append(
            WorkflowNodeResponse(
                id=node.node_id,
                dependencies=list(node.dependencies),
                status=node_status,
                latest_version=max((item.attempt for item in attempts), default=None),
                available_versions=sorted({item.attempt for item in attempts}),
                attempts=[
                    WorkflowAttemptResponse(
                        step_id=item.step_id,
                        attempt=item.attempt,
                        status=str(item.state.get("status", "unknown")),
                        input=item.state.get("input"),
                        output=item.state.get("output"),
                        state=item.state,
                        stale=attempt_is_stale(node, item),
                        upstream_versions=(
                            item.state.get("upstream_versions", {})
                            if isinstance(item.state.get("upstream_versions", {}), dict)
                            else {}
                        ),
                    )
                    for item in attempts
                ],
            )
        )
    return WorkflowResponse(run_id=record.run_id, status=record.status, nodes=nodes)


@router.get("/runs/{run_id}/workflow", response_model=WorkflowResponse)
async def get_run_workflow(
    run_id: str, runtime: Annotated[StudioRuntime, Depends(get_runtime)]
) -> WorkflowResponse:
    try:
        record, summary = await runtime.pipeline.get_run_snapshot(run_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    record = RunRecord(
        record.run_id,
        record.pipeline_version,
        record.config_snapshot,
        record.run_kind,
        record.steps,
        summary.status,
    )
    return _workflow_response(record, runtime.pipeline.registry)


@router.post(
    "/runs/{run_id}/nodes/{node_id}/regenerate",
    response_model=WorkflowResponse,
)
async def regenerate_workflow_node(
    run_id: str,
    node_id: str,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> WorkflowResponse:
    if node_id not in {"research", "analysis", "content", "image"}:
        raise HTTPException(status_code=422, detail="Node cannot be regenerated")
    try:
        await runtime.pipeline.regenerate_node(run_id, cast(WorkflowNodeId, node_id))
        record, summary = await runtime.pipeline.get_run_snapshot(run_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    except RunExecutionError as error:
        raise HTTPException(
            status_code=409, detail="Workflow node regeneration conflict"
        ) from error
    record = RunRecord(
        record.run_id,
        record.pipeline_version,
        record.config_snapshot,
        record.run_kind,
        record.steps,
        summary.status,
    )
    return _workflow_response(record, runtime.pipeline.registry)


@router.post(
    "/runs/{run_id}/research/approve",
    status_code=status.HTTP_202_ACCEPTED,
)
async def approve_research(
    run_id: str,
    payload: ResearchApprovalRequest,
    runtime: Annotated[StudioRuntime, Depends(get_runtime)],
) -> dict[str, str]:
    await runtime.coordinator.wait_for_run(run_id)
    try:
        await runtime.pipeline.approve_research(run_id, payload.research_version)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found") from error
    except (RunExecutionError, ValueError) as error:
        raise HTTPException(
            status_code=409, detail="Research approval conflict"
        ) from error

    try:
        runtime.coordinator.schedule(run_id, "normalize_brief")
    except DuplicateRunTaskError as error:
        await runtime.pipeline.restore_research_approval(
            run_id, payload.research_version
        )
        raise HTTPException(
            status_code=409, detail="Research approval scheduling failed"
        ) from error
    return {"run_id": run_id, "status": "queued"}
