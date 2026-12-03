import pytest
from pydantic import BaseModel

from content_pipeline.application.steps.base import StepDefinition
from content_pipeline.application.steps.definitions import (
    STEP_IDS,
    build_default_registry,
)
from content_pipeline.application.steps.registry import StepRegistry


class Model(BaseModel):
    value: str = ""


async def executor(input_data, config, context):
    return input_data


def test_registry_has_exact_order_and_injected_executors():
    registry = build_default_registry({step_id: executor for step_id in STEP_IDS})
    steps = registry.pipeline().steps
    assert tuple(step.step_id for step in steps) == STEP_IDS
    assert tuple(step.label for step in steps) == (
        "Input",
        "Normalize brief",
        "Optimize input",
        "Generate posts",
        "Generate image prompts",
        "Generate image",
    )
    assert tuple(step.position for step in steps) == (1, 2, 3, 4, 5, 6)
    assert all(registry.get(step_id).execute is executor for step_id in STEP_IDS)
    assert all(isinstance(step, StepDefinition) for step in steps)
    metadata_steps = registry.public_metadata()["steps"]
    expected_metadata = [
        ("Input", 1),
        ("Normalize brief", 2),
        ("Optimize input", 3),
        ("Generate posts", 4),
        ("Generate image prompts", 5),
        ("Generate image", 6),
    ]
    assert [
        (step["label"], step["position"])
        for step in metadata_steps  # type: ignore[union-attr]
    ] == expected_metadata


def test_registry_rejects_duplicate_ids():
    registry = StepRegistry()
    definition = StepDefinition(
        step_id="one",
        label="One",
        position=1,
        step_type="text",
        version=1,
        input_model=Model,
        output_model=Model,
        config_model=Model,
        fields=(),
        execute=executor,
    )
    registry.register(definition)
    with pytest.raises(ValueError, match="one"):
        registry.register(definition)


def test_registry_requires_exact_executor_keys():
    with pytest.raises(ValueError, match="input"):
        build_default_registry({})
    bindings = {step_id: executor for step_id in STEP_IDS}
    bindings["unexpected"] = executor
    with pytest.raises(ValueError, match="unexpected"):
        build_default_registry(bindings)


def test_public_metadata_excludes_callables():
    registry = build_default_registry({step_id: executor for step_id in STEP_IDS})
    metadata = registry.public_metadata()
    serialized = str(metadata)
    assert len(metadata["steps"]) == len(STEP_IDS)  # type: ignore[arg-type]
    assert "execute" not in serialized
    assert "executor" not in serialized
    assert "credential" not in serialized.lower()
    assert "model_id" not in serialized.lower()
