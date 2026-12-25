import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings


def test_defaults_are_safe_for_development():
    s = Settings(_env_file=None)
    assert s.app_env is Environment.DEVELOPMENT
    assert s.ollama_model == "qwen2.5:7b"
    assert s.ollama_temperature == 0.0
    assert s.max_message_length == 1000
    assert s.allowed_origins == []


def test_environment_overrides(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:3b")
    monkeypatch.setenv("MAX_MESSAGE_LENGTH", "300")
    monkeypatch.setenv("ALLOWED_ORIGINS", '["http://localhost:5173"]')
    monkeypatch.setenv("LOG_LEVEL", "debug")
    s = Settings(_env_file=None)
    assert s.ollama_url == "http://ollama:11434"
    assert s.ollama_model == "qwen2.5:3b"
    assert s.max_message_length == 300
    assert s.allowed_origins == ["http://localhost:5173"]
    assert s.log_level == "DEBUG"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LOG_LEVEL", "verbose"),
        ("OLLAMA_BASE_URL", "not a url"),
        ("MAX_MESSAGE_LENGTH", "0"),
        ("OLLAMA_TEMPERATURE", "3"),
        ("API_PORT", "70000"),
    ],
)
def test_invalid_values_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_groq_requires_a_key_and_never_prints_it():
    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        Settings(_env_file=None, llm_provider="groq")
    s = Settings(_env_file=None, llm_provider="groq", groq_api_key="secret-key")
    assert "secret-key" not in repr(s)


def test_provider_selects_the_client():
    from app.application import _inference_client
    from app.inference.groq_client import GroqClient
    from app.inference.ollama_client import OllamaClient

    assert isinstance(_inference_client(Settings(_env_file=None), None), OllamaClient)
    groq = _inference_client(Settings(_env_file=None, llm_provider="groq", groq_api_key="k"), None)
    assert isinstance(groq, GroqClient)
