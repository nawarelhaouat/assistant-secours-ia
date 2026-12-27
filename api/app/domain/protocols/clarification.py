"""Which predefined question to ask when information is missing (no I/O, no LLM).

Sprint 1 rules (``emergencies.rules``) say *what* is missing. Here the
questions are asked one at a time, and the answers are used to settle the
category without calling the LLM again.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    Breathing,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
    FallbackReason,
    ObservationField,
)
from app.domain.emergencies.rules import (
    is_category_consistent,
    is_category_supported,
    missing_observations,
)
from app.domain.protocols.questions import NO, UNKNOWN, YES
from app.schemas.observations import Observations

GENERAL = "general"  # the open question "what is happening to the person?"

_C, _B, _X = ObservationField.CONSCIOUSNESS, ObservationField.BREATHING, ObservationField.EXTERNAL_BLEEDING

# Answer to a field question -> value of the observation. "Not normally" covers
# both abnormal and absent breathing: the protocols treat them the same way.
ANSWER_VALUES: dict[ObservationField, dict[str, str]] = {
    _C: {YES: Consciousness.CONSCIOUS, NO: Consciousness.UNCONSCIOUS, UNKNOWN: Consciousness.UNKNOWN},
    _B: {YES: Breathing.NORMAL, NO: Breathing.ABNORMAL, UNKNOWN: Breathing.UNKNOWN},
    _X: {YES: ExternalBleeding.PRESENT, NO: ExternalBleeding.ABSENT, UNKNOWN: ExternalBleeding.UNKNOWN},
}

# Missing breathing does not delay these protocols, their first steps deal with it:
# "perte de connaissance" explains how to check it, "obstruction" asks if the person can cough.
_BREATHING_CHECKED_BY_PROTOCOL = frozenset(
    {EmergencyType.UNCONSCIOUSNESS, EmergencyType.CARDIAC_ARREST, EmergencyType.CHOKING}
)


@dataclass(frozen=True)
class Ask:
    question: str  # an ObservationField value, or GENERAL


@dataclass(frozen=True)
class Start:
    category: EmergencyType


@dataclass(frozen=True)
class Stop:
    reason: FallbackReason


def breathing_is_bad(obs: Observations) -> bool:
    return obs.breathing in {Breathing.ABNORMAL, Breathing.ABSENT}


def protocol_for(category: EmergencyType, obs: Observations) -> EmergencyType:
    """An unresponsive person: the breathing decides between the two protocols.

    PSC 02PR03: "Une respiration anormale (agonique) doit être considérée comme
    un arrêt cardiaque." When it is not known, 02PR04 starts by checking it.
    """
    if category in {EmergencyType.UNCONSCIOUSNESS, EmergencyType.CARDIAC_ARREST}:
        return EmergencyType.CARDIAC_ARREST if breathing_is_bad(obs) else EmergencyType.UNCONSCIOUSNESS
    return category


def settle(category: EmergencyType, candidates: Iterable[EmergencyType], obs: Observations) -> EmergencyType:
    """Category established by the observations, or ``undetermined``.

    Order of "Logigrammes PSC", LOGI 00: bleeding, airway obstruction, then an
    unresponsive person. Several remaining candidates are never decided at random.
    """
    plausible = {c for c in (category, *candidates) if c in SUPPORTED_EMERGENCIES}
    if obs.consciousness is Consciousness.UNCONSCIOUS:
        for first in (EmergencyType.EXTERNAL_BLEEDING, EmergencyType.CHOKING):
            if first in plausible and is_category_consistent(first, obs):
                return first
        return EmergencyType.UNCONSCIOUSNESS
    remaining = [c for c in plausible if is_category_consistent(c, obs) and is_category_supported(c, obs)]
    if len(remaining) == 1:
        return remaining[0]
    if not remaining and obs.external_bleeding is ExternalBleeding.PRESENT:
        return EmergencyType.EXTERNAL_BLEEDING
    return EmergencyType.UNDETERMINED


def decide_next(
    category: EmergencyType,
    candidates: Iterable[EmergencyType],
    obs: Observations,
    *,
    asked: Iterable[str],
    contradictory: bool = False,
) -> Ask | Start | Stop:
    """Ask the next useful question, start a protocol, or give up safely."""
    already = set(asked)
    if contradictory:
        # Nothing is concluded before the user has confirmed the two vital signs.
        for field in (_C, _B):
            if field.value not in already:
                return Ask(field.value)

    # A reported vital distress outweighs the "out of scope" label of the model.
    distress = obs.consciousness is Consciousness.UNCONSCIOUS or obs.breathing is Breathing.ABSENT
    if category is EmergencyType.OUT_OF_SCOPE and not distress:
        return Stop(FallbackReason.UNSUPPORTED_SITUATION)

    settled = settle(category, candidates, obs)
    if settled in SUPPORTED_EMERGENCIES:
        for field in missing_observations(settled, obs):
            checked_later = field is _B and settled in _BREATHING_CHECKED_BY_PROTOCOL
            if field.value not in already and not checked_later:
                return Ask(field.value)
        return Start(protocol_for(settled, obs))

    for field in missing_observations(EmergencyType.UNDETERMINED, obs):
        if field.value not in already:
            return Ask(field.value)
    if GENERAL not in already:
        return Ask(GENERAL)
    return Stop(FallbackReason.INSUFFICIENT_INFORMATION)
