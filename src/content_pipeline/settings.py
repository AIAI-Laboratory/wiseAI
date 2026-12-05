from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="LITELLM_",
        extra="ignore",
    )

    proxy_url: str = "http://localhost:4000"
    proxy_api_key: str = ""
    brave_search_api_key: str = Field(
        default="", validation_alias="BRAVE_SEARCH_API_KEY"
    )


class StudioSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="STUDIO_",
        extra="ignore",
    )

    database_url: str = "sqlite+aiosqlite:///./data/studio.db"
    artifact_root: str = "data/artifacts"
    platform_config_path: str = "config/platforms.yaml"
