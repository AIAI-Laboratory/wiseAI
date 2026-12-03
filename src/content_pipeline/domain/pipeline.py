from collections.abc import Awaitable
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, SkipValidation

from content_pipeline.domain.runs import StepContext


class StepField(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str
    label: str
    kind: Literal["text", "textarea", "number", "select"]
    required: bool
    default: object | None = None
    options: tuple[str, ...] = ()


class StepExecutor(Protocol):
    def __call__(
        self, input_data: BaseModel, config: BaseModel, context: StepContext
    ) -> Awaitable[BaseModel]: ...


class StepDefinition(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")
    step_id: str
    label: str
    position: int
    step_type: str
    version: int
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    config_model: type[BaseModel]
    fields: tuple[StepField, ...]
    execute: SkipValidation[StepExecutor]


class PipelineDefinition(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)
    version: str
    steps: tuple[StepDefinition, ...]
