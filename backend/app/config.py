from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(repr=False)
    app_origin: str = "http://localhost:5173"
    cookie_secure: bool = True
    session_hours: int = Field(default=12, ge=1, le=72)


@lru_cache
def get_settings() -> Settings:
    return Settings()
