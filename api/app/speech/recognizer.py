"""Speech to text with Whisper, run locally by sherpa-onnx. The audio never leaves the machine.

1. A voice detector (Silero) finds where someone speaks. Without it, Whisper invents
   words when the recording is silent.
2. Whisper transcribes each part. It has no Darija: Darija is transcribed as Arabic.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.core.exceptions import SpeechUnavailableError
from app.domain.emergencies.enums import RequestLanguage
from app.speech.audio import SAMPLE_RATE

logger = logging.getLogger(__name__)

ENCODER = "turbo-encoder.int8.onnx"
DECODER = "turbo-decoder.int8.onnx"
TOKENS = "turbo-tokens.txt"
VOICE_DETECTOR = "silero_vad.onnx"
MODEL_FILES = (ENCODER, DECODER, TOKENS, VOICE_DETECTOR)

# Whisper reads at most 30 s at a time, and is more likely to skip words in long parts.
MAX_SPEECH_S = 25  # one stretch of speech without a pause
MAX_PART_S = 15  # several stretches joined
# Kept around each part so that the first and last sounds are not cut.
PADDING_S = 0.2
_WINDOW = 512
# The default of the library (6) can cut fast speech in Arabic, which needs more tokens per word.
_TOKENS_PER_SECOND = "20"

_WHISPER_LANGUAGES = {
    RequestLanguage.FR: "fr",
    RequestLanguage.EN: "en",
    RequestLanguage.AR: "ar",
    RequestLanguage.DARIJA: "ar",
}


@dataclass(frozen=True)
class Transcript:
    text: str  # empty when nobody speaks
    language: str | None  # code of Whisper: fr, en or ar


class SpeechRecognizer(Protocol):
    async def transcribe(self, samples: list[float], language: RequestLanguage) -> Transcript:
        """Raises ``SpeechUnavailableError`` when the model is not installed or cannot be loaded."""
        ...


def group_parts(spoken: Sequence[tuple[int, int]], total: int) -> list[tuple[int, int]]:
    """Join the spoken ranges into parts of a few sentences: they are understood better
    than isolated pieces."""
    longest = MAX_PART_S * SAMPLE_RATE
    padding = int(PADDING_S * SAMPLE_RATE)
    parts: list[tuple[int, int]] = []
    for start, end in spoken:
        if parts and end - parts[-1][0] <= longest:
            parts[-1] = (parts[-1][0], end)
        else:
            parts.append((start, end))
    return [(max(0, start - padding), min(total, end + padding)) for start, end in parts]


class WhisperRecognizer:
    """Loads the model at the first recording, then keeps it in memory (about 1.6 GB)."""

    def __init__(self, model_dir: Path, num_threads: int) -> None:
        self._dir = model_dir
        self._threads = num_threads
        self._model: Any = None
        # One recording at a time: they would only slow each other down.
        self._lock = asyncio.Lock()

    async def transcribe(self, samples: list[float], language: RequestLanguage) -> Transcript:
        async with self._lock:
            return await asyncio.to_thread(self._run, samples, language)

    def _run(self, samples: list[float], language: RequestLanguage) -> Transcript:
        started = time.perf_counter()
        model = self._load()
        texts: list[str] = []
        detected: str | None = None
        for start, end in group_parts(self._spoken_ranges(samples), len(samples)):
            stream = model.create_stream()
            if language in _WHISPER_LANGUAGES:
                stream.set_option("language", _WHISPER_LANGUAGES[language])
            else:
                stream.set_option("language_candidates", "fr,en,ar")
            stream.set_option("max_tokens_per_second", _TOKENS_PER_SECOND)
            stream.accept_waveform(SAMPLE_RATE, samples[start:end])
            model.decode_stream(stream)
            if text := stream.result.text.strip():
                texts.append(text)
                detected = detected or stream.result.lang or None
        # The words themselves are never logged.
        logger.info(
            "speech_transcribed",
            extra={
                "audio_s": round(len(samples) / SAMPLE_RATE, 1),
                "latency_ms": round((time.perf_counter() - started) * 1000),
            },
        )
        return Transcript(" ".join(texts), detected)

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        missing = [name for name in MODEL_FILES if not (self._dir / name).is_file()]
        if missing:
            # Checked first: the library stops the whole process when a file is missing.
            raise SpeechUnavailableError(f"missing model files: {', '.join(missing)}")
        try:
            import sherpa_onnx

            self._model = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=str(self._dir / ENCODER),
                decoder=str(self._dir / DECODER),
                tokens=str(self._dir / TOKENS),
                language="",
                num_threads=self._threads,
            )
        except (ImportError, RuntimeError, ValueError) as exc:
            raise SpeechUnavailableError("the speech model cannot be loaded") from exc
        return self._model

    def _spoken_ranges(self, samples: list[float]) -> list[tuple[int, int]]:
        import sherpa_onnx

        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(self._dir / VOICE_DETECTOR)
        config.silero_vad.max_speech_duration = MAX_SPEECH_S
        config.sample_rate = SAMPLE_RATE
        detector = sherpa_onnx.VoiceActivityDetector(
            config, buffer_size_in_seconds=len(samples) / SAMPLE_RATE + 1
        )
        ranges: list[tuple[int, int]] = []
        for i in range(0, len(samples), _WINDOW):
            detector.accept_waveform(samples[i : i + _WINDOW])
        detector.flush()
        while not detector.empty():
            ranges.append((detector.front.start, detector.front.start + len(detector.front.samples)))
            detector.pop()
        return ranges
