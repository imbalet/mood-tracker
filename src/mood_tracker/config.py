from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Runtime settings read from environment variables and a local .env file."""

    BOT_TOKEN: str
    DB_HOST: str
    DB_PORT: int = 5432
    DB_NAME: str
    DB_USER: str
    DB_PASS: str
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    HEALTHCHECK_PORT: int = 8000
    REMINDER_POLL_INTERVAL_SECONDS: float = 60.0

    @property
    def DB_URL(self) -> URL:  # noqa: N802
        """Return the async PostgreSQL URL assembled from database settings."""
        return URL.create(
            "postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASS,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide validated runtime settings."""
    return Settings()  # pyright: ignore[reportCallIssue]
