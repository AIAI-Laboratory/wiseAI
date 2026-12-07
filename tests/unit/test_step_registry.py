import pytest
from pydantic import BaseModel

from content_pipeline.application.steps.base import StepDefinition
from content_pipeline.application.steps.definitions import (
    STEP_IDS,
    build_default_registry,
)
from content_pipeline.application.steps.registry import StepRegistry
from content_pipeline.domain.workflow import WORKFLOW_NODES, is_attempt_stale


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
        "Research web",
        "Approve research",
        "Normalize brief",
        "Optimize input",
        "Generate posts",
        "Generate image prompts",
        "Generate image",
    )
    assert tuple(step.position for step in steps) == tuple(range(1, 9))
    assert all(registry.get(step_id).execute is executor for step_id in STEP_IDS)
    assert all(isinstance(step, StepDefinition) for step in steps)
    metadata_steps = registry.public_metadata()["steps"]
    expected_metadata = [
        ("Input", 1),
        ("Research web", 2),
        ("Approve research", 3),
        ("Normalize brief", 4),
        ("Optimize input", 5),
        ("Generate posts", 6),
        ("Generate image prompts", 7),
        ("Generate image", 8),
    ]
    assert [
        (step["label"], step["position"])
        for step in metadata_steps  # type: ignore[union-attr]
    ] == expected_metadata


def test_workflow_nodes_have_fixed_order_dependencies_and_existing_step_groups():
    assert tuple(node.node_id for node in WORKFLOW_NODES) == (
        "idea",
        "research",
        "approval",
        "analysis",
        "content",
        "image",
    )
    assert tuple(
        (node.node_id, node.dependencies, node.step_ids) for node in WORKFLOW_NODES
    ) == (
        ("idea", (), ("input",)),
        ("research", ("idea",), ("research_web",)),
        ("approval", ("research",), ("approve_research",)),
        ("analysis", ("idea", "approval"), ("normalize_brief", "optimize_input")),
        ("content", ("analysis",), ("generate_posts",)),
        (
            "image",
            ("content",),
            ("generate_image_prompts", "generate_image"),
        ),
    )


def test_stale_attempt_is_derived_from_upstream_attempt_and_version_references():
    recorded = {
        "input": {"attempt": 1, "version": 1},
        "approve_research": {"attempt": 2, "version": 1},
    }
    assert not is_attempt_stale(
        {"status": "succeeded", "upstream_versions": recorded},
        {
            "input": {"attempt": 1, "version": 1},
            "approve_research": {"attempt": 2, "version": 1},
        },
    )
    assert is_attempt_stale(
        {"status": "succeeded", "upstream_versions": recorded},
        {
            "input": {"attempt": 1, "version": 1},
            "approve_research": {"attempt": 3, "version": 1},
        },
    )
    assert not is_attempt_stale({"status": "failed"}, {})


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


def test_registry_places_approval_gate_after_research():
    assert STEP_IDS == (
        "input",
        "research_web",
        "approve_research",
        "normalize_brief",
        "optimize_input",
        "generate_posts",
        "generate_image_prompts",
        "generate_image",
    )
