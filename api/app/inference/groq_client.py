"""Groq implementation of the inference interface (online, optional).

Selected with ``LLM_PROVIDER=groq``. The user's message then leaves the machine:
use simulated data only. Embeddings and protocol retrieval stay local.
"""

from __future__ import annotations

import logging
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

logger = logging.getLogger(__name__)

# Size limits are not documented for Groq's strict mode, so they are not sent.
# They still apply: the output is validated against the full schema afterwards.
_LIMIT_KEYWORDS = {"minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum"}

# Input plus output must fit in the tokens-per-minute limit of the free plan.
_MAX_OUTPUT_TOKENS = 2000


def strict_schema(node: Any) -> Any:
    """Copy of a JSON schema without the size limits."""
    if isinstance(node, dict):
        return {k: strict_schema(v) for k, v in node.items() if k not in _LIMIT_KEYWORDS}
    if isinstance(node, list):
        return [strict_schema(item) for item in node]
    return node


def _seconds(retry_after: str | None) -> float | None:
    try:
        return max(0.0, float(retry_after)) if retry_after else None
    except ValueError:  # the header may also be a date
        return None


class GroqClient:
    """Thin async client for Groq's OpenAI-compatible API with strict structured outputs."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        base_url: str,
        api_key: str,
        model: str,
        *,
        connect_timeout_s: float = 5.0,
        inference_timeout_s: float = 30.0,
        temperature: float = 0.0,
        reasoning_effort: str | None = None,
        seed: int = 42,
    ) -> None:
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self.model_name = model
        self._timeout = httpx.Timeout(inference_timeout_s, connect=connect_timeout_s)
        self._health_timeout = httpx.Timeout(connect_timeout_s, connect=connect_timeout_s)
        self._temperature = temperature
        self._reasoning_effort = reasoning_effort
        self._seed = seed

    async def generate_structured(
        self, messages: Sequence[ChatMessage], json_schema: dict[str, Any]
    ) -> InferenceResult:
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self._temperature,
            "seed": self._seed,
            "max_completion_tokens": _MAX_OUTPUT_TOKENS,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "classification",
                    "strict": True,
                    "schema": strict_schema(json_schema),
                },
            },
        }
        if self._reasoning_effort:
            payload["reasoning_effort"] = self._reasoning_effort

        started = time.perf_counter()
        try:
            response = await self._http.post(
                f"{self._base_url}/chat/completions",
                json=payload,
                headers=self._headers,
                timeout=self._timeout,
            )
        except httpx.ConnectTimeout as exc:
            raise InferenceUnavailableError("connection to Groq timed out") from exc
        except httpx.TimeoutException as exc:
            raise InferenceTimeoutError("inference timed out") from exc
        except httpx.TransportError as exc:
            raise InferenceUnavailableError("Groq unreachable") from exc
        latency_ms = (time.perf_counter() - started) * 1000

        if response.status_code >= 400:
            self._raise_for_status(response)

        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise InferenceResponseError("unexpected inference envelope") from exc
        if not isinstance(content, str):
            raise InferenceResponseError("unexpected inference content type")

        output_tokens = (body.get("usage") or {}).get("completion_tokens")
        return InferenceResult(
            content=content,
            model=str(body.get("model", self.model_name)),
            latency_ms=latency_ms,
            output_tokens=output_tokens if isinstance(output_tokens, int) else None,
        )

    def _raise_for_status(self, response: httpx.Response) -> None:
        """Log the cause (never the key nor the message), then raise the matching error."""
        status = response.status_code
        causes = {
            401: "API key rejected: check GROQ_API_KEY",
            403: "access refused for this key",
            404: f"model '{self.model_name}' not available: check GROQ_MODEL",
            429: "rate limit reached",
        }
        cause = causes.get(status, f"HTTP {status}")
        logger.warning(
            "groq_request_failed",
            extra={"status": status, "cause": cause, "retry_after_s": response.headers.get("retry-after")},
        )
        if status in causes or status >= 500:
            raise InferenceUnavailableError(cause, _seconds(response.headers.get("retry-after")))
        raise InferenceResponseError(cause)

    async def check_health(self) -> InferenceHealth:
        try:
            response = await self._http.get(
                f"{self._base_url}/models", headers=self._headers, timeout=self._health_timeout
            )
            response.raise_for_status()
            models = {m.get("id") for m in response.json().get("data", [])}
        except (httpx.HTTPError, ValueError, AttributeError):
            return InferenceHealth(reachable=False, model_available=False)
        return InferenceHealth(reachable=True, model_available=self.model_name in models)
