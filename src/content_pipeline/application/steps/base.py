from typing import Protocol

from content_pipeline.domain.pipeline import StepDefinition, StepExecutor
from content_pipeline.domain.runs import ArtifactRef

__all__ = ["ArtifactWriter", "StepDefinition", "StepExecutor"]


class ArtifactWriter(Protocol):
    def save(self, run_id: str, content: bytes, media_type: str) -> ArtifactRef: ...
