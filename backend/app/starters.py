"""Starter workflows offered by New workflow."""
import json
from pathlib import Path

from PIL import Image, ImageOps

from . import config, db

STEP = 340

SOCIAL_STYLE_PROMPT = (
    "Create an organic luxury commercial product photography shoot. Use every connected product photo as an exact visual reference; preserve "
    "the real product shape, structure, branding, label, materials, transparency, proportions, colors and visible contents exactly. Never redesign, "
    "replace, distort or invent product details. If a KOL reference is connected, preserve that person's identity and appearance. Stage the product "
    "naturally in a lush forest, resting on dense deep-green moss with realistic physical support; if angled, support it with moss, bark or small rocks "
    "touching it naturally so it never floats. Use a cinematic low-angle advertising perspective at a comfortable medium distance, keeping the entire "
    "product visible. Place it slightly below center and leave generous clean upper negative space. Frame it with forest foliage, pine branches and "
    "woodland textures; add soft morning mist, diffused natural light, realistic reflections, material rendering, contact shadows and subtle moisture "
    "only where physically plausible for the product. Use softly blurred moss, pine needles and rocks in the foreground without obscuring the subject; "
    "fade the background into deep greens, earthy shadows and cinematic bokeh. Emphasize faithful product identity, believable grounding, realistic "
    "light interaction, sharp focus, detailed textures and premium luxury campaign art direction. Photorealistic high-end e-commerce advertising. "
    "Do not add unverified claims, prices, promotions, guarantees, extra logos or legible text; do not alter existing branding."
)


def generate_data(prompt: str, inputs: list[str]) -> dict:
    return {"prompt": prompt, "inputs": inputs, "aspect": "auto", "size": "1k", "quality": "standard", "count": 1,
            "transparent": False, "avoid": "", "autoImprove": False, "folder": None}


def _image(node_id: str, x: int, y: int, asset: str | None = None) -> dict:
    return {"id": node_id, "type": "image", "position": {"x": x, "y": y}, "data": {"asset": asset}}


def _default_kol_asset_id() -> str | None:
    """Register and return the default KOL reference asset from data/kol when the database is active."""
    if db._conn is None:
        return None
    kol_dir = config.DEFAULT_KOL_DIR
    profile_path = kol_dir / "profile.json"
    if not profile_path.is_file():
        return None
    try:
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    assets_cfg = profile.get("assets") or {}
    rel = assets_cfg.get("identitySheet") or (assets_cfg.get("appUploadOrder") or [None])[0]
    if not rel:
        return None
    kol_path = (kol_dir / rel).resolve()
    if not kol_path.is_file():
        return None
    existing = db.one("SELECT id FROM assets WHERE path = ?", (str(kol_path),))
    if existing:
        return existing["id"]
    with Image.open(kol_path) as source:
        img = ImageOps.exif_transpose(source)
        width, height = img.size
        alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    name = f"{profile.get('displayName') or 'KOL'} ({kol_path.name})"
    asset = db.insert_asset(str(kol_path), "upload", width, height, alpha, {"name": name, "kolId": profile.get("id")})
    return asset["id"]


def _edge(source: str, target: str) -> dict:
    return {"id": f"e-{source}-{target}", "source": source, "target": target}


def _social_campaign() -> dict:
    kol_asset = _default_kol_asset_id()
    return {
        "nodes": [
            {**_image("product", 0, -190), "data": {"asset": None, "role": "product"}},
            {**_image("kol", 0, 100, kol_asset), "data": {"asset": kol_asset, "role": "kol", "locked": True, "fixedPath": str(config.DEFAULT_KOL_DIR.resolve())}},
            {"id": "productInfo", "type": "text", "position": {"x": 0, "y": 390},
             "data": {"text": "", "label": "Product information (raw crawl)"}},
            {"id": "banner", "type": "generate", "position": {"x": STEP, "y": -190},
             "data": {**generate_data(SOCIAL_STYLE_PROMPT, ["product", "kol", "productInfo"]), "aspect": "16:9", "size": "2k", "targetSize": "1920x1080", "socialCampaign": True}},
            {"id": "square", "type": "generate", "position": {"x": STEP, "y": 120},
             "data": {**generate_data(SOCIAL_STYLE_PROMPT, ["product", "kol", "productInfo"]), "aspect": "1:1", "count": 4, "targetSize": "1080x1080", "socialCampaign": True}},
        ],
        "edges": [_edge("product", "banner"), _edge("kol", "banner"), _edge("productInfo", "banner"),
                  _edge("product", "square"), _edge("kol", "square"), _edge("productInfo", "square")],
    }


STARTERS = {
    "blank": ("Untitled workflow", lambda: {"nodes": [], "edges": []}),
    "combine": ("Combine two images", lambda: {
        "nodes": [_image("i1", 0, -170), _image("i2", 0, 170),
                  {"id": "g1", "type": "generate", "position": {"x": STEP, "y": 0},
                   "data": generate_data("Put image 2 into image 1, matching the lighting", ["i1", "i2"])}],
        "edges": [_edge("i1", "g1"), _edge("i2", "g1")]}),
    "cutout": ("Cut out and place", lambda: {
        "nodes": [_image("i1", 0, 0),
                  {"id": "r1", "type": "removeBackground", "position": {"x": STEP, "y": 0},
                   "data": {"folder": None, "quality": "standard"}},
                  {"id": "g1", "type": "generate", "position": {"x": STEP * 2, "y": 0},
                   "data": generate_data("Place the subject from image 1 on a clean studio backdrop with soft shadows", ["r1"])}],
        "edges": [_edge("i1", "r1"), _edge("r1", "g1")]}),
    "social": ("Social campaign", _social_campaign),
}


def build(starter: str) -> tuple[str, dict]:
    name, make = STARTERS.get(starter, STARTERS["blank"])
    return name, make()
