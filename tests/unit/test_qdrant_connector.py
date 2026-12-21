import json

import httpx
import pytest

from app.core.exceptions import VectorStoreError
from app.retrieval.qdrant_client import Point, QdrantConnector


def _connector(handler) -> tuple[QdrantConnector, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(recording))
    return QdrantConnector(http, "http://qdrant:6333/"), seen


async def test_create_collection_recreate_drops_existing_first():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/exists"):
            return httpx.Response(200, json={"result": {"exists": True}})
        return httpx.Response(200, json={"result": True})

    qdrant, seen = _connector(handler)
    await qdrant.create_collection("protocols", 1024, recreate=True)
    assert [(r.method, r.url.path) for r in seen] == [
        ("GET", "/collections/protocols/exists"),
        ("DELETE", "/collections/protocols"),
        ("PUT", "/collections/protocols"),
    ]
    assert json.loads(seen[-1].content) == {"vectors": {"size": 1024, "distance": "Cosine"}}


async def test_upsert_sends_points_and_waits():
    qdrant, seen = _connector(lambda r: httpx.Response(200, json={"result": {"status": "completed"}}))
    await qdrant.upsert("protocols", [Point("id-1", [0.1, 0.2], {"category": "burn"})])
    request = seen[0]
    assert request.method == "PUT"
    assert request.url.params["wait"] == "true"
    assert json.loads(request.content)["points"] == [
        {"id": "id-1", "vector": [0.1, 0.2], "payload": {"category": "burn"}}
    ]


async def test_search_builds_filter_and_parses_points():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"result": {"points": [{"id": "a", "score": 0.82, "payload": {"category": "burn"}}]}},
        )

    qdrant, seen = _connector(handler)
    hits = await qdrant.search("protocols", [0.1], limit=3, filters={"category": ["burn", "general"]})
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/collections/protocols/points/query"
    assert body["limit"] == 3
    assert body["filter"] == {"must": [{"key": "category", "match": {"any": ["burn", "general"]}}]}
    assert hits[0].id == "a"
    assert hits[0].score == pytest.approx(0.82)
    assert hits[0].payload == {"category": "burn"}


async def test_http_error_becomes_vector_store_error():
    qdrant, _ = _connector(lambda r: httpx.Response(404, json={"status": {"error": "Not found"}}))
    with pytest.raises(VectorStoreError):
        await qdrant.count("missing")


async def test_unreachable_becomes_vector_store_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    qdrant, _ = _connector(handler)
    with pytest.raises(VectorStoreError):
        await qdrant.collection_exists("protocols")


async def test_scroll_filters_without_vectors():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"result": {"points": [{"id": "a", "payload": {"chunk_index": 0}}]}})

    qdrant, seen = _connector(handler)
    points = await qdrant.scroll("protocols", filters={"source_id": ["psc"]})
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/collections/protocols/points/scroll"
    assert body["with_vector"] is False
    assert body["filter"] == {"must": [{"key": "source_id", "match": {"any": ["psc"]}}]}
    assert points[0].payload == {"chunk_index": 0}
