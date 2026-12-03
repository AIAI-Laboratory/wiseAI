from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from content_pipeline.domain.platforms import (
    PlatformCatalog,
    ResolvedRunConfig,
)


class PlatformConfigService:
    def __init__(self, catalog: PlatformCatalog) -> None:
        self._catalog = catalog

    def list_profiles(self) -> dict[str, dict[str, Any]]:
        return self._catalog.public_profiles()

    def resolve(
        self, platforms: Sequence[str], overrides: Mapping[str, object] | None = None
    ) -> ResolvedRunConfig:
        selected = list(platforms)
        if not selected:
            raise ValueError("at least one platform is required")
        if len(set(selected)) != len(selected):
            raise ValueError("platforms must be unique")
        unknown = set(selected) - self._catalog.platforms.keys()
        if unknown:
            raise ValueError(f"unknown platform: {', '.join(sorted(unknown))}")
        raw_overrides = dict(overrides or {})
        global_overrides = {
            key: value
            for key, value in raw_overrides.items()
            if key in {"language", "images_per_platform", "models", "retry", "timeouts"}
        }
        platform_overrides = {
            key: value
            for key, value in raw_overrides.items()
            if key not in global_overrides
        }
        unknown_overrides = set(platform_overrides) - set(selected)
        if unknown_overrides:
            raise ValueError(
                f"unknown platform override: {', '.join(sorted(unknown_overrides))}"
            )
        defaults = self._deep_merge(
            self._catalog.defaults.model_dump(mode="python"), global_overrides
        )
        profiles: dict[str, Any] = {}
        for name in selected:
            profile = self._catalog.platforms[name].model_dump(
                mode="python", by_alias=True
            )
            override = platform_overrides.get(name, {})
            if not isinstance(override, Mapping):
                raise ValueError(f"invalid override for platform {name}")
            profiles[name] = self._deep_merge(profile, override)
        return ResolvedRunConfig.model_validate({**defaults, "platforms": profiles})

    @staticmethod
    def _deep_merge(
        base: Mapping[str, Any], override: Mapping[str, object]
    ) -> dict[str, Any]:
        result = deepcopy(dict(base))
        for key, value in override.items():
            if isinstance(result.get(key), Mapping) and isinstance(value, Mapping):
                result[key] = PlatformConfigService._deep_merge(result[key], value)
            else:
                result[key] = deepcopy(value)
        return result
