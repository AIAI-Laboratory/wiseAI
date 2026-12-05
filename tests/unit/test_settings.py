from content_pipeline.settings import Settings


def test_studio_settings_reads_explicit_environment_values(monkeypatch):
    from content_pipeline.settings import StudioSettings

    monkeypatch.setenv("STUDIO_DATABASE_URL", "sqlite+aiosqlite:///./custom.db")
    monkeypatch.setenv("STUDIO_ARTIFACT_ROOT", "./custom-artifacts")

    settings = StudioSettings(_env_file=None)

    assert settings.database_url == "sqlite+aiosqlite:///./custom.db"


def test_studio_settings_defaults_to_local_storage(monkeypatch):
    from content_pipeline.settings import StudioSettings

    for key in ("STUDIO_DATABASE_URL", "STUDIO_ARTIFACT_ROOT"):
        monkeypatch.delenv(key, raising=False)

    settings = StudioSettings(_env_file=None)

    assert settings.database_url.startswith("sqlite+aiosqlite:///")


def test_settings_reads_proxy_connection_from_environment(monkeypatch):
    monkeypatch.setenv("LITELLM_PROXY_URL", "http://proxy.example.test:4000")
    monkeypatch.setenv("LITELLM_PROXY_API_KEY", "test-key")

    settings = Settings(_env_file=None)

    assert settings.proxy_url == "http://proxy.example.test:4000"
    assert settings.proxy_api_key == "test-key"


def test_settings_reads_brave_search_key_from_environment(monkeypatch):
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "test-search-key")

    settings = Settings(_env_file=None)

    assert settings.brave_search_api_key == "test-search-key"
