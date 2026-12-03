from content_pipeline.application.steps.base import StepDefinition
from content_pipeline.domain.pipeline import PipelineDefinition


class StepRegistry:
    def __init__(self) -> None:
        self._steps: dict[str, StepDefinition] = {}

    def register(self, definition: StepDefinition) -> None:
        if definition.step_id in self._steps:
            raise ValueError(f"step already registered: {definition.step_id}")
        self._steps[definition.step_id] = definition

    def get(self, step_id: str) -> StepDefinition:
        try:
            return self._steps[step_id]
        except KeyError as error:
            raise KeyError(f"unknown step: {step_id}") from error

    def pipeline(self) -> PipelineDefinition:
        return PipelineDefinition(version="1", steps=tuple(self._steps.values()))

    def public_metadata(self) -> dict[str, object]:
        return {
            "version": "1",
            "steps": [
                {
                    "id": step.step_id,
                    "label": step.label,
                    "position": step.position,
                    "type": step.step_type,
                    "version": step.version,
                    "input_schema": step.input_model.model_json_schema(),
                    "output_schema": step.output_model.model_json_schema(),
                    "config_schema": step.config_model.model_json_schema(),
                    "fields": [field.model_dump(mode="json") for field in step.fields],
                }
                for step in self._steps.values()
            ],
        }

    def metadata(self) -> dict[str, object]:
        return self.public_metadata()
