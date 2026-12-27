"""/api/transcribe with a fake recognizer, and with the real model when it is installed (live)."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.core.config import Settings
from app.domain.emergencies.enums import RequestLanguage
from app.speech.recognizer import Transcript
from tests.conftest import FakeInferenceClient, FakeQdrant
from tests.unit.test_speech import wav

URL = "/api/transcribe"


class FakeRecognizer:
    def __init__(self) -> None:
        self.calls = []

    async def transcribe(self, samples, language):
        self.calls.append((len(samples), language))
        return Transcript("Il saigne", "fr")


def client_with(recognizer=None, **settings) -> TestClient:
    app = create_app(
        Settings(_env_file=None, app_env="test", log_level="WARNING", **settings),
        inference_client=FakeInferenceClient(),
        qdrant=FakeQdrant(),
        speech_recognizer=recognizer,
    )
    return TestClient(app, raise_server_exceptions=False)


def test_recording_becomes_text():
    fake = FakeRecognizer()
    r = client_with(fake).post(URL, params={"language": "darija"}, content=wav())
    assert r.status_code == 200
    assert r.json() == {"text": "Il saigne", "language": "fr"}
    assert fake.calls == [(1600, RequestLanguage.DARIJA)]


def test_unreadable_audio():
    fake = FakeRecognizer()
    r = client_with(fake).post(URL, content=b"hello")
    assert (r.status_code, r.json()["error"]["code"]) == (422, "invalid_audio")
    assert fake.calls == []


def test_too_long_recording():
    fake = FakeRecognizer()
    r = client_with(fake, max_audio_seconds=5).post(URL, content=wav(b"\x00\x00" * 16_000 * 6))
    assert (r.status_code, r.json()["error"]["code"]) == (413, "audio_too_long")
    assert fake.calls == []


def test_unknown_language():
    r = client_with(FakeRecognizer()).post(URL, params={"language": "de"}, content=wav())
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unsupported_language")


def test_model_not_installed(tmp_path):
    r = client_with(speech_model_dir=tmp_path).post(URL, content=wav())
    assert (r.status_code, r.json()["error"]["code"]) == (503, "speech_unavailable")


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="set RUN_LIVE_TESTS=1")
def test_real_model_ignores_silence():
    client = client_with(speech_model_dir=Path(os.getenv("SPEECH_MODEL_DIR", "models/speech")))
    r = client.post(URL, content=wav(b"\x00\x00" * 16_000 * 3))
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "", "language": None}
