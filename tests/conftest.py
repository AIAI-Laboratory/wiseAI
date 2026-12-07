import pytest

from wiseai.settings import Settings


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    values = {
        "LLM_URL_BASE": "https://llm.test/v1",
        "LLM_API_KEY": "test-llm-key",
        "LLM_MODEL": "openai/test-chat",
        "IMAGE_URL_BASE": "https://images.test/v1",
        "IMAGE_API_KEY": "test-image-key",
        "IMAGE_MODEL": "openai/test-image",
        "SEARCH_API_KEY": "test-search-key",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    return Settings.from_env()
