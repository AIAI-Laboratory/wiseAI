"""Application paths and CKEY API configuration."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo


def _path(env: str, default: Path) -> Path:
    value = os.environ.get(env)
    return Path(value) if value else default


HOME = _path("STUDIO_HOME", Path(os.path.expanduser("~")))
# Keep the established data directory so an API migration doesn't discard local history.
RUNTIME_DIR = _path("STUDIO_RUNTIME_DIR", HOME / "Library" / "Application Support" / "ImageStudio")
APP_DIR = _path("STUDIO_APP_DIR", RUNTIME_DIR / "app")
DB_PATH = APP_DIR / "studio.db"
UPLOADS_DIR = APP_DIR / "uploads"
THUMBS_DIR = APP_DIR / "thumbs"
TRASH_DIR = APP_DIR / "trash" if os.environ.get("STUDIO_APP_DIR") else RUNTIME_DIR / "trash"
DEFAULT_FOLDER = _path("STUDIO_DEFAULT_FOLDER", HOME / "Pictures" / "Image Studio")
ALLOWED_ROOTS = tuple(
    Path(raw).expanduser().resolve()
    for raw in os.environ.get("STUDIO_ALLOWED_ROOTS", "").split(os.pathsep)
    if raw.strip()
)
VOLUMES_DIR = Path("/Volumes")
TRASH_DAYS = 30
PROMPTS_DIR = Path(__file__).parent / "prompts"

CKEY_API_KEY = os.environ.get("CKEY_API_KEY", "").strip()
CKEY_API_BASE_URL = os.environ.get("CKEY_API_BASE_URL", "").strip().rstrip("/") or "https://api.xah.io/v1"
CKEY_IMAGE_MODEL = os.environ.get("CKEY_IMAGE_MODEL", "daongocson12022004/gpt-image-1.5").strip()
CKEY_IMAGE_EDIT_MODEL = os.environ.get("CKEY_IMAGE_EDIT_MODEL", "").strip() or CKEY_IMAGE_MODEL
CKEY_IMAGE_EDIT_MULTI_IMAGE = os.environ.get("CKEY_IMAGE_EDIT_MULTI_IMAGE", "").strip().lower() in {"1", "true", "yes"}
CKEY_TEXT_MODEL = os.environ.get("CKEY_TEXT_MODEL", "gpt-5.5").strip()
MAX_INPUTS = 10
APP_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
UPLOAD_EXTENSIONS = IMAGE_EXTENSIONS | {".gif", ".bmp", ".tif", ".tiff", ".heic", ".heif"}

_repo_static = Path(__file__).resolve().parents[2] / "frontend" / "dist"
STATIC_DIR = _path("STUDIO_STATIC_DIR", Path("/srv/static") if Path("/srv/static").is_dir() else _repo_static)
_repo_kol = Path(__file__).resolve().parents[2] / "data" / "kol"
_srv_kol = Path(__file__).resolve().parents[1] / "data" / "kol"
DEFAULT_KOL_DIR = _path("STUDIO_KOL_DIR", _srv_kol if _srv_kol.is_dir() else _repo_kol)
_repo_content_profiles = Path(__file__).resolve().parents[2] / "data" / "content-profiles"
_srv_content_profiles = Path(__file__).resolve().parents[1] / "data" / "content-profiles"
CONTENT_PROFILE_DIR = _srv_content_profiles if _srv_content_profiles.is_dir() else _repo_content_profiles
