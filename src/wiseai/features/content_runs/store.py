from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import warnings
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from wiseai.providers.search import SearchResult

logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGES = 5
MAX_REQUEST_BYTES = MAX_IMAGES * MAX_IMAGE_BYTES + 64 * 1024
RUN_RETENTION = timedelta(days=30)
RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
IMAGE_SUFFIXES = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class BriefModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ContentBrief(BriefModel):
    product_name: str = Field(min_length=1, max_length=200)
    market: str | None = Field(default=None, max_length=100)
    objective: str = Field(min_length=1, max_length=1000)
    platforms: list[str] = Field(min_length=1, max_length=10)
    post_type: str = Field(min_length=1, max_length=100)
    audience: str = Field(min_length=1, max_length=500)
    language: str = Field(min_length=1, max_length=50)
    tone: list[str] = Field(default_factory=list, max_length=10)
    key_points: list[str] = Field(default_factory=list, max_length=20)
    research_requested: bool = False
    claims_to_avoid: list[str] = Field(default_factory=list, max_length=20)
    call_to_action: str | None = Field(default=None, max_length=500)
    source_urls: list[HttpUrl] = Field(default_factory=list, max_length=10)
    asset_ids: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("source_urls")
    @classmethod
    def reject_url_credentials(cls, urls: list[HttpUrl]) -> list[HttpUrl]:
        if any(url.username or url.password for url in urls):
            raise ValueError("source URLs must not contain credentials")
        return urls

    @field_validator("platforms", "tone", "key_points", "claims_to_avoid", "asset_ids")
    @classmethod
    def validate_list_entries(cls, entries: list[str]) -> list[str]:
        if any(not entry.strip() or len(entry) > 200 for entry in entries):
            raise ValueError("entries must contain 1-200 non-blank characters")
        return entries


