"""What the user reads, compared with the quotes it was written from."""

import re

import pytest

from app.domain.emergencies.enums import ResponseLanguage
from app.domain.protocols.library import get_library

STEPS = [(f"{p.category.value}/{s.id}", s) for p in get_library() for s in p.steps if s.instructions]
CALL = {"fr": "141 ou le 15", "en": "141 or 15", "ar": "141 أو 15", "darija": "141 ولا 15"}


def numbers(lines) -> set[str]:
    text = " ".join(lines)
    for call in CALL.values():
        text = text.replace(call, "")
    # Arabic has words, not digits, for two and three.
    return set(re.findall(r"\d+", text)) - {"2", "3"}


@pytest.mark.parametrize(("name", "step"), STEPS, ids=[n for n, _ in STEPS])
def test_every_language_has_the_same_lines(name, step):
    for text in [step.text, *(t.text for t in step.techniques)]:
        assert set(text) == set(ResponseLanguage)
        assert len({len(lines) for lines in text.values()}) == 1
        assert len({tuple(line.startswith("- ") for line in lines) for lines in text.values()}) == 1


@pytest.mark.parametrize(("name", "step"), STEPS, ids=[n for n, _ in STEPS])
def test_numbers_are_those_of_the_source_in_every_language(name, step):
    source = numbers([*step.instructions, *(q for t in step.techniques for q in t.instructions)])
    shown = {
        lang: numbers([*step.text[lang], *(line for t in step.techniques for line in t.text[lang])])
        for lang in ResponseLanguage
    }
    assert set(map(frozenset, shown.values())) == {frozenset(source)}


@pytest.mark.parametrize(("name", "step"), STEPS, ids=[n for n, _ in STEPS])
def test_the_emergency_numbers_are_given_when_the_source_asks_to_call(name, step):
    asks = re.search(
        r"alerter (de nouveau )?les secours|prévenir les secours|avis médical :", " ".join(step.instructions)
    )
    for lang, lines in step.text.items():
        assert (CALL[lang] in " ".join(lines)) == bool(asks), lang


def test_the_texts_never_give_the_numbers_of_france():
    for _, step in STEPS:
        for lines in step.text.values():
            assert not re.search(r"\b(112|18|114|911)\b", " ".join(lines))
