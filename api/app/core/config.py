"""Centralized application configuration loaded from environment variables."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain.emergencies.enums import ResponseLanguage


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class LLMProvider(StrEnum):
    OLLAMA = "ollama"  # local, default
    GROQ = "groq"  # online: messages leave the machine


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

    # Which engine classifies the messages. Embeddings always use Ollama.
    llm_provider: LLMProvider = LLMProvider.OLLAMA

    ollama_base_url: HttpUrl = HttpUrl("http://localhost:11434")
    ollama_model: str = Field(default="qwen2.5:7b", min_length=1)
    ollama_connect_timeout_s: float = Field(default=5.0, gt=0)
    ollama_inference_timeout_s: float = Field(default=180.0, gt=0)
    ollama_temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    ollama_num_ctx: int = Field(default=4096, ge=512)
    ollama_keep_alive: str = "30m"

    groq_api_key: SecretStr = SecretStr("")
    groq_base_url: HttpUrl = HttpUrl("https://api.groq.com/openai/v1")
    groq_model: str = Field(default="openai/gpt-oss-120b", min_length=1)
    groq_reasoning_effort: str = "low"  # accepted values depend on the model; empty = not sent
    groq_inference_timeout_s: float = Field(default=30.0, gt=0)
    # When Groq does not answer (limit reached, no network), the local model does.
    groq_fallback: bool = True

    # Off switch of the reworded replies, per engine and per language. In a language that is not
    # listed, a question gets the validated lines word for word. Only list a language once
    # scripts/evaluate_replies.py shows that the model is reliable in it.
    groq_reply_languages: list[ResponseLanguage] = [
        ResponseLanguage.FR,
        ResponseLanguage.EN,
        ResponseLanguage.AR,
    ]
    ollama_reply_languages: list[ResponseLanguage] = []
    # Languages in which the LLM writes the first words of an answer (never the advice: see
    # guardrails/talk_validation.py). Elsewhere they are sentences written by the team.
    groq_talk_languages: list[ResponseLanguage] = [
        ResponseLanguage.FR,
        ResponseLanguage.EN,
        ResponseLanguage.AR,
    ]
    ollama_talk_languages: list[ResponseLanguage] = [ResponseLanguage.FR, ResponseLanguage.EN]
    talk_timeout_s: float = Field(default=12.0, gt=0)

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

    # Guidance sessions (kept in memory, lost when the API restarts).
    session_ttl_minutes: int = Field(default=60, ge=1, le=1440)
    max_sessions: int = Field(default=500, ge=1)
    # The full fiche is a complement of the steps: never wait longer than this for it.
    guidance_retrieval_timeout_s: float = Field(default=10.0, gt=0)

    # Speech recognition (Whisper on this machine). Files installed by scripts/setup_speech.py.
    speech_model_dir: Path = Path("models/speech")
    speech_num_threads: int = Field(default=4, ge=1, le=64)
    max_audio_seconds: int = Field(default=60, ge=5, le=300)

    log_level: str = "INFO"
    allowed_origins: list[str] = Field(default_factory=list)

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"invalid log level: {value}")
        return level

    @model_validator(mode="after")
    def _groq_needs_a_key(self) -> Settings:
        if self.llm_provider is LLMProvider.GROQ and not self.groq_api_key.get_secret_value().strip():
            raise ValueError("LLM_PROVIDER=groq requires GROQ_API_KEY in .env")
        return self

    @property
    def reply_languages(self) -> list[ResponseLanguage]:
        """Languages in which the model in use may explain in its own words."""
        groq = self.llm_provider is LLMProvider.GROQ
        return self.groq_reply_languages if groq else self.ollama_reply_languages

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
