"""What a message can express besides the state of the person (closed lists, no I/O).

The LLM only picks values from these lists. None of them ever chooses a protocol
step by itself: a question or a fear, in particular, never moves the guidance.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import TypedDict


class Intent(StrEnum):
    NEW_SYMPTOM = "new_symptom"
    CHANGE = "change"  # the state of the person changed
    ACTION_DONE = "action_done"
    ASK_HOW = "ask_how"  # how to do what is asked
    ASK_NEXT = "ask_next"  # what to do now
    ASK_OTHER = "ask_other"
    CONFUSED = "confused"
    DISTRESS = "distress"  # fear, panic, anger, insults
    MISSING_RESOURCE = "missing_resource"  # no phone, no defibrillator, nobody to help...
    CORRECTION = "correction"  # something said before was wrong
    ANSWER = "answer"


ASKING = frozenset({Intent.ASK_HOW, Intent.ASK_NEXT, Intent.ASK_OTHER, Intent.CONFUSED})


class FactName(StrEnum):
    AGE_GROUP = "age_group"
    PREGNANT = "pregnant"
    PHONE = "phone"
    HELPER = "helper"
    DEFIBRILLATOR = "defibrillator"
    EMERGENCY_CALL = "emergency_call"
    VICTIM = "victim"  # "self": the user is the hurt person. Read by keywords or a tap, never by the LLM


AVAILABLE, UNAVAILABLE = "available", "unavailable"
CALLED = "called"
_RESOURCE = frozenset({AVAILABLE, UNAVAILABLE})
FACT_VALUES: Mapping[FactName, frozenset[str]] = {
    FactName.AGE_GROUP: frozenset({"infant", "child", "adult"}),
    FactName.PREGNANT: frozenset({"yes", "no"}),
    FactName.PHONE: _RESOURCE,
    FactName.HELPER: _RESOURCE,
    FactName.DEFIBRILLATOR: _RESOURCE,
    FactName.EMERGENCY_CALL: frozenset({CALLED, "not_called"}),
}


class FactStatus(StrEnum):
    """How sure a fact is. A fact that is not in the state is unknown."""

    CONFIRMED = "confirmed"  # the user tapped the answer
    REPORTED = "reported"  # written by the user, words kept as evidence
    ASSUMED = "assumed"  # deduced ("my son" is probably a child): never decides anything


class FactSource(StrEnum):
    TAP = "tap"
    WORDS = "words"  # read by keywords
    LLM = "llm"  # quoted by the LLM: used to talk with the user, not to skip a question


class Fact(TypedDict):
    value: str
    status: str
    source: str
    evidence: str | None


Facts = dict[str, Fact]


def fact(value: str, status: FactStatus, source: FactSource, evidence: str | None = None) -> Fact:
    return {"value": value, "status": status.value, "source": source.value, "evidence": evidence}


def merge_facts(known: Mapping[str, Fact], new: Mapping[str, Fact]) -> Facts:
    """The last statement wins; an assumption never replaces a statement.

    The LLM repeating a fact that is already sure does not make it less sure.
    """
    merged = dict(known)
    for name, item in new.items():
        old = merged.get(name)
        if old and item["status"] == FactStatus.ASSUMED and old["status"] != FactStatus.ASSUMED:
            continue
        if old and item["source"] == FactSource.LLM and settled(known, FactName(name)) == item["value"]:
            continue
        merged[name] = item
    return merged


def settled(facts: Mapping[str, Fact], name: FactName) -> str | None:
    """Value sure enough to choose a gesture or to skip a question, or ``None``."""
    item = facts.get(name.value)
    if item is None or item["status"] == FactStatus.ASSUMED or item["source"] == FactSource.LLM:
        return None
    return item["value"]
