"""Starter workflows offered by New workflow."""

from collections.abc import Callable
from typing import Any

STEP = 340

DEFAULT_SOCIAL_FORMAT = (
    "Keep the user's original prompt structure, section layout, lighting, styling, and visual rules intact — "
    "give every slot a visibly distinct pose, camera angle, framing distance, and hand/product interaction:\n"
    "- Slot 1 (Hero Banner 16:9): wide horizontal composition with subject off-center and clean negative space for campaign copy.\n"
    "- Slot 2 (Hero Square 1:1): straight-on 3/4 portrait, confident direct gaze, holding product upright near chest.\n"
    "- Slot 3 (Beauty Close-Up 1:1): tight close-up focusing on KOL face and product held near cheek/jawline to showcase texture and label detail.\n"
    "- Slot 4 (Lifestyle In-Use 1:1): candid 45-degree angle mid-application or holding dropper/product casually at shoulder height.\n"
    "- Slot 5+ (Editorial Alternate 1:1): fresh camera angle (slightly high or low), opposite hand grip and alternate head turn keeping the exact same visual system."
)


def generate_data(prompt: str, inputs: list[str], *, aspect: str = "auto") -> dict[str, Any]:
    return {
        "prompt": prompt,
        "inputs": inputs,
        "aspect": aspect,
        "size": "1k",
        "quality": "standard",
        "count": 1,
        "transparent": False,
        "avoid": "",
        "autoImprove": False,
        "folder": None,
    }


def _image(node_id: str, x: int, y: int) -> dict[str, Any]:
    return {"id": node_id, "type": "image", "position": {"x": x, "y": y}, "data": {"asset": None}}


def _edge(source: str, target: str, source_handle: str | None = None, target_handle: str | None = None) -> dict[str, Any]:
    edge: dict[str, Any] = {
        "id": f"e-{source}-{source_handle or 'out'}-{target}-{target_handle or 'in'}",
        "source": source,
        "target": target,
    }
    if source_handle:
        edge["sourceHandle"] = source_handle
    if target_handle:
        edge["targetHandle"] = target_handle
    return edge


def _social_set_graph() -> dict[str, Any]:
    gen_specs = [
        ("g1", -512, "16:9", "p1"),
        ("g2", -256, "1:1", "p2"),
        ("g3", 0, "1:1", "p3"),
        ("g4", 256, "1:1", "p4"),
        ("g5", 512, "1:1", "p5"),
    ]
    nodes: list[dict[str, Any]] = [
        {"id": "k1", "type": "kol", "position": {"x": 0, "y": -150}, "data": {"assets": [], "notes": ""}},
        {"id": "prod1", "type": "product", "position": {"x": 0, "y": 150}, "data": {"assets": [], "notes": ""}},
        {
            "id": "p1",
            "type": "promptPlan",
            "position": {"x": 360, "y": -40},
            "data": {
                "prompt": "",
                "styleFormat": DEFAULT_SOCIAL_FORMAT,
                "count": 5,
                "inputs": ["k1", "prod1"],
            },
        },
    ]
    edges: list[dict[str, Any]] = [_edge("k1", "p1"), _edge("prod1", "p1")]
    for gid, y, aspect, handle in gen_specs:
        nodes.append(
            {
                "id": gid,
                "type": "generate",
                "position": {"x": 780, "y": y},
                "data": generate_data("", [], aspect=aspect),
            }
        )
        edges.append(_edge("p1", gid, source_handle=handle))
    return {"nodes": nodes, "edges": edges}


def _video_3d_graph() -> dict[str, Any]:
    gen_specs = [
        ("g1", -256, "9:16", "p1"),
        ("g2", 0, "9:16", "p2"),
        ("g3", 256, "9:16", "p3"),
    ]
    nodes: list[dict[str, Any]] = [
        {"id": "k1", "type": "kol", "position": {"x": 0, "y": -150}, "data": {"assets": [], "notes": ""}},
        {"id": "prod1", "type": "product", "position": {"x": 0, "y": 150}, "data": {"assets": [], "notes": ""}},
        {
            "id": "p1",
            "type": "promptPlan",
            "position": {"x": 360, "y": -40},
            "data": {
                "prompt": "",
                "styleFormat": DEFAULT_SOCIAL_FORMAT,
                "count": 3,
                "inputs": ["k1", "prod1"],
            },
        },
        {
            "id": "v1",
            "type": "video3d",
            "position": {"x": 1160, "y": 0},
            "data": {
                "prompt": "Clear 3D Studio Motion explainer breaking down the idea with hook, architecture diagram, 3-step loop, compare, chart, voiceover, and SFX.",
                "style": "editorial",
                "aspect": "9:16",
                "duration": 8,
                "fps": 24,
                "voice": "en-US-AndrewMultilingualNeural",
                "bgm": "upbeat",
                "hud": False,
                "captions": False,
                "inputs": ["g1", "g2", "g3"],
                "folder": None,
            },
        },
    ]
    edges: list[dict[str, Any]] = [_edge("k1", "p1"), _edge("prod1", "p1")]
    for gid, y, aspect, handle in gen_specs:
        nodes.append(
            {
                "id": gid,
                "type": "generate",
                "position": {"x": 760, "y": y},
                "data": generate_data("", [], aspect=aspect),
            }
        )
        edges.append(_edge("p1", gid, source_handle=handle))
        edges.append(_edge(gid, "v1"))
    return {"nodes": nodes, "edges": edges}


STARTERS: dict[str, tuple[str, Callable[[], dict[str, Any]]]] = {
    "blank": ("Untitled workflow", lambda: {"nodes": [], "edges": []}),
    "social_set": ("Social Campaign · KOL + Product", _social_set_graph),
    "video_3d": ("3D Video Promo Reel", _video_3d_graph),
    "combine": (
        "Combine two images",
        lambda: {
            "nodes": [
                _image("i1", 0, -170),
                _image("i2", 0, 170),
                {
                    "id": "g1",
                    "type": "generate",
                    "position": {"x": STEP, "y": 0},
                    "data": generate_data("Put image 2 into image 1, matching the lighting", ["i1", "i2"]),
                },
            ],
            "edges": [_edge("i1", "g1"), _edge("i2", "g1")],
        },
    ),
    "cutout": (
        "Cut out and place",
        lambda: {
            "nodes": [
                _image("i1", 0, 0),
                {"id": "r1", "type": "removeBackground", "position": {"x": STEP, "y": 0}, "data": {"folder": None, "quality": "standard"}},
                {
                    "id": "g1",
                    "type": "generate",
                    "position": {"x": STEP * 2, "y": 0},
                    "data": generate_data("Place the subject from image 1 on a clean studio backdrop with soft shadows", ["r1"]),
                },
            ],
            "edges": [_edge("i1", "r1"), _edge("r1", "g1")],
        },
    ),
}


def build(starter: str) -> tuple[str, dict[str, Any]]:
    name, make = STARTERS.get(starter, STARTERS["blank"])
    return name, make()
