import json

import httpx
import pytest

from app.core.exceptions import InferenceResponseError, InferenceUnavailableError
from app.retrieval.embeddings import OllamaEmbedder, cosine_similarity


def _embedder(handler, **kwargs) -> OllamaEmbedder:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OllamaEmbedder(http, "http://ollama:11434/", "bge-m3", dimension=3, **kwargs)


async def test_embed_batches_and_preserves_order():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body["input"])
        assert str(request.url) == "http://ollama:11434/api/embed"
        assert body["model"] == "bge-m3"
        return httpx.Response(200, json={"embeddings": [[float(len(t)), 0.0, 1.0] for t in body["input"]]})

    vectors = await _embedder(handler, batch_size=2).embed(["a", "bb", "ccc"])
    assert calls == [["a", "bb"], ["ccc"]]
    assert [v[0] for v in vectors] == [1.0, 2.0, 3.0]


async def test_missing_model_is_unavailable():
    embedder = _embedder(lambda r: httpx.Response(404, json={"error": "model not found"}))
    with pytest.raises(InferenceUnavailableError):
        await embedder.embed_one("x")


async def test_wrong_dimension_is_rejected():
    embedder = _embedder(lambda r: httpx.Response(200, json={"embeddings": [[0.1, 0.2]]}))
    with pytest.raises(InferenceResponseError):
        await embedder.embed_one("x")


async def test_wrong_count_is_rejected():
    embedder = _embedder(lambda r: httpx.Response(200, json={"embeddings": []}))
    with pytest.raises(InferenceResponseError):
        await embedder.embed(["x"])


def test_cosine_similarity():
    assert cosine_similarity([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    assert cosine_similarity([0, 0], [1, 0]) == 0.0
