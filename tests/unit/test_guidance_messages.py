"""Predefined texts of the guided mode and secure fallback."""

import pytest

from app.domain.emergencies.enums import FallbackReason
from app.domain.protocols.adaptation import SituationEvent
from app.guardrails.guidance import (
    CLARIFICATION_TEXTS,
    EVENT_LABELS,
    NOTICES,
    Notice,
    fallback_notice,
)

LANGUAGES = {"fr", "en", "ar", "darija"}


def test_every_text_exists_in_every_language():
    assert set(NOTICES) == set(Notice)
    assert set(EVENT_LABELS) == set(SituationEvent)
    for texts in (*NOTICES.values(), *EVENT_LABELS.values(), *CLARIFICATION_TEXTS.values()):
        assert set(texts) == LANGUAGES


@pytest.mark.parametrize("reason", list(FallbackReason))
def test_every_fallback_gives_the_moroccan_emergency_numbers(reason):
    for text in NOTICES[fallback_notice(reason)].values():
        assert "141" in text
        assert "15" in text
        assert "112" not in text


def test_each_cause_has_its_own_message():
    assert fallback_notice(FallbackReason.UNSUPPORTED_SITUATION) is Notice.STOPPED_UNSUPPORTED
    assert fallback_notice(FallbackReason.INFERENCE_TIMEOUT) is Notice.STOPPED_FAILURE
    assert fallback_notice(FallbackReason.INSUFFICIENT_INFORMATION) is Notice.STOPPED_UNCLEAR
