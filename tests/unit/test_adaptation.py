"""The next protocol when the situation changes."""

import pytest

from app.domain.emergencies.enums import SUPPORTED_EMERGENCIES
from app.domain.protocols.adaptation import (
    SituationEvent,
    adapt_to_event,
    adapt_to_report,
    available_events,
)

CONSCIOUS = {"consciousness": "conscious", "breathing": "normal", "external_bleeding": "unknown"}
UNCONSCIOUS = {**CONSCIOUS, "consciousness": "unconscious"}
ARREST = {**UNCONSCIOUS, "breathing": "absent"}


@pytest.mark.parametrize(
    ("protocol", "before", "event", "target"),
    [
        ("burn", CONSCIOUS, "unresponsive", "unconsciousness"),
        ("external_bleeding", CONSCIOUS, "unresponsive", "unconsciousness"),
        ("external_bleeding", UNCONSCIOUS, "unresponsive", "unconsciousness"),
        ("choking", CONSCIOUS, "unresponsive", "choking/lost_consciousness"),
        ("unconsciousness", UNCONSCIOUS, "breathing_problem", "cardiac_arrest"),
        ("unconsciousness", UNCONSCIOUS, "responsive", "suspected_stroke"),
        ("unconsciousness", UNCONSCIOUS, "bleeding", "external_bleeding"),
        ("cardiac_arrest", ARREST, "responsive", "suspected_stroke"),
        ("cardiac_arrest", ARREST, "breathing_normally", "unconsciousness"),
        ("suspected_stroke", CONSCIOUS, "bleeding", "external_bleeding"),
    ],
)
def test_event_selects_the_next_protocol(protocol, before, event, target):
    assert adapt_to_event(protocol, before, SituationEvent(event)).target == target


def test_breathing_seen_before_a_collapse_is_out_of_date():
    change = adapt_to_event("burn", CONSCIOUS, SituationEvent.UNRESPONSIVE)
    assert change.observations["breathing"] == "unknown"


def test_breathing_problem_first_rechecks_consciousness():
    change = adapt_to_event("suspected_stroke", CONSCIOUS, SituationEvent.BREATHING_PROBLEM)
    assert (change.target, change.recheck) == (None, "consciousness")
    answered_no = adapt_to_report(
        "suspected_stroke", change.observations, {"consciousness": "unconscious", "breathing": "abnormal"}
    )
    assert answered_no.target == "cardiac_arrest"


def test_cpr_is_never_interrupted_by_a_less_urgent_problem():
    assert adapt_to_report("cardiac_arrest", ARREST, {"external_bleeding": "present"}).target is None
    assert adapt_to_report("cardiac_arrest", ARREST, {}, "burn").target is None


def test_new_category_only_replaces_a_less_urgent_one():
    assert adapt_to_report("burn", CONSCIOUS, {}, "choking").target == "choking"
    assert adapt_to_report("choking", CONSCIOUS, {}, "burn").target is None


def test_repeating_known_facts_changes_nothing():
    change = adapt_to_report("burn", CONSCIOUS, {"consciousness": "conscious", "breathing": "unknown"})
    assert change.changed == frozenset()
    assert change.observations == CONSCIOUS
    assert change.target is None


def test_every_protocol_offers_events_and_an_end():
    for category in SUPPORTED_EMERGENCIES:
        events = available_events(category.value)
        assert events[-1] is SituationEvent.HELP_ARRIVED
        assert len(events) > 1
