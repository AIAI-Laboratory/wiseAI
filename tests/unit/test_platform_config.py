from pathlib import Path

import pytest

from content_pipeline.application.platform_config import PlatformConfigService
from content_pipeline.domain.platforms import PlatformCatalog


def test_catalog_loads_profiles_and_snapshotted_prompt_templates(
    tmp_path: Path,
) -> None:
    config_dir = tmp_path / "config"
    prompts_dir = tmp_path / "prompts"
    config_dir.mkdir()
    prompts_dir.mkdir()
    config_path = config_dir / "platforms.yaml"
    config_path.write_text(
        """
defaults:
  language: vi
  images_per_platform: 1
  models: {text: content-text, image: content-image}
  retry: {max_attempts: 2, backoff_s: 3}
  timeouts: {text_s: 60, image_s: 180}
platforms:
  facebook:
    copy:
      max_chars: 1200
      tone: friendly
      hashtags: {min: 2, max: 5}
      cta: true
      template: facebook.md
    image: {aspect: "1:1", size: "1024x1024", style_hint: bright}
  instagram:
    copy:
      max_chars: 1800
      tone: visual
      hashtags: {min: 2, max: 5}
      cta: true
      template: instagram.md
    image: {aspect: "1:1", size: "1024x1024", style_hint: editorial}
""",
        encoding="utf-8",
    )
    (prompts_dir / "facebook.md").write_text("Facebook: {topic}", encoding="utf-8")
    (prompts_dir / "instagram.md").write_text("Instagram: {topic}", encoding="utf-8")

    catalog = PlatformCatalog.load(config_path)
    resolved = PlatformConfigService(catalog).resolve(
        ["facebook", "instagram"],
        {
            "language": "en",
            "models": {"text": "custom-text"},
            "retry": {"max_attempts": 1},
            "facebook": {"copy": {"max_chars": 900, "tone": "playful"}},
        },
    )

    assert resolved.language == "en"
    assert resolved.models == {"text": "custom-text", "image": "content-image"}
    assert resolved.retry.max_attempts == 1
    assert resolved.retry.backoff_s == 3
    assert resolved.platforms["facebook"].copy_config.max_chars == 900
    assert resolved.platforms["facebook"].copy_config.tone == "playful"
    assert resolved.platforms["instagram"].copy_config.max_chars == 1800
    assert resolved.platforms["facebook"].prompt_template == "Facebook: {topic}"


def test_catalog_rejects_unknown_platform_override(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    prompts_dir = tmp_path / "prompts"
    config_dir.mkdir()
    prompts_dir.mkdir()
    config_path = config_dir / "platforms.yaml"
    config_path.write_text(
        """
defaults:
  language: vi
  images_per_platform: 1
  models: {text: content-text, image: content-image}
  retry: {max_attempts: 2, backoff_s: 3}
  timeouts: {text_s: 60, image_s: 180}
platforms:
  facebook:
    copy:
      max_chars: 1200
      tone: friendly
      hashtags: {min: 2, max: 5}
      cta: true
      template: facebook.md
    image: {aspect: "1:1", size: "1024x1024", style_hint: bright}
""",
        encoding="utf-8",
    )
    (prompts_dir / "facebook.md").write_text("Facebook: {topic}", encoding="utf-8")

    catalog = PlatformCatalog.load(config_path)

    with pytest.raises(ValueError, match="unknown platform"):
        PlatformConfigService(catalog).resolve(
            ["facebook"], {"tiktok": {"copy": {"tone": "trending"}}}
        )
