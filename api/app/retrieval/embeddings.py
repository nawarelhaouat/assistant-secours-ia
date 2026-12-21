"""Text embeddings with BGE-M3 served by Ollama (Sprint 2).

Why Ollama rather than a Python library (sentence-transformers / FlagEmbedding)?
* Ollama is already part of the stack and runs offline on the ``backend`` network,
  so the API image stays small (no PyTorch, no 2 GB model inside the API container).
* The same embedder is used by the offline ingestion script and by the API at
  query time, which guarantees that documents and questions live in the same
  vector space.

BGE-M3 is multilingual (French, English, Arabic...) and returns 1024-dimension
dense vectors. Ollama returns them L2-normalised, so cosine similarity equals
the dot product.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import httpx

from app.core.exceptions import (
    InferenceResponseError,
    InferenceTimeoutError,
    InferenceUnavailableError,
)


class OllamaEmbedder:
    """Async client for Ollama's ``POST /api/embed`` endpoint."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        base_url: str,
        model: str = "bge-m3",
        *,
        dimension: int = 1024,
        batch_size: int = 16,
        timeout_s: float = 120.0,
        connect_timeout_s: float = 5.0,
        keep_alive: str = "30m",
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self.model_name = model
        self.dimension = dimension
        self._batch_size = batch_size
        self._timeout = httpx.Timeout(timeout_s, connect=connect_timeout_s)
        self._keep_alive = keep_alive

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed several texts (documents or queries), in batches, preserving order."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(await self._embed_batch(list(texts[start : start + self._batch_size])))
        return vectors

    async def embed_one(self, text: str) -> list[float]:
        return (await self.embed([text]))[0]

    async def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        payload = {"model": self.model_name, "input": batch, "keep_alive": self._keep_alive}
        try:
            response = await self._http.post(
                f"{self._base_url}/api/embed", json=payload, timeout=self._timeout
            )
        except httpx.ConnectTimeout as exc:
            raise InferenceUnavailableError("connection to embedding engine timed out") from exc
        except httpx.TimeoutException as exc:
            raise InferenceTimeoutError("embedding timed out") from exc
        except httpx.TransportError as exc:
            raise InferenceUnavailableError("embedding engine unreachable") from exc

        if response.status_code == 404:
            raise InferenceUnavailableError(f"embedding model '{self.model_name}' not available")
        if response.status_code >= 400:
            raise InferenceResponseError(f"embedding engine returned HTTP {response.status_code}")

        try:
            embeddings = response.json()["embeddings"]
        except (ValueError, KeyError, TypeError) as exc:
            raise InferenceResponseError("unexpected embedding envelope") from exc
        if not isinstance(embeddings, list) or len(embeddings) != len(batch):
            raise InferenceResponseError("embedding count does not match input count")
        for vector in embeddings:
            if not isinstance(vector, list) or len(vector) != self.dimension:
                raise InferenceResponseError(
                    f"expected {self.dimension}-dimension vectors from '{self.model_name}'"
                )
        return [[float(x) for x in vector] for vector in embeddings]


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity of two vectors (1 = same direction, 0 = unrelated)."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0
