"""Dictation endpoint: a short recording in, its text out (transport layer only)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.config import Settings
from app.core.exceptions import AudioTooLongError
from app.dependencies import get_settings_dep, get_speech_recognizer
from app.domain.emergencies.enums import RequestLanguage
from app.schemas.responses import ErrorResponse, TranscriptionResponse
from app.speech.audio import BYTES_PER_SECOND, HEADER_MARGIN, read_wav
from app.speech.recognizer import SpeechRecognizer

router = APIRouter(prefix="/api", tags=["speech"])


async def _read_body(request: Request, limit: int) -> bytes:
    """Stops reading as soon as the limit is passed, whatever Content-Length says."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise AudioTooLongError
    return bytes(body)


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    responses={
        413: {"model": ErrorResponse, "description": "Recording too long"},
        422: {"model": ErrorResponse, "description": "Not a WAV file (PCM 16 bits, mono, 16 kHz)"},
        503: {"model": ErrorResponse, "description": "Speech model not installed"},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
    summary="Turn a short recording into text",
    description=(
        "Runs Whisper on this machine: the recording is neither stored nor sent anywhere. "
        "The text is a proposal: the user checks it before sending it to /api/guide."
    ),
)
async def transcribe(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    recognizer: Annotated[SpeechRecognizer, Depends(get_speech_recognizer)],
    language: Annotated[RequestLanguage, Query(description="Language spoken.")] = RequestLanguage.AUTO,
) -> TranscriptionResponse:
    data = await _read_body(request, settings.max_audio_seconds * BYTES_PER_SECOND + HEADER_MARGIN)
    transcript = await recognizer.transcribe(read_wav(data), language)
    return TranscriptionResponse(text=transcript.text, language=transcript.language)
