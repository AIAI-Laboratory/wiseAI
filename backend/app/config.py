"""Paths and environment defaults for WiseAI Studio (Custom API Key via LiteLLM)."""

import os
from pathlib import Path


def _path(env: str, default: Path) -> Path:
    value = os.environ.get(env)
    return Path(value) if value else default


HOME = _path("STUDIO_HOME", Path(os.path.expanduser("~")))
RUNTIME_DIR = _path("STUDIO_RUNTIME_DIR", HOME / ".local" / "share" / "wiseai-studio")
APP_DIR = _path("STUDIO_APP_DIR", RUNTIME_DIR / "app")
DB_PATH = APP_DIR / "studio.db"
UPLOADS_DIR = APP_DIR / "uploads"
THUMBS_DIR = APP_DIR / "thumbs"
# Deleted images wait here for 30 days (Undo restores them).
TRASH_DIR = APP_DIR / "trash" if os.environ.get("STUDIO_APP_DIR") else RUNTIME_DIR / "trash"
TRASH_DAYS = 30
VIDEO3D_DIR = APP_DIR / "video3d"
VENDOR_DIR = Path(__file__).parent / "vendor"

DEFAULT_FOLDER = _path("STUDIO_DEFAULT_FOLDER", HOME / "Pictures" / "WiseAI Studio")
ALLOWED_ROOTS = tuple(
    Path(raw).expanduser().resolve() for raw in os.environ.get("STUDIO_ALLOWED_ROOTS", "").split(os.pathsep) if raw.strip()
)
VOLUMES_DIR = Path("/Volumes")
PROMPTS_DIR = Path(__file__).parent / "prompts"

_repo_static = Path(__file__).resolve().parents[2] / "frontend" / "dist"
STATIC_DIR = _path("STUDIO_STATIC_DIR", Path("/srv/static") if Path("/srv/static").is_dir() else _repo_static)

# Optional environment defaults for the LiteLLM provider (can be overridden in the Web UI).
DEFAULT_PROVIDER_MODE = os.environ.get("STUDIO_PROVIDER_MODE", "auto").strip() or "auto"
DEFAULT_API_KEY = (os.environ.get("STUDIO_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
DEFAULT_API_BASE = (os.environ.get("STUDIO_API_BASE") or os.environ.get("OPENAI_API_BASE") or "").strip().rstrip("/")
DEFAULT_IMAGE_MODEL = (os.environ.get("STUDIO_IMAGE_MODEL") or "openai/gpt-image-1").strip()
DEFAULT_IMAGE_EDIT_MODEL = (os.environ.get("STUDIO_IMAGE_EDIT_MODEL") or "").strip()
DEFAULT_TEXT_MODEL = (os.environ.get("STUDIO_TEXT_MODEL") or "openai/gpt-4o-mini").strip()
DEFAULT_MULTI_IMAGE_EDIT = os.environ.get("STUDIO_MULTI_IMAGE_EDIT", "").strip().lower() in {"1", "true", "yes"}

# Optional per-endpoint overrides (each falls back to the primary STUDIO_* values above).
DEFAULT_LLM_PROVIDER_MODE = os.environ.get("STUDIO_LLM_PROVIDER_MODE", "").strip()
DEFAULT_LLM_API_BASE = os.environ.get("STUDIO_LLM_API_BASE", "").strip().rstrip("/")
DEFAULT_LLM_API_KEY = os.environ.get("STUDIO_LLM_API_KEY", "").strip()
DEFAULT_IMAGE_PROVIDER_MODE = os.environ.get("STUDIO_IMAGE_PROVIDER_MODE", "").strip()
DEFAULT_IMAGE_API_BASE = os.environ.get("STUDIO_IMAGE_API_BASE", "").strip().rstrip("/")
DEFAULT_IMAGE_API_KEY = os.environ.get("STUDIO_IMAGE_API_KEY", "").strip()


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


DEFAULT_MAX_CONCURRENCY = _int_env("STUDIO_MAX_CONCURRENCY", 6, 1, 12)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
UPLOAD_EXTENSIONS = IMAGE_EXTENSIONS | {".gif", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov"}
MAX_INPUTS = 10
