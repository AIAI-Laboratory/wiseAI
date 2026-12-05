from pathlib import Path

import pytest

from content_pipeline.adapters.artifacts.filesystem import FilesystemArtifactStore


def test_artifact_bytes_and_media_type_round_trip(tmp_path: Path) -> None:
    store = FilesystemArtifactStore(tmp_path)
    ref = store.save("run-1", b"image bytes", "image/png")
    stream, media_type = store.open(ref.artifact_id)
    with stream:
        assert stream.read() == b"image bytes"
    assert media_type == "image/png"


def test_unknown_and_unsafe_ids_are_rejected(tmp_path: Path) -> None:
    store = FilesystemArtifactStore(tmp_path)
    for artifact_id in ("missing", "../secret", "../../etc/passwd"):
        with pytest.raises((KeyError, ValueError)):
            store.open(artifact_id)


def test_media_sidecar_symlink_outside_root_is_rejected(tmp_path: Path) -> None:
    store = FilesystemArtifactStore(tmp_path / "artifacts")
    ref = store.save("run-1", b"image bytes", "image/png")
    outside_media = tmp_path / "outside.media"
    outside_media.write_text("text/plain", encoding="utf-8")
    sidecar = next(store.root.glob(f"*/{ref.artifact_id}.media"))
    sidecar.unlink()
    sidecar.symlink_to(outside_media)

    with pytest.raises(ValueError):
        store.open(ref.artifact_id)


def test_delete_removes_artifact_and_is_idempotent(tmp_path: Path) -> None:
    store = FilesystemArtifactStore(tmp_path)
    ref = store.save("run-1", b"image bytes", "image/png")

    store.delete(ref.artifact_id)
    store.delete(ref.artifact_id)

    assert list(store.root.iterdir()) == []


def test_delete_rejects_malformed_ids(tmp_path: Path) -> None:
    store = FilesystemArtifactStore(tmp_path)

    with pytest.raises(ValueError):
        store.delete("../outside")


def test_delete_rejects_payload_symlink_outside_root(tmp_path: Path) -> None:
    store = FilesystemArtifactStore(tmp_path / "artifacts")
    ref = store.save("run-1", b"image bytes", "image/png")
    outside = tmp_path / "outside"
    outside.write_bytes(b"keep")
    payload = next(store.root.glob(f"*/{ref.artifact_id}"))
    payload.unlink()
    payload.symlink_to(outside)

    with pytest.raises(ValueError):
        store.delete(ref.artifact_id)

    assert outside.read_bytes() == b"keep"


def test_delete_retry_removes_empty_directory_when_payload_is_already_missing(
    tmp_path: Path,
) -> None:
    store = FilesystemArtifactStore(tmp_path)
    ref = store.save("run-1", b"image bytes", "image/png")
    directory = next(store.root.iterdir())
    (directory / ref.artifact_id).unlink()

    store.delete(ref.artifact_id)

    assert list(store.root.iterdir()) == []
