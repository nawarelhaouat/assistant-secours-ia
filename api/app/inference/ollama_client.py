"""Ollama implementation of the inference interface (HTTP API, local only)."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx

from app.core.exceptions import (
    InferenceResponseError,
    InferenceTimeoutError,
    InferenceUnavailableError,
)
from app.inference.base import ChatMessage, InferenceHealth, InferenceResult


class OllamaClient:
    """Thin async client for ``POST /api/chat`` with structured outputs.

    Uses Ollama's JSON-schema ``format`` parameter (grammar-constrained decoding)
    and deterministic sampling options. Contains no business logic.
    """

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        base_url: str,
        model: str,
        *,
        connect_timeout_s: float = 5.0,
        inference_timeout_s: float = 180.0,
        temperature: float = 0.0,
        num_ctx: int = 4096,
        keep_alive: str = "30m",
        seed: int = 42,
    ) -> None:
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self.model_name = model
        self._timeout = httpx.Timeout(inference_timeout_s, connect=connect_timeout_s)
        self._health_timeout = httpx.Timeout(connect_timeout_s, connect=connect_timeout_s)
        self._options = {"temperature": temperature, "num_ctx": num_ctx, "seed": seed}
        self._keep_alive = keep_alive

    async def generate_structured(
        self, messages: Sequence[ChatMessage], json_schema: dict[str, Any]
    ) -> InferenceResult:
        payload = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "format": json_schema,
            "options": self._options,
            "keep_alive": self._keep_alive,
        }
        started = time.perf_counter()
        try:
            response = await self._http.post(
                f"{self._base_url}/api/chat", json=payload, timeout=self._timeout
            )
        except httpx.ConnectTimeout as exc:
            raise InferenceUnavailableError("connection to inference engine timed out") from exc
        except httpx.TimeoutException as exc:
            raise InferenceTimeoutError("inference timed out") from exc
        except httpx.TransportError as exc:
            raise InferenceUnavailableError("inference engine unreachable") from exc
        latency_ms = (time.perf_counter() - started) * 1000

        if response.status_code == 404:
            raise InferenceUnavailableError(f"model '{self.model_name}' not available")
        if response.status_code >= 400:
            raise InferenceResponseError(f"inference engine returned HTTP {response.status_code}")

        try:
            body = response.json()
            content = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise InferenceResponseError("unexpected inference envelope") from exc
        if not isinstance(content, str):
            raise InferenceResponseError("unexpected inference content type")

        output_tokens = body.get("eval_count")
        return InferenceResult(
            content=content,
            model=str(body.get("model", self.model_name)),
            latency_ms=latency_ms,
            output_tokens=output_tokens if isinstance(output_tokens, int) else None,
        )

    async def check_health(self) -> InferenceHealth:
        try:
            response = await self._http.get(f"{self._base_url}/api/tags", timeout=self._health_timeout)
            response.raise_for_status()
            models = {m.get("name") for m in response.json().get("models", [])}
        except (httpx.HTTPError, ValueError, AttributeError):
            return InferenceHealth(reachable=False, model_available=False)
        wanted = {self.model_name, f"{self.model_name}:latest"}
        return InferenceHealth(reachable=True, model_available=bool(models & wanted))

    async def list_models(self) -> list[str]:
        response = await self._http.get(f"{self._base_url}/api/tags", timeout=self._health_timeout)
        response.raise_for_status()
        return [m["name"] for m in response.json().get("models", [])]
