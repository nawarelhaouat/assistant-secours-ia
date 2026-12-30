"""Groq first, the local model when Groq does not answer.

After a failure Groq is left alone for a while: as long as it asks when its limit is
reached, one minute otherwise. Messages go straight to the local model meanwhile, then
Groq is tried again. Nothing has to be changed or restarted.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from typing import Any

from app.core.exceptions import InferenceError, InferenceResponseError, InferenceUnavailableError
from app.inference.base import ChatMessage, InferenceClient, InferenceHealth, InferenceResult

logger = logging.getLogger(__name__)

_DEFAULT_PAUSE_S = 60.0
_MAX_PAUSE_S = 3600.0  # tried again at least every hour


class OnlineClient:
    """The online engine, not called again while it is known to refuse."""

    def __init__(self, engine: InferenceClient, clock: Callable[[], float] = time.monotonic) -> None:
        self._engine = engine
        self._clock = clock
        self._paused_until = float("-inf")
        self.model_name = engine.model_name

    @property
    def available(self) -> bool:
        return self._clock() >= self._paused_until

    async def generate_structured(
        self, messages: Sequence[ChatMessage], json_schema: dict[str, Any]
    ) -> InferenceResult:
        if not self.available:
            raise InferenceUnavailableError("online engine paused after a failure")
        try:
            return await self._engine.generate_structured(messages, json_schema)
        except InferenceResponseError:
            raise  # this request was refused, the next one may be accepted
        except InferenceError as exc:
            asked = getattr(exc, "retry_after_s", None)
            pause = min(asked if asked is not None else _DEFAULT_PAUSE_S, _MAX_PAUSE_S)
            self._paused_until = self._clock() + pause
            logger.warning("online_engine_paused", extra={"cause": str(exc), "retry_after_s": round(pause)})
            raise

    async def check_health(self) -> InferenceHealth:
        return await self._engine.check_health()


class FallbackClient:
    """Implements ``InferenceClient`` with an online engine and a local one behind it."""

    def __init__(self, online: OnlineClient, local: InferenceClient) -> None:
        self.online = online
        self._local = local

    @property
    def model_name(self) -> str:
        return self.online.model_name if self.online.available else self._local.model_name

    async def generate_structured(
        self, messages: Sequence[ChatMessage], json_schema: dict[str, Any]
    ) -> InferenceResult:
        if self.online.available:
            try:
                return await self.online.generate_structured(messages, json_schema)
            except InferenceError as exc:
                logger.warning("local_engine_used", extra={"cause": str(exc)})
        return await self._local.generate_structured(messages, json_schema)

    async def check_health(self) -> InferenceHealth:
        """Ready as soon as one of the two can answer."""
        local = await self._local.check_health()
        if local.reachable and local.model_available:
            return local
        online = await self.online.check_health()
        return online if self.online.available and online.reachable else local
