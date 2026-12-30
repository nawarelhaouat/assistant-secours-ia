"""Turns passages of the reference documents into lines that a side question may use.

Only for questions that the validated texts of the step do not cover. The passages
are raw text of the PDF: footnote marks are removed, and so is every line about a
gesture or a medicine that the current step does not open.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from app.domain.protocols.knowledge import Line, Topic
from app.guardrails.reply_validation import concepts_in, forbidden_in
from app.retrieval.retriever import Passage

# Decided by the rules only: a question must not teach them before their step.
_GATED = frozenset({"tourniquet", "defibrillator", "blow", "push", "slap", "turn", "medicine"})
_FOREIGN_NUMBER = re.compile(r"(?<!\d)(?:15|18|112|114|911)(?!\d)")  # emergency numbers of France
_RESUSCITATION = re.compile(
    r"\b(?:compressions? (?:thoraciques?|abdominales?)|massage|RCP|r[ée]animation)\b", re.I
)
# The sources give odds of survival: a bystander never gets them as an answer.
_OUTCOME = re.compile(r"\b(?:mort|d[ée]c[èe]s|surviv?\w*|s[ée]quelles?)\b", re.IGNORECASE)
_FOOTNOTE = re.compile(r"(?<=[a-zéèêàç])\d{1,2}(?=[\s,;:.)]|$)")
_MARK = re.compile(r"^(?:[•o§▪–-]|\d+\.?)\s+")
_MIN_CHARS, _MAX_CHARS = 25, 400
_MAX_LINES = 14


def _join(text: str) -> list[str]:
    """Lines of the passage, without its header, with the wrapped ones put back together."""
    joined: list[str] = []
    for raw in text.split("\n")[1:]:
        line = raw.strip()
        starts = _MARK.match(line) or line[:1].isupper() or not joined
        if starts or joined[-1].endswith((".", ";", ":")):
            joined.append(line)
        else:
            joined[-1] += f" {line}"
    return [_FOOTNOTE.sub("", _MARK.sub("", line)).strip() for line in joined]


def side_topics(passages: Sequence[Passage], open_topics: Sequence[Topic]) -> list[Topic]:
    """Usable lines of ``passages``, best first."""
    allowed = {c for t in open_topics for line in t.lines for c in concepts_in(line.text)}
    topics: list[Topic] = []
    left, seen = _MAX_LINES, set[str]()
    for passage in passages:
        lines = [
            line
            for line in _join(passage.text)
            if _MIN_CHARS <= len(line) <= _MAX_CHARS and line not in seen and _usable(line, allowed)
        ][:left]
        if not lines:
            continue
        seen.update(lines)
        left -= len(lines)
        topics.append(
            Topic(
                title=passage.section_title or passage.source_title,
                lines=tuple(Line(line) for line in lines),
                source_title=passage.source_title,
                section_code=passage.section_code or "",
                section_title=passage.section_title or "",
                page_start=passage.page_start,
                page_end=passage.page_end,
                quotes=tuple(lines),
            )
        )
        if left <= 0:
            break
    return topics


def _usable(line: str, allowed: Collection[str]) -> bool:
    if _RESUSCITATION.search(line) and "blow" not in allowed:
        return False
    if forbidden_in(line) or _FOREIGN_NUMBER.search(line) or _OUTCOME.search(line):
        return False
    return not (concepts_in(line) & _GATED) - set(allowed)
