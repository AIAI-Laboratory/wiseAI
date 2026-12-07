from dataclasses import replace

import pytest

from wiseai.settings import Settings


def test_default_endpoints_and_models(monkeypatch: pytest.MonkeyPatch) -> None:
    names = (
        "LLM_URL_BASE",
        "LLM_API_KEY",
        "LLM_MODEL",
        "LLM_TIMEOUT_SECONDS",
        "IMAGE_URL_BASE",
        "IMAGE_API_KEY",
        "IMAGE_MODEL",
        "IMAGE_SIZE",
        "IMAGE_TIMEOUT_SECONDS",
        "SEARCH_API_KEY",
        "SEARCH_TIMEOUT_SECONDS",
    )
    for name in names:
        monkeypatch.delenv(name, raising=False)

    settings = Settings.from_env()

    assert settings.llm_url_base == "https://api.xah.io/v1"
    assert settings.llm_model == "openai/deepseek-v4.1-flash"
    assert settings.image_model == "openai/daongocson12022004/gpt-image-2"
    assert settings.image_url_base == settings.llm_url_base
    assert settings.llm_api_key is None
    assert settings.image_api_key is None
    assert settings.search_api_key is None


def test_llm_key_is_shared_by_text_and_image_clients(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "shared-test-key")
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)

    settings = Settings.from_env()

    assert settings.llm_api_key == "shared-test-key"
    assert settings.image_api_key == "shared-test-key"


def test_secrets_are_not_in_settings_repr(settings: Settings) -> None:
    rendered = repr(settings)
    assert "test-llm-key" not in rendered
    assert "test-image-key" not in rendered
    assert "test-search-key" not in rendered


def test_non_local_http_endpoint_is_rejected(settings: Settings) -> None:
    with pytest.raises(ValueError, match="must use HTTPS"):
        replace(settings, llm_url_base="http://llm.example/v1")
