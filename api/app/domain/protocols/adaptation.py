"""Adapts the guidance when the situation changes (no I/O, no LLM).

A change comes from a button ("the person no longer responds") or from a new
message whose observations were validated. The rules below only choose *which*
protocol step comes next. They follow the reference documents:

* Logigrammes PSC, LOGI 00: on "aggravation", go back to the top of the chart,
  whose order is bleeding, airway obstruction, response, breathing, then malaise and burn;
* PSC 02PR03: "Toute action entreprise par le secouriste ne doit pas retarder,
  empêcher ou interrompre la RCP", so CPR is only left when the person
  responds or breathes again.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.emergencies.enums import (
    Breathing,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
    ObservationField,
)

_C = ObservationField.CONSCIOUSNESS.value
_B = ObservationField.BREATHING.value
_X = ObservationField.EXTERNAL_BLEEDING.value
_BAD_BREATHING = {Breathing.ABNORMAL.value, Breathing.ABSENT.value}

_ARREST = EmergencyType.CARDIAC_ARREST.value
_UNCONSCIOUS = EmergencyType.UNCONSCIOUSNESS.value
_CHOKING = EmergencyType.CHOKING.value
_BLEEDING = EmergencyType.EXTERNAL_BLEEDING.value
_MALAISE = EmergencyType.SUSPECTED_STROKE.value  # fiche 02PR05 "Malaises"
_BURN = EmergencyType.BURN.value

# Order of LOGI 00. CPR comes first because it must not be interrupted.
PRIORITY = (_ARREST, _BLEEDING, _CHOKING, _UNCONSCIOUS, _MALAISE, _BURN)


class SituationEvent(StrEnum):
    """Changes the user can report with one tap, at any step."""

    UNRESPONSIVE = "unresponsive"
    BREATHING_PROBLEM = "breathing_problem"
    BLEEDING = "bleeding"
    RESPONSIVE = "responsive"
    BREATHING_NORMALLY = "breathing_normally"
    BLEEDING_AGAIN = "bleeding_again"  # once it had stopped
    FEELS_WORSE = "feels_worse"  # said by the hurt person: they cannot report that they passed out
    HELP_ARRIVED = "help_arrived"


_EVENTS: dict[str, tuple[SituationEvent, ...]] = {
    _ARREST: (SituationEvent.RESPONSIVE, SituationEvent.BREATHING_NORMALLY),
    _UNCONSCIOUS: (
        SituationEvent.BREATHING_PROBLEM,
        SituationEvent.RESPONSIVE,
        SituationEvent.BLEEDING,
    ),
    _CHOKING: (SituationEvent.UNRESPONSIVE,),
    _BLEEDING: (SituationEvent.UNRESPONSIVE, SituationEvent.BREATHING_PROBLEM),
    _MALAISE: (
        SituationEvent.UNRESPONSIVE,
        SituationEvent.BREATHING_PROBLEM,
        SituationEvent.BLEEDING,
    ),
    _BURN: (SituationEvent.UNRESPONSIVE, SituationEvent.BREATHING_PROBLEM, SituationEvent.BLEEDING),
}

# What each event says about the person. After a change of consciousness, the
# breathing observed before is out of date: it becomes unknown again.
_REPORTED: dict[SituationEvent, dict[str, str]] = {
    SituationEvent.UNRESPONSIVE: {_C: Consciousness.UNCONSCIOUS.value},
    SituationEvent.BREATHING_PROBLEM: {_B: Breathing.ABNORMAL.value},
    SituationEvent.BLEEDING: {_X: ExternalBleeding.PRESENT.value},
    SituationEvent.RESPONSIVE: {_C: Consciousness.CONSCIOUS.value},
    SituationEvent.BREATHING_NORMALLY: {_B: Breathing.NORMAL.value},
}


@dataclass(frozen=True)
class Change:
    observations: dict[str, str]
    target: str | None = None  # "protocol/step" or "protocol" (its entry); None = same step
    recheck: str | None = None  # observation to confirm first
    worsened: bool = False  # same step, but the emergency services must be called again
    changed: frozenset[str] = field(default_factory=frozenset)


# Steps where the bleeding had stopped.
_BLEEDING_STOPPED = frozenset({"pressure_dressing", "watch"})


def available_events(
    protocol: str, step: str | None = None, *, to_victim: bool = False
) -> tuple[SituationEvent, ...]:
    """Only what can happen now, to this person."""
    again = protocol == _BLEEDING and (step is None or step in _BLEEDING_STOPPED)
    return (
        *((SituationEvent.BLEEDING_AGAIN,) if again else ()),
        *((SituationEvent.FEELS_WORSE,) if to_victim else _EVENTS[protocol]),
        SituationEvent.HELP_ARRIVED,
    )


def adapt_to_event(protocol: str, observations: Mapping[str, str], event: SituationEvent) -> Change:
    """A tap always counts as news, even if the message had already said it."""
    if event is SituationEvent.BLEEDING_AGAIN:
        # PSC 02FT02: a bandage that is not enough is completed by pressing by hand again.
        return Change(dict(observations), target=f"{_BLEEDING}/keep_pressing")
    if event is SituationEvent.FEELS_WORSE:
        return Change(dict(observations), worsened=True)
    reported = _REPORTED[event]
    before = {k: "unknown" if k in reported else v for k, v in observations.items()}
    return adapt_to_report(protocol, before, reported)


def adapt_to_report(
    protocol: str,
    observations: Mapping[str, str],
    reported: Mapping[str, str],
    reported_category: str | None = None,
) -> Change:
    """``reported`` holds only what is newly stated; ``reported_category`` a validated category."""
    news = {k: v for k, v in reported.items() if v != "unknown"}
    changed = frozenset(k for k, v in news.items() if observations.get(k) != v)
    updated = {**observations, **news}
    if _C in changed and _B not in news:
        updated[_B] = Breathing.UNKNOWN.value

    unconscious = updated[_C] == Consciousness.UNCONSCIOUS.value
    if changed & {_C, _B}:
        if unconscious:
            return Change(updated, target=_when_unconscious(protocol, updated), changed=changed)
        if protocol in {_ARREST, _UNCONSCIOUS} and updated[_C] == Consciousness.CONSCIOUS.value:
            # PSC: "Si la victime répond ou réagit, il convient d'adopter la conduite à tenir
            # adaptée au malaise."
            return Change(updated, target=_MALAISE, changed=changed)
        if _B in changed and updated[_B] in _BAD_BREATHING and protocol != _CHOKING:
            if _C not in news:
                return Change(updated, recheck=_C, changed=changed)
            return Change(updated, worsened=True, changed=changed)

    bleeding = _X in changed and updated[_X] == ExternalBleeding.PRESENT.value
    category = _BLEEDING if bleeding else reported_category
    if category in PRIORITY and PRIORITY.index(category) < PRIORITY.index(protocol) and category != _ARREST:
        return Change(updated, target=category, changed=changed)
    return Change(updated, changed=changed)


def _when_unconscious(protocol: str, observations: Mapping[str, str]) -> str | None:
    if protocol == _ARREST:
        breathes = observations[_B] == Breathing.NORMAL.value
        # PSC 02PR03: "Si la victime respire, appliquer la conduite à tenir face à une perte
        # de connaissance."
        return _UNCONSCIOUS if breathes else None
    if protocol == _CHOKING:
        return f"{_CHOKING}/lost_consciousness"
    if observations[_B] in _BAD_BREATHING:
        return _ARREST
    return None if protocol == _UNCONSCIOUS else _UNCONSCIOUS
