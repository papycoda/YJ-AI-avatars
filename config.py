from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from YJ_* environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="YJ_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "YJ AI Avatars"
    storage_backend: Literal["filesystem", "mongodb"] = "filesystem"
    avatar_dir: Path = Path("static/pictures")
    artifact_dir: Path = Path("artifacts")
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    mongo_url: str = "mongodb://localhost:27017"
    mongo_database: str = "avatardb"
    mongo_timeout_ms: int = Field(default=3000, ge=100)

    @property
    def parsed_cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
