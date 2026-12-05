from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

type WorkflowNodeId = Literal[
    "idea", "research", "approval", "analysis", "content", "image"
]


@dataclass(frozen=True)
class WorkflowNode:
    node_id: WorkflowNodeId
    dependencies: tuple[WorkflowNodeId, ...]
    step_ids: tuple[str, ...]


WORKFLOW_NODES = (
    WorkflowNode("idea", (), ("input",)),
    WorkflowNode("research", ("idea",), ("research_web",)),
    WorkflowNode("approval", ("research",), ("approve_research",)),
    WorkflowNode(
        "analysis",
        ("idea", "approval"),
        ("normalize_brief", "optimize_input"),
    ),
    WorkflowNode("content", ("analysis",), ("generate_posts",)),
    WorkflowNode(
        "image",
        ("content",),
        ("generate_image_prompts", "generate_image"),
    ),
)

WORKFLOW_NODE_BY_ID: Mapping[WorkflowNodeId, WorkflowNode] = MappingProxyType(
    {node.node_id: node for node in WORKFLOW_NODES}
)
STEP_TO_WORKFLOW_NODE: Mapping[str, WorkflowNodeId] = MappingProxyType(
    {step_id: node.node_id for node in WORKFLOW_NODES for step_id in node.step_ids}
)


def is_attempt_stale(
    state: Mapping[str, Any],
    current_upstream_versions: Mapping[str, Mapping[str, int]],
) -> bool:
    """Return whether a successful attempt's recorded upstream refs are outdated."""
    if state.get("status") != "succeeded":
        return False
    recorded = state.get("upstream_versions")
    if not isinstance(recorded, Mapping):
        return False
    return dict(recorded) != dict(current_upstream_versions)
