"""Qdrant adapter (REST API over HTTPX).

Sprint 1: connectivity (``is_ready``, ``version``, ``list_collections``).
Sprint 2: collection management, upsert and filtered vector search for the RAG.

The REST API is used directly instead of the ``qdrant-client`` package: the few
calls we need fit in this file, add no dependency (gRPC, numpy...) to the API
image, and are easy to test with ``httpx.MockTransport``. Qdrant REST reference:
https://api.qdrant.tech/api-reference
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.exceptions import VectorStoreError


@dataclass(frozen=True)
class Point:
    id: str
    vector: list[float]
    payload: dict[str, Any]


@dataclass(frozen=True)
class ScoredPoint:
    id: str
    score: float
    payload: dict[str, Any]


class QdrantConnector:
    def __init__(
        self,
        http_client: httpx.AsyncClient,
        base_url: str,
        timeout_s: float = 3.0,
        write_timeout_s: float = 60.0,
    ) -> None:
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_s)
        self._write_timeout = httpx.Timeout(write_timeout_s)

    async def is_ready(self) -> bool:
        """``True`` when Qdrant answers its readiness probe."""
        try:
            response = await self._http.get(f"{self._base_url}/readyz", timeout=self._timeout)
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    async def version(self) -> str | None:
        try:
            response = await self._http.get(f"{self._base_url}/", timeout=self._timeout)
            response.raise_for_status()
            return str(response.json().get("version"))
        except (httpx.HTTPError, ValueError, AttributeError):
            return None

    async def list_collections(self) -> list[str]:
        response = await self._http.get(f"{self._base_url}/collections", timeout=self._timeout)
        response.raise_for_status()
        return [c["name"] for c in response.json()["result"]["collections"]]

    # ------------------------------------------------------------------ Sprint 2: RAG

    async def collection_exists(self, name: str) -> bool:
        body = await self._request("GET", f"/collections/{name}/exists")
        return bool(body["result"]["exists"])

    async def create_collection(self, name: str, vector_size: int, *, recreate: bool = False) -> None:
        """Create a collection of cosine-distance vectors (dropping it first when ``recreate``)."""
        if recreate and await self.collection_exists(name):
            await self._request("DELETE", f"/collections/{name}")
        await self._request(
            "PUT",
            f"/collections/{name}",
            json={"vectors": {"size": vector_size, "distance": "Cosine"}},
        )

    async def create_keyword_index(self, name: str, field: str) -> None:
        """Index a payload field so that filters on it stay fast as the collection grows."""
        await self._request(
            "PUT",
            f"/collections/{name}/index",
            params={"wait": "true"},
            json={"field_name": field, "field_schema": "keyword"},
        )

    async def upsert(self, name: str, points: Sequence[Point]) -> None:
        """Insert or replace points (same id = replaced, so re-indexing is idempotent)."""
        await self._request(
            "PUT",
            f"/collections/{name}/points",
            params={"wait": "true"},
            json={"points": [{"id": p.id, "vector": p.vector, "payload": p.payload} for p in points]},
        )

    async def count(self, name: str) -> int:
        body = await self._request("POST", f"/collections/{name}/points/count", json={"exact": True})
        return int(body["result"]["count"])

    async def search(
        self,
        name: str,
        vector: Sequence[float],
        *,
        limit: int = 5,
        filters: dict[str, Sequence[str]] | None = None,
        score_threshold: float | None = None,
    ) -> list[ScoredPoint]:
        """Nearest neighbours of ``vector``.

        ``filters`` maps a payload field to the accepted values, for example
        ``{"category": ["cardiac_arrest", "general"]}``; all fields must match.
        """
        query: dict[str, Any] = {"query": list(vector), "limit": limit, "with_payload": True}
        if filters:
            query["filter"] = self._filter(filters)
        if score_threshold is not None:
            query["score_threshold"] = score_threshold
        body = await self._request("POST", f"/collections/{name}/points/query", json=query)
        try:
            return [
                ScoredPoint(id=str(p["id"]), score=float(p["score"]), payload=p.get("payload") or {})
                for p in body["result"]["points"]
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise VectorStoreError("unexpected search response") from exc

    async def scroll(
        self, name: str, *, filters: dict[str, Sequence[str]], limit: int = 100
    ) -> list[ScoredPoint]:
        """All points matching ``filters`` (no vector, no ranking; score is 0)."""
        query: dict[str, Any] = {
            "filter": self._filter(filters),
            "limit": limit,
            "with_payload": True,
            "with_vector": False,
        }
        body = await self._request("POST", f"/collections/{name}/points/scroll", json=query)
        try:
            return [
                ScoredPoint(id=str(p["id"]), score=0.0, payload=p.get("payload") or {})
                for p in body["result"]["points"]
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise VectorStoreError("unexpected scroll response") from exc

    @staticmethod
    def _filter(filters: dict[str, Sequence[str]]) -> dict[str, Any]:
        return {"must": [{"key": key, "match": {"any": list(values)}} for key, values in filters.items()]}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        timeout = self._timeout if method == "GET" else self._write_timeout
        try:
            response = await self._http.request(
                method, f"{self._base_url}{path}", json=json, params=params, timeout=timeout
            )
        except httpx.HTTPError as exc:
            raise VectorStoreError(f"Qdrant unreachable ({exc.__class__.__name__})") from exc
        if response.status_code >= 400:
            detail = response.text[:300]
            raise VectorStoreError(f"Qdrant {method} {path} returned HTTP {response.status_code}: {detail}")
        try:
            return response.json()
        except ValueError as exc:
            raise VectorStoreError("Qdrant returned invalid JSON") from exc
