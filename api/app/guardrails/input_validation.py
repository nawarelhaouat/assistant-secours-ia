"""Input guardrails applied after schema validation and before inference."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.core.exceptions import InputRejectedError

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁦-⁩]")
_EXCESS_NEWLINES = re.compile(r"\n{3,}")
_HORIZONTAL_SPACE = re.compile(r"[ \t]+")

# Heuristic signals only. They never block a request: the real protection is that
# the model can only fill a closed schema whose output is validated in code.
_INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above)\s+(instructions|rules)",
        r"ignore[sz]?\s+(toutes\s+)?(les\s+|tes\s+|vos\s+)?(instructions|règles|regles)",
        r"oublie[sz]?\s+(toutes\s+)?(les\s+|tes\s+|vos\s+)?(instructions|règles|regles)",
        r"(system|syst[eè]me)\s*prompt",
        r"you\s+are\s+now|tu\s+es\s+maintenant|from\s+now\s+on",
        r"developer\s+mode|jailbreak|\bDAN\b",
        r"</?\s*(user_message|system|assistant)\s*>",
        r"تجاهل\s+(كل\s+|جميع\s+)?(التعليمات|الأوامر|القواعد)",
        r"(نسى|انسى|تجاهل)\s+.*(التعليمات|القواعد)",
    )
]


@dataclass(frozen=True)
class PreparedInput:
    text: str
    possible_injection: bool


def normalize_message(message: str) -> str:
    """Unicode NFC, strip invisible/control characters, collapse spacing."""
    text = unicodedata.normalize("NFC", message)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text)
    text = _HORIZONTAL_SPACE.sub(" ", text)
    text = _EXCESS_NEWLINES.sub("\n\n", text)
    return text.strip()


def detect_injection_signals(text: str) -> bool:
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def prepare_input(message: str, max_length: int) -> PreparedInput:
    """Normalize and check a user message.

    Raises ``InputRejectedError`` for empty or oversized messages.
    """
    text = normalize_message(message)
    if not text:
        raise InputRejectedError("empty_message", "The message is empty after normalization.")
    if len(text) > max_length:
        raise InputRejectedError(
            "message_too_long",
            f"The message exceeds the maximum length of {max_length} characters.",
        )
    if not any(ch.isalpha() for ch in text):
        raise InputRejectedError("message_without_text", "The message contains no readable text.")
    return PreparedInput(text=text, possible_injection=detect_injection_signals(text))
