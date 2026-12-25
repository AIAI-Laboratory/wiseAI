"""Local KOL reference lookup and conservative gender selection."""
from dataclasses import dataclass
import logging
from pathlib import Path
import re
import threading
from typing import Literal

from . import db, files

KolGender = Literal["female", "male"]

_REFERENCES: dict[KolGender, tuple[str, str]] = {
    "female": (
        "female/female-kol-vn-fashion-001-master-reference.png",
        "female/female-kol-vn-fashion-001-profile.md",
    ),
    "male": (
        "male/male-kol-vn-male-001-master-reference.png",
        "male/male-kol-vn-male-001-profile.md",
    ),
}
log = logging.getLogger(__name__)
_registration_lock = threading.Lock()
_MALE_CUES = re.compile(
    r"\bmenswear\b|\bmen['’]s\b|\bfor (?:men|him)\b|"
    r"\b(?:designed|marketed|made|targeted) for (?:men|him)\b|"
    r"\bmale[- ](?:oriented|targeted|product|audience|grooming)\b|"
    r"\b(?:dành cho|cho) (?:nam|nam giới|đàn ông)\b|"
    r"\b(?:thời trang|quần áo|áo|quần|giày|nước hoa|sản phẩm) nam\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class KolReference:
    gender: KolGender
    image_path: Path
    identity_prompt: str


def classify_gender(text: str) -> KolGender:
    """Male is opt-in through clear text cues; female is the safe default."""
    return "male" if _MALE_CUES.search(text) else "female"


def parse_gender_response(text: str) -> KolGender:
    """Parse an untrusted classifier response; unknown values safely choose female."""
    return "male" if text.strip().casefold().strip("`'\" .\\n") == "male" else "female"


def reference_for_path(root: Path, path: Path) -> KolReference | None:
    resolved_path = path.resolve()
    for gender in ("female", "male"):
        reference = load_reference(root, gender)
        if reference and reference.image_path == resolved_path:
            return reference
    return None


def has_reference(root: Path, gender: KolGender) -> bool:
    return load_reference(root, gender) is not None


def with_identity_prompt(prompt: str, identity_prompt: str, reference_index: int) -> str:
    if not identity_prompt.strip():
        return prompt
    return (
        f"{prompt.strip()}\n\nKOL IDENTITY LOCK (original input image {reference_index}): "
        f"Use attached reference image {reference_index} (or its tile in a combined grid) as the KOL identity anchor. "
        "Preserve the same adult person's face and body proportions, with face identity and facial clarity as the highest visual priority. "
        "When the brief centers a person, keep the face recognizable, unobstructed and prominent; if full-body framing is requested, retain it while keeping the face clear. "
        "Do not reproduce the reference-sheet layout or treat incidental clothes, accessories, swatches, poses or background items as required content. "
        f"{identity_prompt.strip()} "
        "FINAL KOL PRIORITY: keep the same face identity across shots; body proportions are secondary continuity only. Follow the user's explicit brief for hairstyle, hair color, makeup, outfit, pose and scene. "
        "Include other styling or scene details only when requested or needed for the concept; otherwise keep them simple and subordinate to the face. "
        "Hairstyle and makeup may change; do not let reference-profile hair or makeup descriptions override explicit user styling."
    )


def register_asset(reference: KolReference) -> dict | None:
    """Register a KOL PNG once by canonical path, reusing its stable asset ID."""
    path = reference.image_path.resolve()
    if not path.is_file():
        return None
    with _registration_lock:
        existing = db.one("SELECT id FROM assets WHERE path = ? LIMIT 1", (str(path),))
        if existing:
            return db.get_asset(existing["id"])
        try:
            width, height, alpha = files.open_image(path)
            return db.insert_asset(
                str(path), "kol_reference", width, height, alpha,
                {"name": path.name, "kolId": "VN-FASHION-001" if reference.gender == "female" else "VN-MALE-001"},
            )
        except OSError as error:
            log.warning("Skipping unreadable KOL reference %s: %s", path.name, error)
            return None


def register_available_assets(root: Path) -> dict[KolGender, dict]:
    """Load valid KOL assets during startup so concurrent runs reuse stable IDs."""
    registered = {}
    if not root.is_dir():
        log.warning("KOL reference folder is missing; image generation will use text-only mode")
        return registered
    for gender in ("female", "male"):
        reference = load_reference(root, gender)
        if reference is None:
            continue
        asset = register_asset(reference)
        if asset:
            registered[gender] = asset
    if not registered:
        log.warning("No valid KOL master-reference images found; image generation will use text-only mode")
    return registered


def load_reference(root: Path, gender: KolGender) -> KolReference | None:
    image_name, profile_name = _REFERENCES[gender]
    image_path = (root / image_name).resolve()
    try:
        image_path.relative_to(root.resolve())
    except ValueError:
        return None
    if not image_path.is_file():
        return None
    profile_path = root / profile_name
    identity_prompt = ""
    try:
        resolved_profile = profile_path.resolve()
        resolved_profile.relative_to(root.resolve())
        if resolved_profile.is_file():
            identity_prompt = _identity_prompt(resolved_profile.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        log.warning("Skipping unsafe or unreadable KOL profile %s", profile_path.name)
    if not identity_prompt:
        subject = "woman" if gender == "female" else "man"
        identity_prompt = (
            f"Use the attached {gender} KOL master reference as the identity anchor. Preserve the same adult {subject}'s "
            "face, hair, skin tone and body proportions; do not redesign or replace the person."
        )
    return KolReference(gender, image_path, identity_prompt)


def _identity_prompt(profile: str) -> str:
    match = re.search(r"(?im)^##\s+(?:\d+\.\s*)?Reusable identity prompt\s*$", profile)
    if not match:
        return ""
    section = profile[match.end():]
    next_heading = re.search(r"(?m)^##\s+", section)
    if next_heading:
        section = section[:next_heading.start()]
    quoted = [line.lstrip()[1:].strip() for line in section.splitlines() if line.lstrip().startswith(">")]
    return " ".join(line for line in quoted if line)
