"""Guidance sessions, kept in the memory of the API process.

MVP decision: no database until user accounts exist. A session disappears after
``ttl_s`` without activity, when the API restarts, or when ``max_sessions``
more recent ones exist. To persist sessions later, replace ``InMemorySaver`` by
another LangGraph checkpointer; the workflow does not change.

The API runs a single Uvicorn worker: with several, each would have its own sessions.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from langgraph.checkpoint.memory import InMemorySaver

from app.core.exceptions import SessionNotFoundError


@dataclass
class _Session:
    last_used: float
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    users: int = 0  # requests running or waiting on this session


class SessionStore:
    def __init__(self, ttl_s: float, max_sessions: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.checkpointer = InMemorySaver()
        self._ttl_s = ttl_s
        self._max_sessions = max_sessions
        self._clock = clock
        self._sessions: OrderedDict[str, _Session] = OrderedDict()  # least recently used first

    def __len__(self) -> int:
        return len(self._sessions)

    def create(self) -> str:
        self._purge(room_for=1)
        session_id = uuid.uuid4().hex
        self._sessions[session_id] = _Session(last_used=self._clock())
        return session_id

    @asynccontextmanager
    async def use(self, session_id: str) -> AsyncIterator[None]:
        """Reserve a session for one turn: two requests never run on it at the same time."""
        self._purge()
        session = self._sessions.get(session_id)
        if session is None:
            raise SessionNotFoundError(session_id)
        session.users += 1
        try:
            async with session.lock:
                yield
        finally:
            session.users -= 1
            session.last_used = self._clock()
            self._sessions.move_to_end(session_id)

    def delete(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
        self.checkpointer.delete_thread(session_id)

    def _purge(self, room_for: int = 0) -> None:
        limit = self._clock() - self._ttl_s
        excess = len(self._sessions) + room_for - self._max_sessions
        for session_id, session in list(self._sessions.items()):
            if session.users:
                continue
            if session.last_used < limit or excess > 0:
                self.delete(session_id)
                excess -= 1
