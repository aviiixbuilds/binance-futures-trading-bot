"""Application settings, loaded from environment variables / a .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from .exceptions import ConfigurationError


class Settings(BaseSettings):
    """Runtime settings. Secrets live here and are never logged."""

    api_key: str = Field(..., validation_alias="BINANCE_API_KEY")
    api_secret: str = Field(..., validation_alias="BINANCE_API_SECRET")
    testnet: bool = Field(default=True, validation_alias="BINANCE_TESTNET")
    recv_window: int = Field(default=5000, validation_alias="BINANCE_RECV_WINDOW")
    request_timeout: int = Field(default=10, validation_alias="REQUEST_TIMEOUT_SECONDS")
    log_dir: Path = Field(default=Path("logs"), validation_alias="LOG_DIR")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    """Load settings, raising ConfigurationError if anything required is missing."""
    try:
        return Settings()
    except ValidationError as exc:
        missing = ", ".join(str(error["loc"][0]) for error in exc.errors())
        raise ConfigurationError(
            f"Missing or invalid configuration for: {missing}. "
            "Copy .env.example to .env and add your Binance testnet API credentials."
        ) from exc
