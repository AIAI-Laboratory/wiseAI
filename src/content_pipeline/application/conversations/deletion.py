from __future__ import annotations

import logging
from typing import Any, Protocol

from sqlalchemy import delete, select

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

logger = logging.getLogger(__name__)


class ArtifactDeleter(Protocol):
    def delete(self, artifact_id: str) -> None: ...


class ConversationNotFound(LookupError):
    pass

class ConversationHasActiveRuns(RuntimeError):
    pass



class ConversationHasPendingWork(RuntimeError):
    pass


def _artifact_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "artifact_id" and isinstance(item, str):
                found.add(item)
            found.update(_artifact_ids(item))
    elif isinstance(value, list):
        for item in value:
            found.update(_artifact_ids(item))
    return found


class ConversationDeletionService:
    def __init__(self, database: Database, artifact_store: ArtifactDeleter) -> None:
        self.database = database
        self.artifact_store = artifact_store

    async def delete(self, conversation_id: str) -> None:
        async with self.database.session() as session:
            conversation = await session.get(ConversationModel, conversation_id)
            if conversation is None:
                raise ConversationNotFound(conversation_id)
            events = list(
                await session.scalars(
                    select(ConversationEventModel).where(
                        ConversationEventModel.conversation_id == conversation_id
                    )
                )
            )
            run_ids = {
                event.reference_id for event in events if event.kind == "run"
            }
            image_ids = {
                event.reference_id for event in events if event.kind == "image"
            }
            active_run = await session.scalar(
                select(RunModel.run_id).where(
                    RunModel.run_id.in_(run_ids or {""}),
                    RunModel.status.in_(("queued", "running")),
                )
            )
            if active_run is not None:
                raise ConversationHasActiveRuns(conversation_id)

            pending_chat = await session.scalar(
                select(ChatMessageModel.id).where(
                    ChatMessageModel.conversation_id == conversation_id,
                    ChatMessageModel.status == "pending",
                ).limit(1)
            )
            pending_image = await session.scalar(
                select(ImageRequestModel.id)
                .join(
                    ConversationEventModel,
                    ConversationEventModel.reference_id == ImageRequestModel.id,
                )
                .where(
                    ConversationEventModel.conversation_id == conversation_id,
                    ConversationEventModel.kind == "image",
                    ImageRequestModel.status == "pending",
                )
                .limit(1)
            )
            if pending_chat is not None or pending_image is not None:
                raise ConversationHasPendingWork(conversation_id)

            conversation.deleting = True
            await session.flush()

            linked_steps = list(
                await session.scalars(
                    select(RunStepModel).where(RunStepModel.run_id.in_(run_ids or {""}))
                )
            )
            linked_artifacts = set().union(
                *(_artifact_ids(step.state) for step in linked_steps)
            ) if linked_steps else set()
            linked_artifacts.update(
                await session.scalars(
                    select(ArtifactModel.artifact_id).where(
                        ArtifactModel.run_id.in_(run_ids or {""})
                    )
                )
            )
            linked_images = list(
                await session.scalars(
                    select(ImageRequestModel).where(
                        ImageRequestModel.id.in_(image_ids or {""})
                    )
                )
            )
            for image in linked_images:
                if image.source_artifact_id:
                    linked_artifacts.add(image.source_artifact_id)
                if image.result_artifact_id:
                    linked_artifacts.add(image.result_artifact_id)
            result_artifact_ids = {
                image.result_artifact_id
                for image in linked_images
                if image.result_artifact_id is not None
            }

            surviving_references: set[str] = set()
            surviving_artifacts = await session.scalars(
                select(ArtifactModel).where(~ArtifactModel.run_id.in_(run_ids or {""}))
            )
            surviving_references.update(row.artifact_id for row in surviving_artifacts)
            surviving_images = await session.scalars(
                select(ImageRequestModel).where(
                    ~ImageRequestModel.id.in_(image_ids or {""})
                )
            )
            for image in surviving_images:
                if image.source_artifact_id:
                    surviving_references.add(image.source_artifact_id)
                if image.result_artifact_id:
                    surviving_references.add(image.result_artifact_id)
            surviving_generations = await session.scalars(
                select(ImageGenerationModel).where(
                    ~ImageGenerationModel.artifact_id.in_(result_artifact_ids or {""})
                )
            )
            for generation in surviving_generations:
                surviving_references.add(generation.artifact_id)
                surviving_references.add(generation.source_artifact_id)
            surviving_steps = await session.scalars(
                select(RunStepModel).where(~RunStepModel.run_id.in_(run_ids or {""}))
            )
            for step in surviving_steps:
                surviving_references.update(_artifact_ids(step.state))
            for artifact_id in linked_artifacts - surviving_references:
                session.add(ArtifactDeletionModel(artifact_id=artifact_id))
            await session.execute(
                delete(ArtifactModel).where(
                    ArtifactModel.run_id.in_(run_ids or {""})
                )
            )

            await session.execute(
                delete(ChatMessageModel).where(
                    ChatMessageModel.conversation_id == conversation_id
                )
            )
            await session.execute(
                delete(ConversationActionModel).where(
                    ConversationActionModel.conversation_id == conversation_id
                )
            )
            await session.execute(
                delete(ConversationEventModel).where(
                    ConversationEventModel.conversation_id == conversation_id
                )
            )
            await session.execute(
                delete(RunStepModel).where(RunStepModel.run_id.in_(run_ids or {""}))
            )
            await session.execute(
                delete(RunModel).where(RunModel.run_id.in_(run_ids or {""}))
            )
            await session.execute(
                delete(ImageRequestModel).where(
                    ImageRequestModel.id.in_(image_ids or {""})
                )
            )
            if result_artifact_ids:
                await session.execute(
                    delete(ImageGenerationModel).where(
                        ImageGenerationModel.artifact_id.in_(result_artifact_ids)
                    )
                )
            await session.delete(conversation)
            await session.commit()

        await self.cleanup_pending_artifacts()

    async def cleanup_pending_artifacts(self) -> int:
        async with self.database.session() as session:
            artifact_ids = list(
                await session.scalars(
                    select(ArtifactDeletionModel.artifact_id).order_by(
                        ArtifactDeletionModel.artifact_id
                    )
                )
            )

        cleaned = 0
        for artifact_id in artifact_ids:
            try:
                self.artifact_store.delete(artifact_id)
            except Exception:
                logger.exception("Artifact cleanup failed for %s", artifact_id)
                continue
            async with self.database.session() as session:
                await session.execute(
                    delete(ArtifactDeletionModel).where(
                        ArtifactDeletionModel.artifact_id == artifact_id
                    )
                )
                await session.commit()
            cleaned += 1
        return cleaned
