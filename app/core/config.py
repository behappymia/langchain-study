"""Environment-backed application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated process configuration.

    Secrets are accepted from the environment but are never rendered in logs.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Traceable Knowledge Assistant"
    app_env: Literal["development", "test", "production"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    app_api_prefix: str = "/api/v1"
    app_data_dir: Path = Path("data")
    app_database_path: Path = Path("data/app.db")
    app_checkpoint_database_path: Path = Path("data/checkpoints.db")
    app_max_upload_mb: int = Field(default=20, ge=1, le=1024)

    model_provider: str = "openai"
    chat_model: str = ""
    embedding_model: str = ""
    model_api_key: str = Field(default="", repr=False)

    chroma_persist_directory: Path = Path("data/chroma")
    chroma_collection: str = "knowledge_chunks"

    langsmith_tracing: bool = False
    langsmith_api_key: str = Field(default="", repr=False)
    langsmith_project: str = "langchain-study"

    @field_validator("app_api_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Normalize and validate the versioned API prefix."""

        normalized = value.rstrip("/")
        if not normalized.startswith("/"):
            raise ValueError("APP_API_PREFIX must start with '/'")
        return normalized

    @property
    def log_level(self) -> str:
        """Expose the configured logging level with a concise name."""

        return self.app_log_level

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings once per process."""

    return Settings()
