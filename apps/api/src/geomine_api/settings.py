"""Application settings loaded from environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class APISettings(BaseSettings):
    """Configuration for the GeoMine API server."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    artifacts_dir: Path = Path("artifacts")
    config_dir: Path = Path("config")
    data_dir: Path = Path("data")
    static_dir: Path | None = None
    cors_origins: list[str] = ["*"]
