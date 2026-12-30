"""What the guidance workflow remembers about one conversation.

Only plain JSON values are stored: LangGraph's checkpointer can save them
anywhere, and no Python object has to be revived from a saved session.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, TypedDict

from app.domain.conversation import FactName, Facts
from app.domain.emergencies.enums import (
    Breathing,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
    ObservationField,
    ReportedSign,
    ResponseLanguage,
)
from app.orchestration.journal import empty_record
from app.schemas.observations import Observations, ReportedSignObservation


class Phase(StrEnum):
    NEW = "new"  # nothing understood yet: the next message is a first description
    CLARIFICATION = "clarification"  # a predefined question is waiting for its answer
    GUIDANCE = "guidance"  # a protocol step is displayed
    COMPLETED = "completed"  # the user said that help has arrived
    STOPPED = "stopped"  # secure fallback: no guidance, redirected to the emergency services


class GuidanceState(TypedDict, total=False):
    # ---- Remembered from one turn to the next
    phase: str
    description: str  # everything the user wrote about this situation
    language: str  # detected language of the messages
    category: str
    candidates: list[str]
    contradictory: bool
    observations: dict[str, str]  # ObservationField -> value
    signs: list[str]
    facts: Facts  # victim, resources, emergency call: absent means unknown (see conversation.py)
    distressed: bool  # the user showed fear, stress or anger
    asked: list[str]  # observation fields already asked, "general" included
    question: str | None  # field being asked in the clarification phase, or "general"
    protocol: str | None
    step: str | None
    recheck: str | None  # observation to confirm before going on with the current step
    answers: dict[str, str]  # questions whose answer is known, asked or read in a message
    missed: str | None  # id of the prompt whose last reply was not understood
    step_count: int
    # ---- Journal, kept until the session is deleted (see journal.py)
    case: int  # a new description after the end of a guidance opens a new case
    journal: list[dict[str, Any]]
    recorded: dict[str, Any]  # what the journal already says about the current case
    # ---- Input of the current turn (exactly one of text, choice, event)
    text: str | None
    choice: str | None
    event: str | None
    message_language: str
    reply_language: str | None  # language of the interface, None: that of the message
    at: float  # reception of the request (Unix time)
    # ---- Result of the current turn
    route: str
    reported: dict[str, str]  # during a guidance: what the new message says
    reported_signs: list[str]
    reported_category: str | None
    noted: bool  # the message says something about the person
    intents: list[str]  # what the message is for (Intent)
    doubtful: list[str]  # good signs the user is not sure of, never applied
    fresh_facts: list[str]  # facts that this message brought or changed
    read_answer: str | None  # answer to the question on screen, read by the LLM
    topic: int | None  # validated text that answers the user's question (see knowledge.py)
    topic_lines: list[int]
    reply: dict[str, Any] | None  # answer to that question: lines, sources, reworded, reminder
    target: str | None  # protocol step to go to
    lead: str | None  # first words of the answer: a reaction to the message, never the advice
    victim_news: bool  # this message says that the hurt person is not who we thought
    notice: str | None
    fallback_reason: str | None
    warnings: list[str]
    changed_from: str | None  # protocol left during this turn
    protocol_status: str
    fiche: dict[str, Any] | None
    passages: list[dict[str, Any]]
    answered: dict[str, Any] | None  # question and choice, for the journal
    observed: dict[str, Any] | None  # what was known when the guidance stopped, for the journal


# Their gestures are done on an unresponsive person: "it's me" there means "I am the one helping".
HELPER_PROTOCOLS = frozenset({EmergencyType.CARDIAC_ARREST.value, EmergencyType.UNCONSCIOUSNESS.value})

UNKNOWN_OBSERVATIONS: dict[str, str] = {f.value: "unknown" for f in ObservationField}


def new_situation() -> GuidanceState:
    """Empty memory: used for a new session and after the end of a guidance."""
    return {
        "phase": Phase.NEW.value,
        "description": "",
        "category": EmergencyType.UNDETERMINED.value,
        "candidates": [],
        "contradictory": False,
        "observations": dict(UNKNOWN_OBSERVATIONS),
        "signs": [],
        "facts": {},
        "distressed": False,
        "asked": [],
        "question": None,
        "protocol": None,
        "step": None,
        "recheck": None,
        "answers": {},
        "missed": None,
        "step_count": 0,
    }


def new_journal() -> GuidanceState:
    return {"case": 1, "journal": [], "recorded": empty_record()}


def new_turn(
    *,
    at: float = 0.0,
    text: str | None = None,
    choice: str | None = None,
    event: str | None = None,
    message_language: str = "auto",
    reply_language: ResponseLanguage | None = None,
) -> GuidanceState:
    """Input of a turn; resets the results of the previous one."""
    return {
        "text": text,
        "choice": choice,
        "event": event,
        "message_language": message_language,
        "reply_language": reply_language.value if reply_language else None,
        "at": at,
        "route": "",
        "reported": {},
        "reported_signs": [],
        "reported_category": None,
        "noted": False,
        "intents": [],
        "doubtful": [],
        "fresh_facts": [],
        "read_answer": None,
        "topic": None,
        "topic_lines": [],
        "reply": None,
        "target": None,
        "lead": None,
        "victim_news": False,
        "notice": None,
        "fallback_reason": None,
        "warnings": [],
        "changed_from": None,
        "protocol_status": "not_applicable",
        "fiche": None,
        "passages": [],
        "answered": None,
        "observed": None,
    }


def user_is_victim(state: GuidanceState) -> bool:
    """Speak to the hurt person? Never for someone who does not respond: they are not writing."""
    said = state["facts"].get(FactName.VICTIM.value)
    return (
        said is not None
        and said["value"] == "self"
        and state["observations"]["consciousness"] != Consciousness.UNCONSCIOUS
        and state["protocol"] not in HELPER_PROTOCOLS
    )


def to_observations(state: GuidanceState) -> Observations:
    values = state["observations"]
    return Observations(
        consciousness=Consciousness(values["consciousness"]),
        breathing=Breathing(values["breathing"]),
        external_bleeding=ExternalBleeding(values["external_bleeding"]),
        reported_signs=[ReportedSignObservation(sign=ReportedSign(s), evidence="") for s in state["signs"]],
    )
