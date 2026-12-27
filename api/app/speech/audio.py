"""Reads the audio sent by the browser. Only one format is accepted, so nothing has to be converted."""

from __future__ import annotations

import io
import sys
import wave
from array import array

from app.core.exceptions import InvalidAudioError

SAMPLE_RATE = 16_000
BYTES_PER_SECOND = SAMPLE_RATE * 2
# Room for the WAV header and small metadata blocks.
HEADER_MARGIN = 4096


def read_wav(data: bytes) -> list[float]:
    """Samples between -1 and 1 of a WAV file: PCM 16 bits, mono, 16 kHz."""
    try:
        with wave.open(io.BytesIO(data)) as wav:
            audio_format = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate())
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError, RuntimeError) as exc:
        raise InvalidAudioError("not a readable WAV file") from exc
    if audio_format != (1, 2, SAMPLE_RATE):
        raise InvalidAudioError("expected PCM 16 bits, mono, 16 kHz")
    samples = array("h", frames[: len(frames) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return [s / 32768 for s in samples]
