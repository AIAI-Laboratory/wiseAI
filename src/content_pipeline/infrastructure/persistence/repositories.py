from dataclasses import dataclass
from typing import Any, cast
from uuid import uuid4

from sqlalchemy import Table, select, update
from sqlalchemy.engine import CursorResult

from content_pipeline.domain.runs import ArtifactRef
from content_pipeline.infrastructure.persistence.database import Database
from content_pipeline.infrastructure.persistence.models import (
    ArtifactModel,
    PipelineConfigModel,
    RunModel,
    RunStepModel,
)


@dataclass(frozen=True)
class ArtifactRecord:
    artifact_id: str
    run_id: str
    media_type: str


@dataclass(frozen=True)
class PipelineConfig:
    config: dict[str, Any]


@dataclass(frozen=True)
class StepAttempt:
    step_id: str
    attempt: int
    state: dict[str, Any]


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    pipeline_version: int
    config_snapshot: dict[str, Any]
    run_kind: str
    steps: list[StepAttempt]
    status: str = "running"


class PipelineConfigRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def get_current(self) -> PipelineConfig:
        async with self.database.session() as session:
            row = await session.scalar(
                select(PipelineConfigModel).order_by(PipelineConfigModel.id.desc())
            )
            return PipelineConfig(row.config if row else {})

    async def save(self, config: dict[str, Any]) -> PipelineConfig:
        async with self.database.session() as session:
            session.add(PipelineConfigModel(config=config))
            await session.commit()
            return PipelineConfig(config)


class RunRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create_run(
        self,
        pipeline_version: int,
        config_snapshot: dict[str, Any],
        run_kind: str,
        status: str = "running",
    ) -> RunRecord:
        run_id = uuid4().hex
        async with self.database.session() as session:
            session.add(
                RunModel(
                    run_id=run_id,
                    pipeline_version=pipeline_version,
                    config_snapshot=config_snapshot,
                    run_kind=run_kind,
                    status=status,
                )
            )
            await session.commit()
        return RunRecord(
            run_id, pipeline_version, config_snapshot, run_kind, [], status
        )

    async def save_step_state(
        self, run_id: str, step_id: str, state: dict[str, Any], position: int
    ) -> None:
        async with self.database.session() as session:
            attempt = int(state.get("attempt", 1))
            row = await session.scalar(
                select(RunStepModel).where(
                    RunStepModel.run_id == run_id,
                    RunStepModel.step_id == step_id,
                    RunStepModel.attempt == attempt,
                )
            )
            if row is None:
                session.add(
                    RunStepModel(
                        run_id=run_id,
                        step_id=step_id,
                        position=position,
                        attempt=attempt,
                        state=state,
                    )
                )
            else:
                row.position = position
                row.state = state
            await session.commit()

    async def set_run_status(self, run_id: str, status: str) -> None:
        async with self.database.session() as session:
            row = await session.get(RunModel, run_id)
            if row is None:
                raise KeyError(run_id)
            row.status = status
            await session.commit()

    async def claim_failed_run(self, run_id: str) -> bool:
        return await self._transition_run_status(run_id, "failed", "running")

    async def approve_research(
        self,
        run_id: str,
        research_version: int,
        approved_input: dict[str, Any],
        approved_output: dict[str, Any],
    ) -> bool:
        async with self.database.session() as session:
            run_table = cast(Table, RunModel.__table__)
            result = await session.execute(
                update(run_table)
                .where(
                    run_table.c.run_id == run_id,
                    run_table.c.status == "awaiting_approval",
                )
                .values(status="running")
            )
            if cast(CursorResult[Any], result).rowcount != 1:
                await session.rollback()
                return False

            run = await session.get(RunModel, run_id)
            if (
                run is None
                or run.run_kind != "full"
                or run.config_snapshot.get("__execution_mode__") != "automatic"
            ):
                await session.rollback()
                return False

            attempts = list(
                await session.scalars(
                    select(RunStepModel).where(
                        RunStepModel.run_id == run_id,
                        RunStepModel.step_id == "research_web",
                    )
                )
            )
            latest_research = max(attempts, key=lambda item: item.attempt, default=None)
            if (
                latest_research is None
                or latest_research.attempt != research_version
                or latest_research.state.get("status") != "succeeded"
                or latest_research.state.get("output") != approved_input.get("research")
            ):
                await session.rollback()
                return False

            gate = await session.scalar(
                select(RunStepModel).where(
                    RunStepModel.run_id == run_id,
                    RunStepModel.step_id == "approve_research",
                    RunStepModel.state["status"].as_string() == "awaiting_approval",
                    RunStepModel.state["research_version"].as_integer()
                    == research_version,
                )
            )
            if gate is None:
                await session.rollback()
                return False
            gate.state = {
                **gate.state,
                "input": approved_input,
                "output": approved_output,
                "research_version": research_version,
                "status": "succeeded",
            }
            await session.commit()
            return True

    async def restore_research_approval(
        self, run_id: str, research_version: int
    ) -> bool:
        async with self.database.session() as session:
            run_table = cast(Table, RunModel.__table__)
            result = await session.execute(
                update(run_table)
                .where(
                    run_table.c.run_id == run_id,
                    run_table.c.status == "running",
                )
                .values(status="awaiting_approval")
            )
            if cast(CursorResult[Any], result).rowcount != 1:
                await session.rollback()
                return False

            gate = await session.scalar(
                select(RunStepModel)
                .where(
                    RunStepModel.run_id == run_id,
                    RunStepModel.step_id == "approve_research",
                    RunStepModel.state["status"].as_string() == "succeeded",
                    RunStepModel.state["research_version"].as_integer()
                    == research_version,
                )
                .order_by(RunStepModel.attempt.desc())
            )
            if gate is None:
                await session.rollback()
                return False
            gate_state = dict(gate.state)
            gate_state.pop("output", None)
            gate_state["status"] = "awaiting_approval"
            gate.state = gate_state
            await session.commit()
            return True

    async def claim_run_for_regeneration(self, run_id: str) -> bool:
        async with self.database.session() as session:
            run_table = cast(Table, RunModel.__table__)
            result = await session.execute(
                update(run_table)
                .where(
                    run_table.c.run_id == run_id,
                    run_table.c.status.in_(
                        ("awaiting_approval", "failed", "succeeded", "interrupted")
                    ),
                )
                .values(status="running")
            )
            await session.commit()
            return cast(CursorResult[Any], result).rowcount == 1

    async def release_failed_run_claim(self, run_id: str) -> bool:
        return await self._transition_run_status(run_id, "running", "failed")

    async def claim_manual_run(self, run_id: str, expected_status: str) -> bool:
        if expected_status not in {"ready", "awaiting_review", "failed"}:
            return False
        return await self._transition_run_status(run_id, expected_status, "running")

    async def _transition_run_status(
        self, run_id: str, expected_status: str, new_status: str
    ) -> bool:
        async with self.database.session() as session:
            run_table = cast(Table, RunModel.__table__)
            result = await session.execute(
                update(run_table)
                .where(
                    run_table.c.run_id == run_id,
                    run_table.c.status == expected_status,
                )
                .values(status=new_status)
            )
            await session.commit()
            return cast(CursorResult[Any], result).rowcount == 1

    async def mark_running_interrupted(self) -> int:
        async with self.database.session() as session:
            changed = 0
            running_runs = await session.scalars(
                select(RunModel).where(RunModel.status.in_(("queued", "running")))
            )
            for run_row in running_runs:
                run_row.status = "interrupted"
                changed += 1

            running_steps = await session.scalars(select(RunStepModel))
            for step_row in running_steps:
                if step_row.state.get("status") == "running":
                    step_row.state = {
                        **step_row.state,
                        "status": "interrupted",
                        "error": {
                            "code": "interrupted",
                            "message": "Run was interrupted by process restart",
                        },
                    }
            await session.commit()
            return changed

    async def get_run(self, run_id: str) -> RunRecord:
        async with self.database.session() as session:
            row = await session.get(RunModel, run_id)
            if row is None:
                raise KeyError(run_id)
            result = await session.scalars(
                select(RunStepModel)
                .where(RunStepModel.run_id == run_id)
                .order_by(RunStepModel.position, RunStepModel.attempt)
            )
            steps = [
                StepAttempt(item.step_id, item.attempt, item.state) for item in result
            ]
            return RunRecord(
                run_id,
                row.pipeline_version,
                row.config_snapshot,
                row.run_kind,
                steps,
                row.status,
            )


class ArtifactRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def record(self, run_id: str, artifact_ref: ArtifactRef) -> None:
        async with self.database.session() as session:
            session.add(
                ArtifactModel(
                    artifact_id=artifact_ref.artifact_id,
                    run_id=run_id,
                    media_type=artifact_ref.media_type,
                )
            )
            await session.commit()

    async def get(self, artifact_id: str) -> ArtifactRecord:
        async with self.database.session() as session:
            row = await session.get(ArtifactModel, artifact_id)
            if row is None:
                raise KeyError(artifact_id)
            return ArtifactRecord(row.artifact_id, row.run_id, row.media_type)
