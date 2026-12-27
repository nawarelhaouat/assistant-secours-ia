"""Structured protocols: complete, consistent and quoted from their sources."""

import sys
from pathlib import Path

import pytest

from app.domain.emergencies.enums import SUPPORTED_EMERGENCIES
from app.domain.protocols.library import ProtocolLibrary, get_library
from app.domain.protocols.models import StructuredProtocol
from app.domain.protocols.questions import QUESTIONS

LANGUAGES = {"fr", "en", "ar", "darija"}


def _protocol(**step) -> StructuredProtocol:
    return StructuredProtocol.model_validate(
        {
            "category": "burn",
            "source_id": "s",
            "source_title": "s",
            "section_code": "x",
            "section_title": "x",
            "page_start": 1,
            "page_end": 1,
            "entry": "a",
            "steps": [{"id": "a", "title": dict.fromkeys(LANGUAGES, "t"), "instructions": ["i"], **step}],
        }
    )


def test_every_supported_emergency_has_a_protocol():
    assert {p.category for p in get_library()} == SUPPORTED_EMERGENCIES


def test_every_step_is_reachable():
    library = get_library()
    seen: set[tuple[str, str]] = set()
    todo = [(p.category.value, p.entry) for p in library]
    while todo:
        protocol, step_id = todo.pop()
        if (protocol, step_id) in seen:
            continue
        seen.add((protocol, step_id))
        step = library.step(protocol, step_id)
        targets = [*step.next.values(), *([step.if_unconscious] if step.if_unconscious else [])]
        todo.extend(library.resolve(t, protocol) for t in targets)
    assert seen == {(p.category.value, s.id) for p in library for s in p.steps}


def test_doubt_about_breathing_is_treated_as_cardiac_arrest():
    step = get_library().step("unconsciousness", "check_breathing")
    assert step.next["unknown"] == step.next["no"] == "cardiac_arrest/helper"
    assert step.rule_sources[0].source_id == "erc-bls-fr-2025"


def test_questions_exist_in_every_language():
    for question in QUESTIONS.values():
        assert set(question.text) == LANGUAGES
        assert all(set(label) == LANGUAGES for label in question.choices.values())


@pytest.mark.parametrize(
    ("step", "error"),
    [
        ({"next": {"done": "missing"}}, "unknown target"),
        ({"question": "nope"}, "unknown question"),
        ({"question": "airway_cleared", "next": {"yes": "a"}}, "choices"),
    ],
)
def test_broken_protocols_are_refused(step, error):
    with pytest.raises(ValueError, match=error):
        ProtocolLibrary([_protocol(**step)])


def test_every_instruction_is_quoted_from_the_pdf():
    pytest.importorskip("pypdf")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import check_protocol_steps as checker

    checked, errors = checker.find_errors()
    assert errors == []
    assert checked > 200
    # The comparison does reject a changed instruction.
    altered = checker.normalise("adulte : 15 compressions thoraciques / 2 insufflations")
    assert altered not in checker.pages_text("psc-rtn-2026", 26, 28)