class ContentRunStore:
    def __init__(self, root: Path | None = None):
        self.root = (root or Path.cwd() / ".wiseai" / "runs").absolute()

    def create(self, brief: ContentBrief) -> tuple[str, Path, dict]:
        self._prepare_root()
        run_id = uuid4().hex
        run_dir = self.root / run_id
        run_dir.mkdir(mode=0o700)
        phase_dir = run_dir / "phase-1"
        phase_dir.mkdir(mode=0o700)
        now = datetime.now(UTC)
        manifest = {
            "run_id": run_id,
            "phase": 1,
            "status": "intake_running",
            "phase_statuses": {
                "1": "intake_running",
                "2": "not_started",
                "3": "not_started",
            },
            "created_at": now.isoformat(),
            "expires_at": (now + RUN_RETENTION).isoformat(),
            "warnings": [],
            "artifacts": [],
        }
        self._write_json(
            phase_dir / "normalized-brief.json", brief.model_dump(mode="json")
        )
        self._write_json(phase_dir / "facts.json", [])
        self._write_json(phase_dir / "sources.json", [])
        self._write_json(phase_dir / "asset-manifest.json", [])
        manifest["artifacts"] = [
            "phase-1/normalized-brief.json",
            "phase-1/facts.json",
            "phase-1/sources.json",
            "phase-1/asset-manifest.json",
        ]
        self._write_json(phase_dir / "run-manifest.json", manifest)
        try:
            self.cleanup_expired()
        except OSError as exc:
            logger.warning(
                "content_run_cleanup_failed error_type=%s", type(exc).__name__
            )
        return run_id, phase_dir, manifest

    def finish(
        self,
        run_id: str,
        phase_dir: Path,
        manifest: dict,
        *,
        brief: ContentBrief,
        sources: list[SearchResult],
        assets: list[dict],
        warnings_list: list[str],
        status: str,
    ) -> list[dict]:
        self._assert_phase_dir(run_id, phase_dir)
        retrieved_at = datetime.now(UTC).isoformat()
        source_records = [
            {
                "title": source.title,
                "url": source.url,
                "excerpt": source.content,
                "retrieved_at": retrieved_at,
                "status": "search_excerpt_unverified",
            }
            for source in sources
        ]
        source_records.extend(
            {
                "url": str(url),
                "status": "not_fetched",
                "origin": "user_provided",
            }
            for url in brief.source_urls
        )
        self._write_json(phase_dir / "facts.json", [])
        self._write_json(phase_dir / "sources.json", source_records)
        self._write_json(phase_dir / "asset-manifest.json", assets)
        manifest.update(status=status, warnings=warnings_list, updated_at=retrieved_at)
        manifest.setdefault("phase_statuses", {})["1"] = status
        manifest["artifacts"] = [
            "phase-1/normalized-brief.json",
            "phase-1/facts.json",
            "phase-1/sources.json",
            "phase-1/asset-manifest.json",
            *[f"phase-1/{asset['path']}" for asset in assets],
        ]
        self._write_json(phase_dir / "run-manifest.json", manifest)
        return source_records

    def phase_directory(self, run_id: str, phase: int, *, create: bool = False) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id) or phase not in {1, 2, 3}:
            raise ValueError("Invalid content run phase.")
        run_dir = self.root / run_id
        phase_dir = run_dir / f"phase-{phase}"
        if run_dir.is_symlink() or not run_dir.is_dir():
            raise ValueError("Content run does not exist.")
        if create:
            phase_dir.mkdir(mode=0o700, exist_ok=True)
        if phase_dir.is_symlink() or not phase_dir.is_dir():
            raise ValueError("Content run phase directory is invalid.")
        self._assert_phase_path(run_id, phase, phase_dir)
        return phase_dir

    def write_phase_json(
        self, run_id: str, phase: int, filename: str, value: object
    ) -> str:
        allowed = {
            2: {"creative-plan.json"},
            3: {"generated-copy.json", "generated-images.json"},
        }
        if filename not in allowed.get(phase, set()):
            raise ValueError("Invalid content run artifact name.")
        phase_dir = self.phase_directory(run_id, phase, create=True)
        self._write_json(phase_dir / filename, value)
        return f"phase-{phase}/{filename}"

    def read_phase_json(self, run_id: str, phase: int, filename: str) -> object | None:
        allowed = {
            1: {
                "normalized-brief.json",
                "facts.json",
                "sources.json",
                "asset-manifest.json",
            },
            2: {"creative-plan.json"},
            3: {"generated-copy.json", "generated-images.json"},
        }
        if filename not in allowed.get(phase, set()):
            raise ValueError("Invalid content run artifact name.")
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("Invalid content run ID.")
        run_dir = self.root / run_id
        phase_dir = run_dir / f"phase-{phase}"
        if run_dir.is_symlink() or not run_dir.is_dir():
            raise ValueError("Content run does not exist.")
        if not phase_dir.exists():
            return None
        self._assert_phase_path(run_id, phase, phase_dir)
        artifact = phase_dir / filename
        if not artifact.is_file() or artifact.is_symlink():
            return None
        try:
            return json.loads(artifact.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Stored content run artifact is invalid.") from exc

    def write_manifest(self, run_id: str, manifest: dict) -> None:
        if manifest.get("run_id") != run_id:
            raise ValueError("Content run manifest does not match its run ID.")
        phase_dir = self.phase_directory(run_id, 1)
        self._write_json(phase_dir / "run-manifest.json", manifest)

    def update_phase_status(
        self,
        run_id: str,
        manifest: dict,
        phase: int,
        status: str,
        *,
        error_code: str | None = None,
    ) -> None:
        if phase not in {1, 2, 3}:
            raise ValueError("Invalid content run phase.")
        manifest.update(
            phase=phase,
            status=status,
            updated_at=datetime.now(UTC).isoformat(),
        )
        manifest.setdefault("phase_statuses", {})[str(phase)] = status
        if error_code:
            manifest["error_code"] = error_code
        else:
            manifest.pop("error_code", None)
        self.write_manifest(run_id, manifest)

    def find_asset(self, run_id: str, asset_id: str) -> tuple[Path, dict] | None:
        if not RUN_ID_PATTERN.fullmatch(asset_id):
            return None
        stored_run = self.load(run_id)
        if stored_run is None:
            return None
        _, phase_one_dir = stored_run
        for phase, manifest_name in (
            (1, "asset-manifest.json"),
            (3, "generated-images.json"),
        ):
            try:
                records = self.read_phase_json(run_id, phase, manifest_name)
            except ValueError:
                continue
            if not isinstance(records, list):
                continue
            phase_dir = phase_one_dir.parent / f"phase-{phase}"
            for record in records:
                if not isinstance(record, dict) or record.get("asset_id") != asset_id:
                    continue
                relative_path = Path(str(record.get("path", "")))
                if (
                    relative_path.parent != Path("assets")
                    or relative_path.stem != asset_id
                    or relative_path.suffix not in IMAGE_SUFFIXES.values()
                ):
                    continue
                asset_path = phase_dir / relative_path
                try:
                    self._assert_phase_path(run_id, phase, phase_dir)
                    if asset_path.is_symlink() or not asset_path.is_file():
                        continue
                    if asset_path.resolve().parent != (phase_dir / "assets").resolve():
                        continue
                except (OSError, ValueError):
                    continue
                return asset_path, record
        return None

    def discard_assets(self, run_id: str, phase_dir: Path, assets: list[dict]) -> None:
        self._assert_phase_dir(run_id, phase_dir)
        for asset in assets:
            asset_id = asset.get("asset_id")
            relative_path = Path(str(asset.get("path", "")))
            if (
                not isinstance(asset_id, str)
                or not RUN_ID_PATTERN.fullmatch(asset_id)
                or relative_path.parent != Path("assets")
                or relative_path.stem != asset_id
                or relative_path.suffix not in IMAGE_SUFFIXES.values()
            ):
                continue
            asset_path = phase_dir / relative_path
            try:
                asset_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning(
                    "content_run_asset_cleanup_failed run_id=%s error_type=%s",
                    run_id,
                    type(exc).__name__,
                )

    def mark_failed(
        self,
        run_id: str,
        phase_dir: Path,
        manifest: dict,
        assets: list[dict] | None = None,
    ) -> None:
        self._assert_phase_dir(run_id, phase_dir)
        assets = assets or []
        self._write_json(phase_dir / "asset-manifest.json", assets)
        manifest.update(
            status="failed",
            error_code="content_studio_failed",
            updated_at=datetime.now(UTC).isoformat(),
            artifacts=[
                "phase-1/normalized-brief.json",
                "phase-1/facts.json",
                "phase-1/sources.json",
                "phase-1/asset-manifest.json",
                *[f"phase-1/{asset['path']}" for asset in assets],
            ],
        )
        manifest.setdefault("phase_statuses", {})["1"] = "failed"
        self._write_json(phase_dir / "run-manifest.json", manifest)

    def load(self, run_id: str) -> tuple[dict, Path] | None:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            return None
        self._prepare_root()
        run_dir = self.root / run_id
        if run_dir.is_symlink() or not run_dir.is_dir():
            return None
        phase_dir = run_dir / "phase-1"
        manifest_path = phase_dir / "run-manifest.json"
        if (
            phase_dir.is_symlink()
            or not manifest_path.is_file()
            or manifest_path.is_symlink()
        ):
            return None
        try:
            manifest = json.loads(manifest_path.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(manifest, dict) or manifest.get("run_id") != run_id:
            return None
        try:
            expires_at = datetime.fromisoformat(manifest["expires_at"])
        except (KeyError, TypeError, ValueError):
            return None
        if expires_at.tzinfo is None or expires_at <= datetime.now(UTC):
            return None
        return manifest, phase_dir

    def cleanup_expired(self) -> None:
        self._prepare_root()
        try:
            run_dirs = self.root.iterdir()
        except OSError as exc:
            logger.warning(
                "content_run_cleanup_failed error_type=%s", type(exc).__name__
            )
            return
        for run_dir in run_dirs:
            if run_dir.is_symlink() or not run_dir.is_dir():
                continue
            run_id = run_dir.name
            if not RUN_ID_PATTERN.fullmatch(run_id):
                continue
            phase_dir = run_dir / "phase-1"
            manifest_path = phase_dir / "run-manifest.json"
            if (
                phase_dir.is_symlink()
                or manifest_path.is_symlink()
                or not manifest_path.is_file()
            ):
                continue
            try:
                manifest = json.loads(manifest_path.read_text())
                if not isinstance(manifest, dict):
                    raise ValueError("invalid manifest")
                expires_at = datetime.fromisoformat(manifest["expires_at"])
                if expires_at.tzinfo is None:
                    raise ValueError("expiry must include a timezone")
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
                logger.warning("content_run_cleanup_skipped run_id=%s", run_id)
                continue
            if manifest.get("run_id") != run_id or expires_at > datetime.now(UTC):
                continue
            resolved = run_dir.resolve()
            if resolved.parent != self.root.resolve():
                logger.warning("content_run_cleanup_skipped run_id=%s", run_id)
                continue
            try:
                shutil.rmtree(resolved)
            except OSError as exc:
                logger.warning(
                    "content_run_cleanup_failed run_id=%s error_type=%s",
                    run_id,
                    type(exc).__name__,
                )

    def save_upload(self, run_id: str, phase_dir: Path, content: bytes) -> dict:
        self._assert_phase_dir(run_id, phase_dir)
        asset = self._save_image(run_id, 1, phase_dir, content)
        asset.update(
            origin="user_upload",
            rights_status="user_attested_or_unspecified",
            metadata_may_be_present=True,
        )
        return asset

    def save_generated_image(
        self, run_id: str, phase_dir: Path, content: bytes
    ) -> dict:
        self._assert_phase_path(run_id, 3, phase_dir)
        asset = self._save_image(run_id, 3, phase_dir, content)
        asset.update(
            origin="generated",
            rights_status="provider_generated",
            metadata_may_be_present=True,
        )
        return asset

    def _save_image(
        self, run_id: str, phase: int, phase_dir: Path, content: bytes
    ) -> dict:
        self._assert_phase_path(run_id, phase, phase_dir)
        if len(content) > MAX_IMAGE_BYTES:
            raise ValueError("Each image must be 10 MB or smaller.")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                image = Image.open(BytesIO(content))
                image_format = image.format
                width, height = image.size
                if image_format not in IMAGE_SUFFIXES:
                    raise ValueError("Only JPEG, PNG, and WebP images are accepted.")
                if width * height > MAX_IMAGE_PIXELS:
                    raise ValueError("Images must be 20 megapixels or smaller.")
                image.verify()
        except (
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ) as exc:
            raise ValueError(
                "The uploaded file is not a valid supported image."
            ) from exc
        asset_id = uuid4().hex
        relative_path = f"assets/{asset_id}{IMAGE_SUFFIXES[image_format]}"
        asset_path = phase_dir / relative_path
        asset_path.parent.mkdir(mode=0o700, exist_ok=True)
        temporary_path = asset_path.with_name(f".{asset_id}.tmp")
        try:
            temporary_path.write_bytes(content)
            temporary_path.chmod(0o600)
            temporary_path.replace(asset_path)
        except OSError:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning(
                    "content_run_upload_temp_cleanup_failed error_type=%s",
                    type(exc).__name__,
                )
            raise
        return {
            "asset_id": asset_id,
            "path": relative_path,
            "media_type": Image.MIME[image_format],
            "byte_size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "width": width,
            "height": height,
        }

    def _prepare_root(self) -> None:
        if self.root.parent.is_symlink():
            raise OSError("Content run storage parent must not be a symlink.")
        self.root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root.mkdir(mode=0o700, exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():
            raise OSError("Content run storage root is not a safe directory.")
        self.root.chmod(0o700)

    def _assert_phase_dir(self, run_id: str, phase_dir: Path) -> None:
        self._assert_phase_path(run_id, 1, phase_dir)

    def _assert_phase_path(self, run_id: str, phase: int, phase_dir: Path) -> None:
        expected = self.root / run_id / f"phase-{phase}"
        if (
            not RUN_ID_PATTERN.fullmatch(run_id)
            or phase not in {1, 2, 3}
            or phase_dir.resolve() != expected.resolve()
        ):
            raise ValueError("Invalid content run path.")
        if expected.is_symlink() or expected.parent.is_symlink():
            raise ValueError("Content run path must not contain symlinks.")

    def _write_json(self, path: Path, value: object) -> None:
        if not path.parent.resolve().is_relative_to(self.root.resolve()):
            raise ValueError("Content run artifact path is outside the storage root.")
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
            temporary.chmod(0o600)
            temporary.replace(path)
        except OSError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning(
                    "content_run_temp_cleanup_failed error_type=%s",
                    type(exc).__name__,
                )
            raise
