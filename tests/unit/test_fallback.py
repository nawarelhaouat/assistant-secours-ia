import pytest

from app.domain.emergencies.enums import (
    ClassificationStatus,
    DetectedLanguage,
    EmergencyType,
    FallbackReason,
)
from app.domain.emergencies.rules import decide
from app.guardrails import fallback
from app.schemas.observations import Observations


@pytest.mark.parametrize(
    "reason",
    [
        FallbackReason.INFERENCE_TIMEOUT,
        FallbackReason.INFERENCE_UNAVAILABLE,
        FallbackReason.INVALID_MODEL_OUTPUT,
    ],
)
def test_technical_failure_invents_nothing(reason):
    outcome = fallback.technical_failure_outcome(reason, DetectedLanguage.FR, "v")
    assert outcome.status is ClassificationStatus.TECHNICAL_FAILURE
    assert outcome.emergency_type is EmergencyType.UNDETERMINED
    assert outcome.observations == Observations()
    assert outcome.candidate_types == ()
    assert outcome.fallback_reason is reason
    assert outcome.user_message == fallback.USER_MESSAGES[ClassificationStatus.TECHNICAL_FAILURE]["fr"]


def test_technical_failure_rejects_non_technical_reason():
    with pytest.raises(ValueError):
        fallback.technical_failure_outcome(FallbackReason.AMBIGUOUS_SITUATION, DetectedLanguage.FR, "v")


@pytest.mark.parametrize(
    ("language", "key"),
    [
        (DetectedLanguage.FR, "fr"),
        (DetectedLanguage.EN, "en"),
        (DetectedLanguage.AR, "ar"),
        (DetectedLanguage.DARIJA, "darija"),
        (DetectedLanguage.MIXED, "fr"),
        (DetectedLanguage.UNKNOWN, "fr"),
    ],
)
def test_content_language(language, key):
    assert fallback.content_language(language) == key


def test_clarification_questions_are_predefined_and_localized():
    decision = decide(EmergencyType.UNDETERMINED, [], Observations())
    questions = fallback.clarification_questions(decision, "darija")
    assert questions[0] == fallback.GENERAL_QUESTION["darija"]
    assert len(questions) == 4  # general + consciousness, breathing, bleeding


def test_no_questions_when_classified():
    from app.domain.emergencies.enums import Breathing, Consciousness

    obs = Observations(consciousness=Consciousness.UNCONSCIOUS, breathing=Breathing.NORMAL)
    decision = decide(EmergencyType.UNCONSCIOUSNESS, [], obs)
    assert fallback.clarification_questions(decision, "fr") == ()


def test_all_content_exists_for_every_language():
    for messages in fallback.USER_MESSAGES.values():
        assert set(messages) == {"fr", "en", "ar", "darija"}
    for questions in fallback.FIELD_QUESTIONS.values():
        assert set(questions) == {"fr", "en", "ar", "darija"}
    assert set(fallback.USER_MESSAGES) == set(ClassificationStatus)


def test_user_messages_use_moroccan_emergency_numbers():
    from app.guardrails.fallback import USER_MESSAGES

    for by_lang in USER_MESSAGES.values():
        for text in by_lang.values():
            assert "141" in text and "15" in text
            assert "112" not in text
