from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict


class ArtifactRef(BaseModel):
    model_config = ConfigDict(frozen=True)
    artifact_id: str
    media_type: str


class StepContext(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)
    run_id: str
    step_id: str
    upstream_outputs: Mapping[str, object]
    config: Mapping[str, object]
    previous_output: object | None = None
    retry_variant_id: str | None = None
    retry_attempt: int = 1
