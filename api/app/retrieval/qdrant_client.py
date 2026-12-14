"""Minimal Qdrant connectivity adapter (REST API over HTTPX).

Sprint 1 only verifies that the vector database is deployed and reachable.
Collections, embeddings and retrieval belong to Sprint 2; the official
``qdrant-client`` package can replace this adapter then.
"""

from __future__ import annotations

import httpx


class QdrantConnector:
    def __init__(self, http_client: httpx.AsyncClient, base_url: str, timeout_s: float = 3.0) -> None:
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_s)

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
