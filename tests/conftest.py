"""Shared fixtures. No test in this file requires a real LLM or real services."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.core.config import Settings
from app.core.exceptions import InferenceUnavailableError
from app.inference.base import ChatMessage, InferenceHealth, InferenceResult

_UNKNOWN = {"value": "unknown", "evidence": None}


def model_output(**overrides: Any) -> dict[str, Any]:
    """A schema-valid model output (undetermined, everything unknown) with overrides."""
    base: dict[str, Any] = {
        "language": "fr",
        "emergency_type": "undetermined",
        "candidate_types": [],
        "consciousness": dict(_UNKNOWN),
        "breathing": dict(_UNKNOWN),
        "external_bleeding": dict(_UNKNOWN),
        "reported_signs": [],
        "incident_description": None,
        "victim_count": None,
        "location": None,
    }
    base.update(copy.deepcopy(overrides))
    return base


def finding(value: str, evidence: str | None = None) -> dict[str, Any]:
    return {"value": value, "evidence": evidence}


class FakeInferenceClient:
    """Deterministic stand-in for Ollama. Returns ``content`` or raises ``error``."""

    model_name = "fake-model"

    def __init__(
        self,
        content: str | dict[str, Any] | None = None,
        error: Exception | None = None,
        health: InferenceHealth | None = None,
    ) -> None:
        self.content = json.dumps(content, ensure_ascii=False) if isinstance(content, dict) else content
        self.error = error
        self.health = health or InferenceHealth(reachable=True, model_available=True)
        self.answers: dict[str, tuple[str, str]] = {}  # question -> (answer, words of the message)
        self.intents: list[tuple[str, str]] = []  # (intent, words of the message)
        self.facts: list[tuple[str, str, str]] = []  # (fact, value, words of the message)
        self.topic: tuple[str, list[int]] = ("none", [])  # text that answers a question, its lines
        self.reply: dict[str, Any] | None = None  # rewording; None: the engine fails
        self.talk: str | None = None  # first words of an answer; None: the engine fails
        self.calls: list[Sequence[ChatMessage]] = []
        self.talk_calls: list[Sequence[ChatMessage]] = []

    async def generate_structured(
        self, messages: Sequence[ChatMessage], json_schema: dict[str, Any]
    ) -> InferenceResult:
        if "say" in json_schema["properties"]:  # first words, apart: they decide nothing
            self.talk_calls.append(messages)
            if self.talk is None or self.error is not None:
                raise InferenceUnavailableError("no talk prepared")
            content = json.dumps({"they_said": "...", "say": self.talk}, ensure_ascii=False)
            return InferenceResult(content=content, model=self.model_name, latency_ms=12.0)
        self.calls.append(messages)
        if self.error is not None:
            raise self.error
        if "covered" in json_schema["properties"]:  # rewording of validated lines
            if self.reply is None:
                raise InferenceUnavailableError("no reply prepared")
            content = json.dumps(self.reply, ensure_ascii=False)
            return InferenceResult(content=content, model=self.model_name, latency_ms=12.0)
        if "intents" in json_schema["properties"]:  # message typed during a guidance
            assert self.content is not None
            content = self._reading(json_schema)
            return InferenceResult(content=content, model=self.model_name, latency_ms=12.0)
        if "emergency_type" not in json_schema["properties"]:  # reading of an answer
            said = {name: self.answers.get(name, ("not_said", None)) for name in json_schema["properties"]}
            content = json.dumps({name: {"answer": a, "evidence": e} for name, (a, e) in said.items()})
            return InferenceResult(content=content, model=self.model_name, latency_ms=12.0)
        assert self.content is not None
        return InferenceResult(content=self.content, model=self.model_name, latency_ms=12.0)

    def _reading(self, json_schema: dict[str, Any]) -> str:
        """``content`` (a classification) in the format of ``nlp/understanding.py``."""
        assert self.content is not None
        try:
            said = json.loads(self.content)
            category = said["emergency_type"]
        except (ValueError, KeyError, TypeError):
            return self.content
        reading = {
            k: v
            for k, v in said.items()
            if k
            not in {
                "language",
                "emergency_type",
                "candidate_types",
                "incident_description",
                "victim_count",
                "location",
            }
        }
        allowed = json_schema["properties"]["answer"]["properties"]["answer"]["enum"]
        answer, words = next((a for a in self.answers.values() if a[0] in allowed), ("not_said", None))
        reading["other_emergency"] = "none" if category in {"undetermined", "out_of_scope"} else category
        reading["intents"] = [{"intent": i, "evidence": e} for i, e in self.intents]
        reading["facts"] = [{"name": n, "value": v, "evidence": e} for n, v, e in self.facts]
        reading["topic"], reading["lines"] = self.topic
        reading["answer"] = {"answer": answer, "evidence": words}
        return json.dumps(reading, ensure_ascii=False)

    async def check_health(self) -> InferenceHealth:
        return self.health


class FakeQdrant:
    def __init__(self, ready: bool = True) -> None:
        self.ready = ready

    async def is_ready(self) -> bool:
        return self.ready


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, app_env="test", max_message_length=500, log_level="WARNING")


@pytest.fixture
def make_client(settings: Settings) -> Callable[..., TestClient]:
    def _make(
        content: str | dict[str, Any] | None = None,
        error: Exception | None = None,
        health: InferenceHealth | None = None,
        qdrant_ready: bool = True,
        retriever: Any = None,
    ) -> TestClient:
        fake = FakeInferenceClient(content=content, error=error, health=health)
        app = create_app(
            settings,
            inference_client=fake,  # type: ignore[arg-type]
            qdrant=FakeQdrant(qdrant_ready),  # type: ignore[arg-type]
            retriever=retriever,
        )
        client = TestClient(app, raise_server_exceptions=False)
        client.fake = fake  # type: ignore[attr-defined]
        return client

    return _make
