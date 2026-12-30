"""Validated texts that may answer a question asked at a given step (no I/O, no LLM).

A topic is a step or one of its techniques: the words of ``texts/*.yaml``, with the
quotes they were written from. The step on screen decides which topics are open, so
the LLM can never explain a gesture that the rules have not chosen.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.emergencies.enums import ResponseLanguage
from app.domain.protocols.library import ProtocolLibrary
from app.domain.protocols.models import Step

ADULT, CHILD, INFANT = "adult", "child", "infant"
# "Adulte ou enfant : ..." only concerns these victims.
_LABEL = re.compile(r"^(?P<label>[^:.،]{3,40}?) ?: ?")
_OR = re.compile(r" (?:ou|or|أو|ولا) ")
_AGES = {
    ADULT: re.compile(r"\b(?:adulte|adult)\b|البالغ|بالغ|الكبير", re.IGNORECASE),
    CHILD: re.compile(r"\b(?:enfant|child)\b|الطفل|طفل|الدري|دري", re.IGNORECASE),
    INFANT: re.compile(r"\b(?:b[ée]b[ée]|baby|infant)\b|الرضيع|رضيع|التربية|تربية|البيبي", re.IGNORECASE),
}


@dataclass(frozen=True)
class Line:
    text: str
    ages: frozenset[str] = frozenset()  # empty: for everybody


@dataclass(frozen=True)
class Topic:
    """One validated text, or one passage of a reference document."""

    title: str
    lines: tuple[Line, ...]
    source_title: str
    section_code: str
    section_title: str
    page_start: int
    page_end: int
    quotes: tuple[str, ...]  # exact words of the source, in French
    # The lines are the successive moves of one gesture: they are never shown apart.
    procedure: bool = False


def ages_of(line: str) -> frozenset[str]:
    label = _LABEL.match(line)
    if label is None:
        return frozenset()
    return ages_in(label["label"])


def ages_in(text: str) -> frozenset[str]:
    return frozenset(age for age, words in _AGES.items() if words.search(text))


def for_age(texts: Sequence[str], age: str | None) -> tuple[list[str], bool]:
    """Lines to show for this age, and whether any depends on it. ``None``: all of them.

    "Baby: lay them..." becomes "Lay them..." when no other age is left.
    """
    lines = _lines(texts)
    if age is None or not any(line.ages for line in lines):
        return list(texts), False
    kept = [line for line in lines if not line.ages or age in line.ages]
    alone = sum(1 for line in kept if line.ages) == 1
    return [_relabel(line, age, alone=alone) if line.ages else line.text for line in kept], True


def _relabel(line: Line, age: str, *, alone: bool) -> str:
    label = _LABEL.match(line.text)
    assert label is not None  # noqa: S101 - the ages were read in it
    rest = line.text[label.end() :]
    if alone:
        return rest[:1].upper() + rest[1:]
    mine = next((part for part in _OR.split(label["label"]) if age in ages_in(part)), label["label"])
    return mine[:1].upper() + mine[1:] + line.text[label.end("label") :]


def _lines(texts: Sequence[str]) -> tuple[Line, ...]:
    return tuple(Line(t, ages_of(t)) for t in texts)


def topics_for(
    library: ProtocolLibrary, protocol: str, step_id: str, lang: ResponseLanguage, *, to_victim: bool = False
) -> list[Topic]:
    """Topics open at this step: its own text first, then what it may explain."""
    targets = [(protocol, step_id)]
    targets += [library.resolve(t, protocol) for t in library.step(protocol, step_id).explains]
    return [
        topic
        for name, step in targets
        for topic in _topics(library, name, library.step(name, step), lang, to_victim)
    ]


def _topics(
    library: ProtocolLibrary, protocol: str, step: Step, lang: ResponseLanguage, to_victim: bool
) -> list[Topic]:
    fiche = library.get(protocol)
    if fiche is None or not step.text:
        return []
    topics = [
        Topic(
            title=step.title[lang],
            lines=_lines(step.words(to_victim=to_victim)[lang]),
            source_title=fiche.source_title,
            section_code=fiche.section_code,
            section_title=fiche.section_title,
            page_start=fiche.page_start,
            page_end=fiche.page_end,
            quotes=step.instructions,
        )
    ]
    topics += [
        Topic(
            title=t.words(to_victim=to_victim)[0][lang],
            lines=_lines(t.words(to_victim=to_victim)[1][lang]),
            source_title=fiche.source_title,
            section_code=t.section_code,
            section_title=t.section_title,
            page_start=t.page_start,
            page_end=t.page_end,
            quotes=t.instructions,
            procedure=True,
        )
        for t in step.techniques
    ]
    return topics


def answer_lines(topic: Topic, chosen: Sequence[int], age: str | None) -> tuple[Line, ...]:
    """Validated lines to show for a question about ``topic``.

    ``chosen``: those that the LLM pointed at. A gesture is always shown whole, and when the
    age is not sure, "Adult: ..." never comes without "Child: ..." and "Baby: ...".
    """
    lines = topic.lines
    if chosen and not topic.procedure:
        picked = {i for i in chosen if 0 <= i < len(lines)}
        if any(lines[i].ages for i in picked):
            picked |= {i for i, line in enumerate(lines) if line.ages}
        lines = tuple(line for i, line in enumerate(lines) if i in picked)
    if age is None:
        return lines
    return tuple(line for line in lines if not line.ages or age in line.ages)
