"""Choice of the predefined clarification questions."""

import pytest

from app.domain.emergencies.enums import EmergencyType as E
from app.domain.emergencies.enums import FallbackReason
from app.domain.protocols.clarification import GENERAL, Ask, Start, Stop, decide_next
from app.domain.protocols.questions import CHOICE_LABELS, QUESTIONS
from app.nlp.replies import read_reply
from app.schemas.observations import Observations


def obs(consciousness="unknown", breathing="unknown", bleeding="unknown") -> Observations:
    return Observations(consciousness=consciousness, breathing=breathing, external_bleeding=bleeding)


def test_vague_message_asks_vital_signs_one_by_one_then_the_open_question():
    known, asked = {}, []
    expected = ["consciousness", "breathing", "external_bleeding", GENERAL]
    answers = {"consciousness": "conscious", "breathing": "normal", "bleeding": "absent"}
    for question in expected:
        assert decide_next(E.UNDETERMINED, [], obs(**known), asked=asked) == Ask(question)
        asked.append(question)
        name = question.removeprefix("external_")
        if name in answers:
            known[name] = answers[name]
    assert decide_next(E.UNDETERMINED, [], obs(**known), asked=asked) == Stop(
        FallbackReason.INSUFFICIENT_INFORMATION
    )


@pytest.mark.parametrize(
    ("category", "observations", "expected"),
    [
        # An unresponsive person: no more question, the first step checks the breathing.
        (E.UNDETERMINED, obs("unconscious"), Start(E.UNCONSCIOUSNESS)),
        (E.UNCONSCIOUSNESS, obs("unconscious"), Start(E.UNCONSCIOUSNESS)),
        (E.CARDIAC_ARREST, obs("unconscious"), Start(E.UNCONSCIOUSNESS)),
        # Abnormal breathing is treated like no breathing.
        (E.UNCONSCIOUSNESS, obs("unconscious", "abnormal"), Start(E.CARDIAC_ARREST)),
        (E.CARDIAC_ARREST, obs("unconscious", "absent"), Start(E.CARDIAC_ARREST)),
        (E.OUT_OF_SCOPE, obs("unconscious"), Start(E.UNCONSCIOUSNESS)),
        (E.OUT_OF_SCOPE, obs(breathing="absent"), Ask("consciousness")),
        # Only what changes the next step is asked.
        (E.CHOKING, obs(), Ask("consciousness")),
        (E.CHOKING, obs("conscious"), Start(E.CHOKING)),
        (E.EXTERNAL_BLEEDING, obs(bleeding="present"), Ask("consciousness")),
        (E.BURN, obs("conscious"), Start(E.BURN)),
        (E.UNDETERMINED, obs("conscious", "normal", "present"), Start(E.EXTERNAL_BLEEDING)),
        (E.OUT_OF_SCOPE, obs(), Stop(FallbackReason.UNSUPPORTED_SITUATION)),
    ],
)
def test_decision(category, observations, expected):
    assert decide_next(category, [], observations, asked=[]) == expected


def test_i_dont_know_is_not_asked_again():
    assert decide_next(E.BURN, [], obs(), asked=["consciousness"]) == Start(E.BURN)


def test_answers_eliminate_candidates():
    pair = [E.SUSPECTED_STROKE, E.UNCONSCIOUSNESS]
    assert decide_next(E.UNDETERMINED, pair, obs("conscious"), asked=[]) == Start(E.SUSPECTED_STROKE)


def test_two_remaining_candidates_are_never_decided_at_random():
    known = obs("conscious", "normal", "absent")
    assert decide_next(E.UNDETERMINED, [E.BURN, E.SUSPECTED_STROKE], known, asked=[]) == Ask(GENERAL)


def test_contradiction_is_confirmed_before_any_protocol():
    contradictory = obs("unconscious", "normal")
    first = decide_next(E.CARDIAC_ARREST, [], contradictory, asked=[], contradictory=True)
    second = decide_next(E.CARDIAC_ARREST, [], contradictory, asked=["consciousness"], contradictory=True)
    assert (first, second) == (Ask("consciousness"), Ask("breathing"))


@pytest.mark.parametrize(
    ("text", "choice"),
    [
        ("Oui !", "yes"),
        ("iyeh", "yes"),
        ("آه", "yes"),
        ("لا", "no"),
        ("la", "no"),
        ("ما عرفتش", "unknown"),
        ("oui mais il ne respire plus", None),
        ("ok", None),  # "done" is not offered here
    ],
)
def test_short_replies(text, choice):
    assert read_reply(text, {c: CHOICE_LABELS[c] for c in ("yes", "no", "unknown")}) == choice


def test_reply_can_repeat_the_label_of_a_choice():
    assert read_reply("du nez", QUESTIONS["bleeding_site"].choices) == "nose"
