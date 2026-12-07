from __future__ import annotations

from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from content_pipeline.domain.runs import ArtifactRef


class FilesystemArtifactStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def save(self, run_id: str, content: bytes, media_type: str) -> ArtifactRef:
        if (
            not run_id
            or len(run_id) > 128
            or not all(character.isalnum() or character in "-_" for character in run_id)
        ):
            raise ValueError("invalid run id")
        artifact_id = uuid4().hex
        directory = self.root / run_id
        directory.mkdir(parents=True, exist_ok=True)
        if directory.is_symlink() or not directory.resolve().is_relative_to(self.root):
            raise ValueError("artifact path outside root")
        (directory / artifact_id).write_bytes(content)
        (directory / f"{artifact_id}.media").write_text(media_type, encoding="utf-8")
        return ArtifactRef(artifact_id=artifact_id, media_type=media_type)

    def open(self, artifact_id: str) -> tuple[BinaryIO, str]:
        if len(artifact_id) != 32 or any(
            c not in "0123456789abcdef" for c in artifact_id
        ):
            raise ValueError("invalid artifact id")
        matches = list(self.root.glob(f"*/{artifact_id}"))
        if len(matches) != 1 or not matches[0].is_file():
            raise KeyError(artifact_id)
        path = matches[0].resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("artifact path outside root")
        media_path = path.with_name(f"{artifact_id}.media").resolve()
        if not media_path.is_relative_to(self.root):
            raise ValueError("artifact media path outside root")
        return path.open("rb"), media_path.read_text(encoding="utf-8")

    def delete(self, artifact_id: str) -> None:
        if len(artifact_id) != 32 or any(
            c not in "0123456789abcdef" for c in artifact_id
        ):
            raise ValueError("invalid artifact id")
        matches = list(self.root.glob(f"*/{artifact_id}"))
        sidecars = list(self.root.glob(f"*/{artifact_id}.media"))
        if len(matches) > 1 or len(sidecars) > 1:
            raise ValueError("ambiguous artifact path")
        payload = matches[0] if matches else None
        media = sidecars[0] if sidecars else None
        for path in (payload, media):
            if path is not None and not path.resolve().is_relative_to(self.root):
                raise ValueError("artifact path outside root")
        if payload is not None:
            payload.unlink(missing_ok=True)
        if media is not None:
            media.unlink(missing_ok=True)
        directory = payload.parent if payload is not None else None
        if directory is None and media is not None:
            directory = media.parent
        if directory is not None and not any(directory.iterdir()):
            directory.rmdir()
