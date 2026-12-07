import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from fastapi import Request

from content_pipeline.adapters.artifacts.filesystem import FilesystemArtifactStore
from content_pipeline.application.artifacts.service import ArtifactService
from content_pipeline.application.pipeline.service import PipelineService
from content_pipeline.application.steps.registry import StepRegistry
from content_pipeline.infrastructure.persistence.database import Database

logger = logging.getLogger(__name__)


class DuplicateRunTaskError(RuntimeError):
    """Raised when a run already has an active execution task."""


class RunTaskCoordinator:
    def __init__(self, pipeline: PipelineService) -> None:
        self._pipeline = pipeline
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def schedule(self, run_id: str, start_step_id: str | None = None) -> None:
        current = self._tasks.get(run_id)
        if current is not None and not current.done():
            raise DuplicateRunTaskError(run_id)
        task = asyncio.create_task(self._pipeline.execute(run_id, start_step_id))
        self._tasks[run_id] = task
        task.add_done_callback(lambda completed: self._observe(run_id, completed))

    async def wait_for_run(self, run_id: str) -> None:
        task = self._tasks.get(run_id)
        if task is None:
            return
        await asyncio.gather(task, return_exceptions=True)
        if self._tasks.get(run_id) is task:
            self._tasks.pop(run_id)

    def _observe(self, run_id: str, task: asyncio.Task[Any]) -> None:
        if self._tasks.get(run_id) is task:
            self._tasks.pop(run_id)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            logger.error(
                "Studio run execution failed",
                exc_info=(type(error), error, error.__traceback__),
                extra={"run_id": run_id},
            )

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()


@dataclass
class StudioRuntime:
    database: Database
    registry: StepRegistry
    artifact_store: FilesystemArtifactStore
    pipeline: PipelineService
    artifacts: ArtifactService
    coordinator: RunTaskCoordinator
    platform_config: Any


def get_runtime(request: Request) -> StudioRuntime:
    runtime: object = getattr(request.app.state, "studio_runtime", None)
    if not isinstance(runtime, StudioRuntime):
        raise RuntimeError("Studio runtime is not available")
    return runtime
