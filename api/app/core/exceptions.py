"""Application exception hierarchy.

Inference and output errors are converted into predefined fallback responses by
the classification service. Only unexpected errors reach the generic handler.
"""

from __future__ import annotations


class AppError(Exception):
    """Base class for controlled application errors."""


class InputRejectedError(AppError):
    """The request passed schema validation but was rejected by input guardrails."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SessionNotFoundError(AppError):
    """The guidance session is unknown or has expired."""


class InferenceError(AppError):
    """Base class for inference transport failures."""


class InferenceUnavailableError(InferenceError):
    """The inference engine cannot be reached or the model is not available."""

    def __init__(self, message: str = "", retry_after_s: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s  # when the engine says how long to wait


class InferenceTimeoutError(InferenceError):
    """The inference engine did not answer within the configured timeout."""


class InferenceResponseError(InferenceError):
    """The inference engine answered with an HTTP error or an unusable envelope."""


class InvalidModelOutputError(AppError):
    """The model answered, but its content violates the expected structure."""


class InvalidAudioError(AppError):
    """The recording is not in the expected audio format."""


class AudioTooLongError(AppError):
    """The recording is longer than the configured limit."""


class SpeechUnavailableError(AppError):
    """The speech recognition model is not installed or cannot be loaded."""


class VectorStoreError(AppError):
    """The vector database is unreachable or rejected a request."""
