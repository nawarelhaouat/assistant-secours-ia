"""Rules for what a message changes besides the state of the person (no I/O, no LLM).

``domain/protocols/adaptation.py`` decides what a vital change does. Here: what the
known facts (age, help on site, phone...) settle, and which predefined message answers
a question, a fear or a missing resource. None of these messages moves the guidance.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping

from app.domain.conversation import (
    AVAILABLE,
    CALLED,
    UNAVAILABLE,
    Fact,
    FactName,
    Facts,
    FactSource,
    FactStatus,
    Intent,
    fact,
    settled,
)
from app.domain.emergencies.enums import EmergencyType
from app.domain.protocols.models import DONE
from app.domain.protocols.questions import NO, YES
from app.guardrails.guidance import Notice, Reminder

# "Done" there means that the emergency services were called.
CALL_STEPS = frozenset(
    {"cardiac_arrest/alert_with_helper", "cardiac_arrest/alert_alone", "suspected_stroke/call"}
)
_CHOKING = EmergencyType.CHOKING.value
# Technique on screen -> answer to "who is choking?" that led to it.
_COMPRESSIONS = {
    f"{_CHOKING}/abdominal_compressions": "adult_or_child",
    f"{_CHOKING}/chest_compressions": "cannot_encircle",
    f"{_CHOKING}/infant_compressions": "infant",
}


def facts_from_answer(step: str | None, question: str | None, choice: str, *, tapped: bool) -> Facts:
    """What an answer to a protocol question says about the victim and the place."""
    status = FactStatus.CONFIRMED if tapped else FactStatus.REPORTED
    source = FactSource.TAP if tapped else FactSource.WORDS
    if question == "helper_present" and choice in {YES, NO}:
        return {FactName.HELPER.value: fact(AVAILABLE if choice == YES else UNAVAILABLE, status, source)}
    if question == "victim_age":
        return {FactName.AGE_GROUP.value: fact(choice, status, source)}
    if question == "compression_type" and choice == "infant":
        return {FactName.AGE_GROUP.value: fact("infant", status, source)}
    if choice == DONE and step in CALL_STEPS:
        return {FactName.EMERGENCY_CALL.value: fact(CALLED, status, source)}
    return {}


def known_age(facts: Mapping[str, Fact]) -> str | None:
    """Age group sure enough to leave out what concerns the others.

    "My father" is an adult although nobody said so. "My son" may be a baby: still unknown.
    """
    item = facts.get(FactName.AGE_GROUP.value)
    if item and item["value"] == "adult" and item["source"] != FactSource.LLM:
        return "adult"
    return settled(facts, FactName.AGE_GROUP)


def answer_from_facts(question: str, facts: Mapping[str, Fact]) -> str | None:
    """Answer to a protocol question that the known facts already settle."""
    if question == "helper_present":
        helper = settled(facts, FactName.HELPER)
        return None if helper is None else YES if helper == AVAILABLE else NO
    if question == "victim_age":
        return known_age(facts)
    if question == "compression_type":
        age = settled(facts, FactName.AGE_GROUP)
        if age == "infant":
            return "infant"
        if settled(facts, FactName.PREGNANT) == "yes":
            return "cannot_encircle"
        # An adult may be pregnant or obese: the question is still asked.
        return "adult_or_child" if age == "child" else None
    return None


def rules_out(question: str, answer: str | None, facts: Mapping[str, Fact]) -> bool:
    """Do the facts contradict an answer found in older messages ("no, he is an adult")?"""
    age = settled(facts, FactName.AGE_GROUP)
    return question == "compression_type" and answer == "infant" and age in {"child", "adult"}


def correct_answers(answers: Mapping[str, str], facts: Mapping[str, Fact]) -> dict[str, str]:
    """Answers given earlier, once a new fact has corrected them."""
    corrected = dict(answers)
    for question in ("victim_age", "compression_type", "helper_present"):
        known = corrected.get(question)
        if known is None:
            continue
        if said := answer_from_facts(question, facts):
            corrected[question] = said
        elif rules_out(question, known, facts):
            del corrected[question]
    return corrected


def move_for_facts(step: str, answers: Mapping[str, str], facts: Mapping[str, Fact]) -> str | None:
    """Step to show instead of ``step`` because a fact about the victim or the place is new."""
    helper = settled(facts, FactName.HELPER)
    if step == "cardiac_arrest/alert_alone" and helper == AVAILABLE:
        return "cardiac_arrest/alert_with_helper"
    if step == "cardiac_arrest/alert_with_helper" and helper == UNAVAILABLE:
        return "cardiac_arrest/alert_alone"
    if step in _COMPRESSIONS and answers.get("compression_type") != _COMPRESSIONS[step]:
        return f"{_CHOKING}/choose_compressions"  # goes straight to the right technique if known
    return None


# Steps for which a doctor or a pharmacist is enough when in doubt.
_MILD_STEPS = frozenset({"burn/simple", "external_bleeding/nosebleed"})
_QUESTIONS = frozenset({Intent.ASK_HOW, Intent.CONFUSED, Intent.ASK_OTHER, Intent.MISSING_RESOURCE})


def deserves_an_answer(intents: Collection[str], notice: Notice) -> bool:
    """Is there a question to answer from the validated texts, once the rules have spoken?"""
    return bool(_QUESTIONS & set(intents)) and notice in {Notice.HOW, Notice.REASSURE, Notice.NO_ANSWER}


def reminder_for(step: str, facts: Mapping[str, Fact]) -> Reminder | None:
    """Who to ask when in doubt. Not repeated once the emergency services were called."""
    if step in _MILD_STEPS:
        return Reminder.DOCTOR
    call = facts.get(FactName.EMERGENCY_CALL.value)
    return None if call and call["value"] == CALLED else Reminder.CALL


def reply_to(
    intents: Collection[str],
    doubtful: Collection[str],
    facts: Mapping[str, Fact],
    fresh: Collection[str],
) -> Notice | None:
    """Predefined message for a turn that changed nothing, or ``None`` when nothing was recognised.

    ``fresh``: facts that this very message brought. The most urgent meaning wins.
    """
    if doubtful:
        return Notice.UNSURE
    for name, notice in (
        (FactName.PHONE.value, Notice.NO_PHONE),
        (FactName.DEFIBRILLATOR.value, Notice.NO_DEFIBRILLATOR),
    ):
        if name in fresh and facts[name]["value"] == UNAVAILABLE:
            return notice
    if FactName.HELPER.value in fresh and set(intents) <= {Intent.MISSING_RESOURCE, Intent.NEW_SYMPTOM}:
        return Notice.FACT_NOTED  # "I'm all alone"
    for intent, notice in (
        (Intent.ASK_HOW, Notice.HOW),
        (Intent.CONFUSED, Notice.HOW),
        (Intent.DISTRESS, Notice.REASSURE),
        (Intent.ASK_NEXT, Notice.NOW),
        (Intent.MISSING_RESOURCE, Notice.NO_ANSWER),
        (Intent.ASK_OTHER, Notice.NO_ANSWER),
    ):
        if intent in intents:
            return notice
    return Notice.FACT_NOTED if fresh else None
