"""Groq first, the local model when Groq does not answer."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.application import _engines, create_app
from app.core.config import Settings
from app.core.exceptions import InferenceResponseError, InferenceTimeoutError, InferenceUnavailableError
from app.inference.base import ChatMessage, InferenceHealth, InferenceResult
from app.inference.fallback_client import FallbackClient, OnlineClient
from app.inference.groq_client import GroqClient
from app.inference.ollama_client import OllamaClient
from tests.conftest import FakeInferenceClient, FakeQdrant
from tests.integration.test_conversations import STRANGER, start_cpr_alert, tell
from tests.integration.test_guidance_api import Chat
from tests.integration.test_replies import GOOD_HANDS, FakeRetriever, letter

MESSAGES = [ChatMessage("user", "private words")]


class Engine:
    def __init__(self, name, error=None, up=True):
        self.model_name, self.error, self.up, self.calls = name, error, up, 0

    async def generate_structured(self, messages, json_schema):
        self.calls += 1
        if self.error:
            raise self.error
        return InferenceResult(content="{}", model=self.model_name, latency_ms=1.0)

    async def check_health(self):
        return InferenceHealth(reachable=self.up, model_available=self.up)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def pair(error=None):
    clock, groq = Clock(), Engine("groq", error)
    return FallbackClient(OnlineClient(groq, clock), Engine("local")), groq, clock


async def model_used(client):
    return (await client.generate_structured(MESSAGES, {})).model


async def test_groq_answers_when_it_can():
    client, _, _ = pair()
    assert (await model_used(client), client._local.calls) == ("groq", 0)


@pytest.mark.parametrize(
    ("error", "pause"),
    [
        (InferenceUnavailableError("rate limit reached", 864), 864),
        (InferenceUnavailableError("unreachable"), 60),
        (InferenceTimeoutError("slow"), 60),
        (InferenceUnavailableError("rate limit reached", 90_000), 3600),
    ],
)
async def test_the_local_model_takes_over_then_groq_comes_back(error, pause):
    client, groq, clock = pair(error)
    assert await model_used(client) == "local"
    clock.now += pause - 1
    assert (await model_used(client), groq.calls) == ("local", 1)  # not asked again meanwhile
    assert client.model_name == "local"
    groq.error = None
    clock.now += 1
    assert await model_used(client) == "groq"


async def test_one_refused_request_does_not_pause_groq():
    client, groq, _ = pair(InferenceResponseError("bad request"))
    assert await model_used(client) == "local"
    groq.error = None
    assert await model_used(client) == "groq"


async def test_when_both_fail_the_usual_message_is_shown():
    client, _, _ = pair(InferenceUnavailableError("x"))
    client._local.error = InferenceUnavailableError("y")
    with pytest.raises(InferenceUnavailableError):
        await client.generate_structured(MESSAGES, {})


@pytest.mark.parametrize(
    ("groq_up", "local_up"), [(True, True), (True, False), (False, True), (False, False)]
)
async def test_the_api_is_ready_when_one_engine_is(groq_up, local_up):
    client = FallbackClient(OnlineClient(Engine("groq", up=groq_up)), Engine("local", up=local_up))
    assert (await client.check_health()).reachable is (groq_up or local_up)


async def test_groq_says_how_long_to_wait():
    def refuse(request):
        return httpx.Response(429, headers={"retry-after": "864"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    with pytest.raises(InferenceUnavailableError) as error:
        await GroqClient(http, "https://groq.test", "k", "m").generate_structured(MESSAGES, {})
    assert error.value.retry_after_s == 864


def test_the_fallback_can_be_switched_off():
    groq = {"_env_file": None, "llm_provider": "groq", "groq_api_key": "k"}
    assert isinstance(_engines(Settings(**groq), None), FallbackClient)
    assert isinstance(_engines(Settings(**groq, groq_fallback=False), None), GroqClient)
    assert isinstance(_engines(Settings(_env_file=None), None), OllamaClient)


def test_a_user_is_guided_without_groq_and_the_local_model_does_not_reword(settings):
    """The limit of Groq is reached: no "service unavailable", and validated words only."""
    settings = settings.model_copy(update={"ollama_reply_languages": ["fr"]})
    local = FakeInferenceClient()
    engines = FallbackClient(
        OnlineClient(Engine("groq", InferenceUnavailableError("rate limit reached", 864))), local
    )
    app = create_app(settings, inference_client=engines, qdrant=FakeQdrant(), retriever=FakeRetriever())
    client = TestClient(app, raise_server_exceptions=False)
    client.fake = local
    chat = Chat(client)
    start_cpr_alert(chat, STRANGER)
    code, _, topic = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    local.topic = (code, [])
    local.reply = {"covered": True, "lines": [2, 3, 4], "sentences": GOOD_HANDS}
    body = tell(chat, "comment je place mes mains", intents=["ask_how"])
    assert body["reply"]["reworded"] is False
    assert body["reply"]["lines"] == [line.text for line in topic.lines]
