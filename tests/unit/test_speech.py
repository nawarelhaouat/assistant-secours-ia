"""Audio reading and splitting. The model itself is not needed here."""

import asyncio
import io
import wave

import pytest
from scripts.setup_speech import DETECTOR, WHISPER_FILES

from app.core.exceptions import InvalidAudioError, SpeechUnavailableError
from app.domain.emergencies.enums import RequestLanguage
from app.speech.audio import SAMPLE_RATE, read_wav
from app.speech.recognizer import MODEL_FILES, PADDING_S, WhisperRecognizer, group_parts


def wav(frames: bytes = b"\x00\x00" * 1600, *, rate=SAMPLE_RATE, channels=1, width=2) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(frames)
    return out.getvalue()


def test_samples_are_scaled_between_minus_one_and_one():
    frames = b"".join(v.to_bytes(2, "little", signed=True) for v in (0, 16384, -32768))
    assert read_wav(wav(frames)) == [0.0, 0.5, -1.0]


@pytest.mark.parametrize(
    "data",
    [b"", b"not audio", wav()[:20], wav(rate=44_100), wav(channels=2), wav(width=1)],
    ids=["empty", "text", "cut", "rate", "stereo", "8 bits"],
)
def test_other_formats_are_refused(data):
    with pytest.raises(InvalidAudioError):
        read_wav(data)


def seconds(*ranges):
    return [(int(a * SAMPLE_RATE), int(b * SAMPLE_RATE)) for a, b in ranges]


def test_short_pauses_stay_in_one_part():
    parts = group_parts(seconds((1, 3), (4, 6)), 10 * SAMPLE_RATE)
    assert parts == seconds((1 - PADDING_S, 6 + PADDING_S))


def test_long_speech_is_split_at_a_pause():
    parts = group_parts(seconds((0, 9), (10, 19), (20, 24)), 24 * SAMPLE_RATE)
    assert parts == seconds((0, 9 + PADDING_S), (10 - PADDING_S, 24))


def test_silence_has_no_part():
    assert group_parts([], SAMPLE_RATE) == []


def test_missing_model_is_reported_before_loading(tmp_path):
    with pytest.raises(SpeechUnavailableError, match="turbo-encoder"):
        asyncio.run(WhisperRecognizer(tmp_path, 1).transcribe([0.0], RequestLanguage.AUTO))


def test_setup_script_installs_the_files_the_api_needs():
    assert {*WHISPER_FILES, DETECTOR} == set(MODEL_FILES)
