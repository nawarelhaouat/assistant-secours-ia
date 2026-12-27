"""Centralized exception handlers producing a predictable error structure.

Errors never contain stack traces, raw inputs or infrastructure details.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import (
    AudioTooLongError,
    InputRejectedError,
    InvalidAudioError,
    SessionNotFoundError,
    SpeechUnavailableError,
)
from app.core.http import UTF8JSONResponse as JSONResponse
from app.schemas.responses import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)

_MESSAGES = {
    "invalid_json": "The request body is not valid JSON.",
    "unsupported_language": (
        "Unsupported language. Allowed values: fr, en, ar, darija (and auto for the message)."
    ),
    "message_too_long": "The message is too long.",
    "unexpected_field": "The request contains unexpected fields.",
    "invalid_request": "The request does not match the expected schema.",
}


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _error(
    request: Request, status: int, code: str, message: str, details: list[ErrorDetail] | None = None
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details or []),
        request_id=_request_id(request),
    )
    return JSONResponse(status_code=status, content=body.model_dump(mode="json"))


_LANGUAGE_FIELDS = {("language",), ("response_language",)}


def _validation_code(errors: list[dict]) -> str:
    types = {e.get("type") for e in errors}
    fields = {tuple(e.get("loc", ()))[-1:] for e in errors}
    if "json_invalid" in types:
        return "invalid_json"
    if any(e.get("type") == "enum" and tuple(e.get("loc", ()))[-1:] in _LANGUAGE_FIELDS for e in errors):
        return "unsupported_language"
    if "string_too_long" in types and ("message",) in fields:
        return "message_too_long"
    if types == {"extra_forbidden"}:
        return "unexpected_field"
    return "invalid_request"


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = list(exc.errors())
    details = [
        ErrorDetail(
            field=".".join(str(p) for p in e.get("loc", ())[1:]) or "body",
            issue=str(e.get("type", "invalid")),
        )
        for e in errors
    ]
    code = _validation_code(errors)
    return _error(request, 422, code, _MESSAGES[code], details)


async def input_rejected_handler(request: Request, exc: InputRejectedError) -> JSONResponse:
    return _error(request, 422, exc.code, exc.message)


async def session_not_found_handler(request: Request, exc: SessionNotFoundError) -> JSONResponse:
    return _error(request, 404, "session_not_found", "The guidance session is unknown or has expired.")


async def invalid_audio_handler(request: Request, exc: InvalidAudioError) -> JSONResponse:
    return _error(request, 422, "invalid_audio", f"The recording can't be read: {exc}.")


async def audio_too_long_handler(request: Request, exc: AudioTooLongError) -> JSONResponse:
    return _error(request, 413, "audio_too_long", "The recording is too long.")


async def speech_unavailable_handler(request: Request, exc: SpeechUnavailableError) -> JSONResponse:
    logger.warning("speech_unavailable", extra={"reason": str(exc)})
    return _error(
        request, 503, "speech_unavailable", "Speech recognition is not installed (scripts/setup_speech.py)."
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(request, exc.status_code, f"http_{exc.status_code}", str(exc.detail))


async def unexpected_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled_exception", extra={"request_id": _request_id(request), "exc_type": type(exc).__name__}
    )
    return _error(request, 500, "internal_error", "An unexpected error occurred.")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(InputRejectedError, input_rejected_handler)  # type: ignore[arg-type]
    app.add_exception_handler(SessionNotFoundError, session_not_found_handler)  # type: ignore[arg-type]
    app.add_exception_handler(InvalidAudioError, invalid_audio_handler)  # type: ignore[arg-type]
    app.add_exception_handler(AudioTooLongError, audio_too_long_handler)  # type: ignore[arg-type]
    app.add_exception_handler(SpeechUnavailableError, speech_unavailable_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unexpected_exception_handler)
