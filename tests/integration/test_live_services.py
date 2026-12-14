"""Infrastructure-dependent tests. Opt-in: set RUN_LIVE_TESTS=1 (and service URLs)."""

import os

import httpx
import pytest

from app.core.config import Settings
from app.inference.ollama_client import OllamaClient
from app.retrieval.qdrant_client import QdrantConnector

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="set RUN_LIVE_TESTS=1 to run live tests"),
]


@pytest.fixture
def live_settings() -> Settings:
    return Settings()


async def test_qdrant_reachable(live_settings):
    async with httpx.AsyncClient() as http:
        qdrant = QdrantConnector(http, live_settings.qdrant_base_url)
        assert await qdrant.is_ready()
        assert await qdrant.version()
        assert isinstance(await qdrant.list_collections(), list)


async def test_ollama_reachable_and_model_available(live_settings):
    async with httpx.AsyncClient() as http:
        client = OllamaClient(http, live_settings.ollama_url, live_settings.ollama_model)
        health = await client.check_health()
        assert health.reachable, "Ollama is not reachable"
        assert health.model_available, f"model {live_settings.ollama_model} is not pulled"
