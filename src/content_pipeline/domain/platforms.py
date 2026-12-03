from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class HashtagLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min: int = Field(ge=0, le=30)
    max: int = Field(ge=0, le=30)

    @model_validator(mode="after")
    def validate_order(self) -> "HashtagLimits":
        if self.min > self.max:
            raise ValueError("hashtag minimum cannot exceed maximum")
        return self


class CopyProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_chars: int = Field(ge=1, le=20_000)
    tone: str = Field(min_length=1, max_length=500)
    hashtags: HashtagLimits
    cta: bool
    template: str = Field(min_length=1, max_length=500)


class ImageProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect: str = Field(min_length=3, max_length=20)
    size: str = Field(pattern=r"^[1-9][0-9]{2,4}x[1-9][0-9]{2,4}$")
    style_hint: str = Field(min_length=1, max_length=500)


class PlatformProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    copy_config: CopyProfile = Field(alias="copy")
    image: ImageProfile
    prompt_template: str = Field(min_length=1)


class RetryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_attempts: int = Field(default=2, ge=1, le=5)
    backoff_s: float = Field(default=3, ge=0, le=60)


class TimeoutConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text_s: float = Field(default=60, gt=0, le=600)
    image_s: float = Field(default=180, gt=0, le=1200)


class PlatformDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: str = Field(min_length=2, max_length=20)
    images_per_platform: int = Field(default=1, ge=1, le=10)
    models: dict[str, str]
    retry: RetryConfig = RetryConfig()
    timeouts: TimeoutConfig = TimeoutConfig()


class PlatformCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    defaults: PlatformDefaults
    platforms: dict[str, PlatformProfile]

    @classmethod
    def load(cls, config_path: Path) -> "PlatformCatalog":
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("platform config must be an object")
        platform_data = raw.get("platforms")
        if not isinstance(platform_data, dict):
            raise ValueError("platform config requires platforms")
        prompt_root = config_path.parent.parent / "prompts"
        hydrated: dict[str, dict[str, Any]] = {}
        for name, profile in platform_data.items():
            if not isinstance(name, str) or not isinstance(profile, dict):
                raise ValueError("platform profile must be an object")
            copy = profile.get("copy")
            if not isinstance(copy, dict):
                raise ValueError(f"platform {name} requires copy config")
            template_name = copy.get("template")
            if not isinstance(template_name, str):
                raise ValueError(f"platform {name} requires a prompt template")
            template_path = prompt_root / template_name
            try:
                template = template_path.read_text(encoding="utf-8")
            except OSError as error:
                raise ValueError(f"prompt template not found for {name}") from error
            hydrated[name] = {**profile, "prompt_template": template}
        return cls.model_validate({**raw, "platforms": hydrated})

    def public_profiles(self) -> dict[str, dict[str, Any]]:
        return {
            name: profile.model_dump(mode="json")
            for name, profile in self.platforms.items()
        }


class ResolvedRunConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    language: str
    images_per_platform: int
    models: dict[str, str]
    retry: RetryConfig
    timeouts: TimeoutConfig
    platforms: dict[str, PlatformProfile]

    def snapshot(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
