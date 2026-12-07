import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class Settings:
    llm_url_base: str
    llm_api_key: str | None = field(repr=False)
    llm_model: str
    llm_timeout_seconds: float
    image_url_base: str
    image_api_key: str | None = field(repr=False)
    image_model: str
    image_size: str
    image_timeout_seconds: float
    search_api_key: str | None = field(repr=False)
    search_timeout_seconds: float

    @classmethod
    def from_env(cls) -> "Settings":
        llm_url_base = os.getenv("LLM_URL_BASE", "https://api.xah.io/v1").rstrip("/")
        llm_api_key = os.getenv("LLM_API_KEY")
        return cls(
            llm_url_base=llm_url_base,
            llm_api_key=llm_api_key,
            llm_model=os.getenv("LLM_MODEL", "openai/deepseek-v4.1-flash"),
            llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "45")),
            image_url_base=os.getenv("IMAGE_URL_BASE", llm_url_base).rstrip("/"),
            image_api_key=os.getenv("IMAGE_API_KEY") or llm_api_key,
            image_model=os.getenv(
                "IMAGE_MODEL", "openai/daongocson12022004/gpt-image-2"
            ),
            image_size=os.getenv("IMAGE_SIZE", "1024x1024"),
            image_timeout_seconds=float(os.getenv("IMAGE_TIMEOUT_SECONDS", "120")),
            search_api_key=os.getenv("SEARCH_API_KEY"),
            search_timeout_seconds=float(os.getenv("SEARCH_TIMEOUT_SECONDS", "20")),
        )

    def __post_init__(self) -> None:
        for name, url in (
            ("LLM_URL_BASE", self.llm_url_base),
            ("IMAGE_URL_BASE", self.image_url_base),
        ):
            parsed = urlsplit(url)
            is_local_http = parsed.scheme == "http" and parsed.hostname in {
                "localhost",
                "127.0.0.1",
                "::1",
            }
            if parsed.scheme != "https" and not is_local_http:
                raise ValueError(
                    f"{name} must use HTTPS (HTTP is allowed for localhost)"
                )
            if not parsed.netloc:
                raise ValueError(f"{name} must be an absolute URL")
        if self.llm_timeout_seconds <= 0 or self.image_timeout_seconds <= 0:
            raise ValueError("LLM and image timeouts must be positive")
        if self.search_timeout_seconds <= 0:
            raise ValueError("SEARCH_TIMEOUT_SECONDS must be positive")
