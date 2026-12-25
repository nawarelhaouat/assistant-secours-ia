import json
import logging

import httpx
import pytest

from app.core.exceptions import InferenceResponseError, InferenceTimeoutError, InferenceUnavailableError
from app.inference.base import ChatMessage
from app.inference.groq_client import GroqClient, strict_schema
from app.schemas.llm_output import model_output_json_schema

MESSAGES = [ChatMessage("system", "sys"), ChatMessage("user", "private words")]
SCHEMA = {"type": "object"}


def _client(handler, **options) -> GroqClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return GroqClient(http, "https://groq.test/openai/v1/", "secret-key", "some-model", **options)


async def test_successful_call_sends_expected_request():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(
            200,
            json={
                "model": "some-model",
                "choices": [{"message": {"role": "assistant", "content": "{}"}}],
                "usage": {"completion_tokens": 7},
            },
        )

    result = await _client(handler, reasoning_effort="low").generate_structured(MESSAGES, SCHEMA)
    assert result.content == "{}"
    assert result.output_tokens == 7
    request = captured["request"]
    assert str(request.url) == "https://groq.test/openai/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer secret-key"
    body = json.loads(request.content)
    assert body["temperature"] == 0.0
    assert body["reasoning_effort"] == "low"
    assert body["response_format"]["json_schema"] == {
        "name": "classification",
        "strict": True,
        "schema": SCHEMA,
    }


async def test_reasoning_effort_is_omitted_when_empty():
    def handler(request):
        assert "reasoning_effort" not in json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    await _client(handler, reasoning_effort="").generate_structured(MESSAGES, SCHEMA)


def test_strict_schema_only_drops_size_limits():
    original = model_output_json_schema()
    schema = strict_schema(original)
    dumped = json.dumps(schema)
    for keyword in ("maxLength", "minLength", "maxItems", "minimum", "maximum"):
        assert keyword not in dumped
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(original["properties"]) == set(schema["properties"])
    assert "maxItems" in json.dumps(original)  # the source is not modified


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (400, InferenceResponseError),
        (401, InferenceUnavailableError),
        (404, InferenceUnavailableError),
        (429, InferenceUnavailableError),
        (503, InferenceUnavailableError),
    ],
)
async def test_http_errors_are_mapped_and_logged_without_secrets(status, expected, caplog):
    client = _client(lambda r: httpx.Response(status, json={"error": {"message": "private words"}}))
    with caplog.at_level(logging.WARNING), pytest.raises(expected):
        await client.generate_structured(MESSAGES, SCHEMA)
    logged = str([vars(record) for record in caplog.records])
    assert "groq_request_failed" in logged
    assert "secret-key" not in logged
    assert "private words" not in logged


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


@pytest.mark.parametrize("payload", [{"choices": []}, {"choices": [{"message": {"content": None}}]}])
async def test_unexpected_envelope(payload):
    with pytest.raises(InferenceResponseError):
        await _client(lambda r: httpx.Response(200, json=payload)).generate_structured(MESSAGES, SCHEMA)


async def test_health():
    health = await _client(
        lambda r: httpx.Response(200, json={"data": [{"id": "some-model"}]})
    ).check_health()
    assert health.reachable and health.model_available
    health = await _client(lambda r: httpx.Response(200, json={"data": [{"id": "x"}]})).check_health()
    assert health.reachable and not health.model_available
    health = await _client(lambda r: httpx.Response(401)).check_health()
    assert not health.reachable
