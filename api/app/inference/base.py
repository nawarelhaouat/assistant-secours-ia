"""Engine-agnostic inference interface.

The NLP layer depends only on this protocol, so Ollama can later be replaced by
another local engine (for example vLLM) without touching domain logic.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class InferenceResult:
    """Raw (untrusted) model output plus transport metadata."""

    content: str
    model: str
    latency_ms: float
    output_tokens: int | None = None


@dataclass(frozen=True)
class InferenceHealth:
    reachable: bool
    model_available: bool


class InferenceClient(Protocol):
    model_name: str

    async def generate_structured(
        self, messages: Sequence[ChatMessage], json_schema: dict[str, Any]
    ) -> InferenceResult:
        """Run a chat completion constrained to ``json_schema``.

        Raises ``InferenceUnavailableError``, ``InferenceTimeoutError`` or
        ``InferenceResponseError``. Never interprets the content.
        """
        ...

    async def check_health(self) -> InferenceHealth: ...
