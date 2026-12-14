import json

import httpx
import pytest

from app.core.exceptions import InferenceResponseError, InferenceTimeoutError, InferenceUnavailableError
from app.inference.base import ChatMessage
from app.inference.ollama_client import OllamaClient

MESSAGES = [ChatMessage("system", "sys"), ChatMessage("user", "msg")]
SCHEMA = {"type": "object"}


def _client(handler) -> OllamaClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OllamaClient(http, "http://ollama:11434/", "qwen2.5:7b", temperature=0.0, num_ctx=2048)


async def test_successful_structured_call_sends_expected_payload():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"model": "qwen2.5:7b", "message": {"role": "assistant", "content": "{}"}, "eval_count": 7},
        )

    result = await _client(handler).generate_structured(MESSAGES, SCHEMA)
    assert result.content == "{}"
    assert result.output_tokens == 7
    assert captured["url"] == "http://ollama:11434/api/chat"
    body = captured["body"]
    assert body["stream"] is False
    assert body["format"] == SCHEMA
    assert body["options"]["temperature"] == 0.0
    assert body["options"]["num_ctx"] == 2048
    assert body["messages"][0] == {"role": "system", "content": "sys"}


async def test_model_not_found_is_unavailable():
    client = _client(lambda r: httpx.Response(404, json={"error": "model 'x' not found"}))
    with pytest.raises(InferenceUnavailableError):
        await client.generate_structured(MESSAGES, SCHEMA)


async def test_server_error_is_response_error():
    client = _client(lambda r: httpx.Response(500, json={"error": "boom"}))
    with pytest.raises(InferenceResponseError):
        await client.generate_structured(MESSAGES, SCHEMA)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (httpx.ConnectError("refused"), InferenceUnavailableError),
        (httpx.ConnectTimeout("slow connect"), InferenceUnavailableError),
        (httpx.ReadTimeout("slow"), InferenceTimeoutError),
    ],
)
async def test_transport_errors_mapped(exc, expected):
    def handler(request):
        raise exc

    with pytest.raises(expected):
        await _client(handler).generate_structured(MESSAGES, SCHEMA)


@pytest.mark.parametrize("payload", [{"no": "message"}, {"message": {"content": 3}}, "not-json"])
async def test_unexpected_envelope(payload):
    def handler(request):
        if isinstance(payload, str):
            return httpx.Response(200, text=payload)
        return httpx.Response(200, json=payload)

    with pytest.raises(InferenceResponseError):
        await _client(handler).generate_structured(MESSAGES, SCHEMA)


async def test_health_reports_model_availability():
    tags = {"models": [{"name": "qwen2.5:7b"}, {"name": "llama3:latest"}]}
    health = await _client(lambda r: httpx.Response(200, json=tags)).check_health()
    assert health.reachable and health.model_available

    other = {"models": [{"name": "llama3:latest"}]}
    health = await _client(lambda r: httpx.Response(200, json=other)).check_health()
    assert health.reachable and not health.model_available


async def test_health_unreachable():
    def handler(request):
        raise httpx.ConnectError("refused")

    health = await _client(handler).check_health()
    assert not health.reachable and not health.model_available
