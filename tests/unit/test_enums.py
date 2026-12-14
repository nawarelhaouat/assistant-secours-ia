from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    Breathing,
    ClassificationStatus,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
    FallbackReason,
)


def test_emergency_taxonomy_is_exactly_the_sprint0_set():
    assert {e.value for e in EmergencyType} == {
        "cardiac_arrest",
        "choking",
        "external_bleeding",
        "burn",
        "unconsciousness",
        "suspected_stroke",
        "out_of_scope",
        "undetermined",
    }
    assert len(SUPPORTED_EMERGENCIES) == 6
    assert EmergencyType.OUT_OF_SCOPE not in SUPPORTED_EMERGENCIES
    assert EmergencyType.UNDETERMINED not in SUPPORTED_EMERGENCIES


def test_observation_vocabularies():
    assert {c.value for c in Consciousness} == {"conscious", "unconscious", "unknown"}
    assert {b.value for b in Breathing} == {"normal", "abnormal", "absent", "unknown"}
    assert {x.value for x in ExternalBleeding} == {"present", "absent", "unknown"}


def test_statuses_and_fallback_reasons():
    assert {s.value for s in ClassificationStatus} == {
        "classified",
        "clarification_required",
        "out_of_scope",
        "technical_failure",
    }
    for reason in (
        "insufficient_information",
        "ambiguous_situation",
        "unsupported_situation",
        "invalid_model_output",
        "inference_timeout",
        "inference_unavailable",
    ):
        assert FallbackReason(reason)
