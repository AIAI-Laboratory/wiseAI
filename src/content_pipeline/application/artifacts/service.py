from typing import BinaryIO, Protocol

from content_pipeline.adapters.artifacts.filesystem import FilesystemArtifactStore
from content_pipeline.infrastructure.persistence.repositories import ArtifactRecord


class ArtifactReader(Protocol):
    async def get(self, artifact_id: str) -> ArtifactRecord: ...


class ArtifactNotFoundError(LookupError):
    """Raised when an artifact is not registered or its bytes are unavailable."""


class ArtifactService:
    def __init__(
        self, repository: ArtifactReader, store: FilesystemArtifactStore
    ) -> None:
        self._repository = repository
        self._store = store

    async def open(self, artifact_id: str) -> tuple[BinaryIO, str]:
        try:
            record = await self._repository.get(artifact_id)
            stream, _ = self._store.open(artifact_id)
        except (KeyError, ValueError, FileNotFoundError) as error:
            raise ArtifactNotFoundError(artifact_id) from error
        return stream, record.media_type
