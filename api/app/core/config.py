"""Centralized application configuration loaded from environment variables."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, HttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Runtime settings.

    Every infrastructure value is configurable through an environment variable of
    the same name in upper case (for example ``OLLAMA_BASE_URL``). Defaults target
    local development; Docker Compose overrides the service URLs with Docker DNS
    names.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Assistant Secours IA"
    app_env: Environment = Environment.DEVELOPMENT
    api_host: str = "0.0.0.0"  # noqa: S104 - bound inside the container; publication is restricted by Compose
    api_port: int = Field(default=8000, ge=1, le=65535)

    ollama_base_url: HttpUrl = HttpUrl("http://localhost:11434")
    ollama_model: str = Field(default="qwen2.5:7b", min_length=1)
    ollama_connect_timeout_s: float = Field(default=5.0, gt=0)
    ollama_inference_timeout_s: float = Field(default=180.0, gt=0)
    ollama_temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    ollama_num_ctx: int = Field(default=4096, ge=512)
    ollama_keep_alive: str = "30m"

    # Embeddings (Sprint 2 RAG): BGE-M3 served by the same Ollama instance.
    embedding_model: str = Field(default="bge-m3", min_length=1)
    embedding_dimension: int = Field(default=1024, ge=1)
    embedding_batch_size: int = Field(default=16, ge=1, le=256)
    embedding_timeout_s: float = Field(default=120.0, gt=0)

    qdrant_url: HttpUrl = HttpUrl("http://localhost:6333")
    qdrant_timeout_s: float = Field(default=3.0, gt=0)
    qdrant_collection: str = Field(default="protocols", pattern=r"^[A-Za-z0-9_-]+$")

    max_message_length: int = Field(default=1000, ge=10, le=10_000)
    max_model_output_chars: int = Field(default=8000, ge=500)

    log_level: str = "INFO"
    allowed_origins: list[str] = Field(default_factory=list)

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"invalid log level: {value}")
        return level

    @property
    def ollama_url(self) -> str:
        return str(self.ollama_base_url).rstrip("/")

    @property
    def qdrant_base_url(self) -> str:
        return str(self.qdrant_url).rstrip("/")


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
