from pydantic import BaseModel

from content_pipeline.domain.pipeline import StepDefinition


def validate_step_input(step: StepDefinition, raw_input: object) -> BaseModel:
    return step.input_model.model_validate(raw_input)
