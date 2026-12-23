"""Loads reviewed article-writing profiles that guide every campaign plan."""
from pathlib import Path

from . import config

MAX_PROFILE_CHARS = 20_000


class ContentProfileError(ValueError):
    """The configured writing-profile library is missing or too large."""


def load_profiles(directory: Path | None = None) -> str:
    root = directory or config.CONTENT_PROFILE_DIR
    paths = sorted(root.glob("*.profile.md"))
    profiles: list[str] = []
    total = 0
    for path in paths:
        if path.is_symlink():
            raise ContentProfileError(f"Content profile {path.name} must not be a symbolic link")
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise ContentProfileError(f"Couldn't read content profile {path.name}") from error
        if not text:
            continue
        total += len(text)
        if total > MAX_PROFILE_CHARS:
            raise ContentProfileError(f"Writing profiles exceed the {MAX_PROFILE_CHARS:,}-character limit")
        profiles.append(f"## Profile: {path.stem}\n\n{text}")
    if not profiles:
        raise ContentProfileError(f"No reviewed *.profile.md files were found in {root}")
    return "\n\n---\n\n".join(profiles)
