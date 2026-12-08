import json
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image
from pydantic import ValidationError

from wiseai.features.content_runs.store import ContentBrief, ContentRunStore


def make_brief(**overrides: object) -> ContentBrief:
    values: dict[str, object] = {
        "product_name": "Product",
        "objective": "Introduce the product",
        "platforms": ["Instagram"],
        "post_type": "single_image",
        "audience": "Adults",
        "language": "vi",
    }
    values.update(overrides)
    return ContentBrief.model_validate(values)


def png_bytes(size: tuple[int, int] = (2, 2)) -> bytes:
    image = BytesIO()
    Image.new("RGB", size, color="blue").save(image, format="PNG")
    return image.getvalue()


def test_brief_requires_core_fields_and_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ContentBrief.model_validate({"product_name": "Product"})
    with pytest.raises(ValidationError):
        make_brief(unexpected="value")
    with pytest.raises(ValidationError, match="credentials"):
        make_brief(source_urls=["https://user:secret@example.com/private"])


def test_run_is_created_before_processing_and_expires_after_30_days(
    tmp_path,
) -> None:
    store = ContentRunStore(tmp_path / "runs")

    run_id, phase_dir, manifest = store.create(make_brief())

    assert (phase_dir / "normalized-brief.json").is_file()
    assert json.loads((phase_dir / "run-manifest.json").read_text())["status"] == (
        "phase_1_running"
    )
    expires_at = datetime.fromisoformat(manifest["expires_at"])
    created_at = datetime.fromisoformat(manifest["created_at"])
    assert expires_at - created_at == timedelta(days=30)
    assert store.load(run_id) is not None


def test_upload_uses_detected_format_and_generated_path(tmp_path) -> None:
    store = ContentRunStore(tmp_path / "runs")
    run_id, phase_dir, _ = store.create(make_brief())

    asset = store.save_upload(run_id, phase_dir, png_bytes())

    assert asset["path"].startswith("assets/")
    assert asset["media_type"] == "image/png"
    assert asset["width"] == 2
    assert (phase_dir / asset["path"]).is_file()


def test_upload_rejects_invalid_content_and_oversized_dimensions(
    tmp_path, monkeypatch
) -> None:
    import wiseai.features.content_runs.store as content_runs

    monkeypatch.setattr(content_runs, "MAX_IMAGE_PIXELS", 3)
    store = ContentRunStore(tmp_path / "runs")
    run_id, phase_dir, _ = store.create(make_brief())

    with pytest.raises(ValueError, match="valid supported image"):
        store.save_upload(run_id, phase_dir, b"not an image")
    with pytest.raises(ValueError, match="20 megapixels"):
        store.save_upload(
            run_id,
            phase_dir,
            png_bytes(),
        )
    assert not (phase_dir / "assets").exists()


def test_cleanup_removes_only_expired_manifest_verified_run(tmp_path) -> None:
    root = tmp_path / "runs"
    store = ContentRunStore(root)
    run_id, phase_dir, manifest = store.create(make_brief())
    manifest["expires_at"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    store._write_json(phase_dir / "run-manifest.json", manifest)
    (root / ("f" * 32)).mkdir()

    store.cleanup_expired()

    assert not (root / run_id).exists()
    assert (root / ("f" * 32)).is_dir()
