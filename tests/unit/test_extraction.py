import pytest

from app.domain.emergencies.enums import (
    Breathing,
    Consciousness,
    ExternalBleeding,
    ObservationField,
    ReportedSign,
    ValidationWarning,
)
from app.nlp.extraction import ground_observations, is_grounded, normalize_for_matching
from app.schemas.llm_output import ModelClassificationOutput
from tests.conftest import finding, model_output


def _out(**kw) -> ModelClassificationOutput:
    return ModelClassificationOutput.model_validate(model_output(**kw))


def test_normalization_ignores_case_punctuation_and_arabic_diacritics():
    assert normalize_for_matching("Il NE répond  plus !") == "il ne répond plus"
    assert is_grounded("لا يَتَنَفَّس", "الرجل لا يتنفس.")
    assert is_grounded("il ne répond plus", "Mon père... il ne répond plus !")
    assert is_grounded("s’il", "je ne sais pas s'il respire")


@pytest.mark.parametrize("excerpt", [None, "", " ", "x", "il ne respire pas"])
def test_ungrounded_excerpts(excerpt):
    assert not is_grounded(excerpt, "Il est tombé et ne répond plus.")


def test_grounded_observations_kept_with_evidence():
    msg = "Il est tombé, il ne répond plus et il ne saigne pas."
    obs, warnings = ground_observations(
        _out(
            consciousness=finding("unconscious", "il ne répond plus"),
            external_bleeding=finding("absent", "il ne saigne pas"),
            reported_signs=[{"sign": "fall", "evidence": "Il est tombé"}],
            incident_description="Il est tombé",
        ),
        msg,
    )
    assert obs.consciousness is Consciousness.UNCONSCIOUS
    assert obs.external_bleeding is ExternalBleeding.ABSENT  # negation preserved
    assert obs.breathing is Breathing.UNKNOWN  # never inferred
    assert obs.evidence[ObservationField.CONSCIOUSNESS] == "il ne répond plus"
    assert obs.reported_signs[0].sign is ReportedSign.FALL
    assert obs.incident_description == "Il est tombé"
    assert warnings == ()


def test_observation_without_evidence_becomes_unknown():
    obs, warnings = ground_observations(_out(breathing=finding("absent", None)), "Il est inconscient.")
    assert obs.breathing is Breathing.UNKNOWN
    assert ValidationWarning.UNSUPPORTED_EVIDENCE_DISCARDED in warnings


def test_invented_evidence_becomes_unknown():
    obs, _ = ground_observations(
        _out(breathing=finding("absent", "il ne respire pas")),
        "Il est inconscient, mais je ne sais pas s'il respire.",
    )
    assert obs.breathing is Breathing.UNKNOWN
    assert ObservationField.BREATHING not in obs.evidence


def test_unknown_value_ignores_evidence():
    obs, warnings = ground_observations(_out(breathing=finding("unknown", "respire")), "respire")
    assert obs.breathing is Breathing.UNKNOWN
    assert warnings == ()


def test_ungrounded_free_text_and_signs_discarded():
    msg = "Elle s'est brûlé la main."
    obs, warnings = ground_observations(
        _out(
            incident_description="Appliquez de l'eau froide pendant 20 minutes",
            location="Hôpital Ibn Sina",
            reported_signs=[{"sign": "burn_injury", "evidence": "brûlure grave au troisième degré"}],
        ),
        msg,
    )
    assert obs.incident_description is None
    assert obs.location is None
    assert obs.reported_signs == []
    assert {
        ValidationWarning.INCIDENT_DESCRIPTION_DISCARDED,
        ValidationWarning.LOCATION_DISCARDED,
        ValidationWarning.SIGN_DISCARDED,
    } <= set(warnings)


@pytest.mark.parametrize(
    ("message", "count", "kept"),
    [
        ("Deux personnes sont blessées", 2, True),
        ("3 blessés dans un accident", 3, True),
        ("جوج دراري طاحو", 2, True),
        ("Il est tombé", 2, False),
        ("Il est tombé", 1, False),
        ("Une personne est tombée", 1, True),
    ],
)
def test_victim_count_requires_explicit_mention(message, count, kept):
    obs, _ = ground_observations(_out(victim_count=count), message)
    assert (obs.victim_count == count) is kept


def test_duplicate_signs_deduplicated():
    obs, _ = ground_observations(
        _out(reported_signs=[{"sign": "fall", "evidence": "tombé"}, {"sign": "fall", "evidence": "tombé"}]),
        "Il est tombé",
    )
    assert len(obs.reported_signs) == 1
