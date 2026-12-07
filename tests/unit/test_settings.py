import pytest

from content_pipeline.settings import Settings, StudioSettings


def test_studio_settings_reads_explicit_environment_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(StudioSettings.model_config, "env_file", None)
    monkeypatch.setenv("STUDIO_DATABASE_URL", "sqlite+aiosqlite:///./custom.db")
    monkeypatch.setenv("STUDIO_ARTIFACT_ROOT", "./custom-artifacts")

    settings = StudioSettings()

    assert settings.database_url == "sqlite+aiosqlite:///./custom.db"


def test_studio_settings_defaults_to_local_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(StudioSettings.model_config, "env_file", None)
    for key in ("STUDIO_DATABASE_URL", "STUDIO_ARTIFACT_ROOT"):
        monkeypatch.delenv(key, raising=False)

    settings = StudioSettings()

    assert settings.database_url.startswith("sqlite+aiosqlite:///")


def test_settings_reads_proxy_connection_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("LITELLM_PROXY_URL", "http://proxy.example.test:4000")
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")

    settings = Settings()

    assert settings.proxy_url == "http://proxy.example.test:4000"
    assert settings.proxy_api_key == "test-key"


def test_settings_reads_exa_api_key_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("EXA_API_KEY", "test-search-key")

    settings = Settings()

    assert settings.exa_api_key == "test-search-key"
