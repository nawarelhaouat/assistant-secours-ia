from app.domain.emergencies.enums import (
    Breathing,
    ClassificationStatus,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
    FallbackReason,
    ObservationField,
    ValidationWarning,
)
from app.domain.emergencies.rules import decide, is_category_consistent, missing_observations
from app.schemas.observations import Observations

E = EmergencyType
C = ObservationField.CONSCIOUSNESS
B = ObservationField.BREATHING
X = ObservationField.EXTERNAL_BLEEDING


def test_fully_characterised_category_is_classified():
    obs = Observations(consciousness=Consciousness.UNCONSCIOUS, breathing=Breathing.NORMAL)
    d = decide(E.UNCONSCIOUSNESS, [], obs)
    assert d.status is ClassificationStatus.CLASSIFIED
    assert d.emergency_type is E.UNCONSCIOUSNESS
    assert d.missing_information == ()
    assert d.fallback_reason is None


def test_unknown_breathing_is_missing_not_negative():
    obs = Observations(consciousness=Consciousness.UNCONSCIOUS)
    d = decide(E.UNCONSCIOUSNESS, [], obs)
    assert d.status is ClassificationStatus.CLARIFICATION_REQUIRED
    assert d.emergency_type is E.UNCONSCIOUSNESS
    assert d.missing_information == (B,)
    assert d.fallback_reason is None
    assert obs.breathing is Breathing.UNKNOWN


def test_missing_information_by_category():
    empty = Observations()
    assert missing_observations(E.EXTERNAL_BLEEDING, empty) == (X, C)
    assert missing_observations(E.UNDETERMINED, empty) == (C, B, X)
    assert missing_observations(E.OUT_OF_SCOPE, empty) == ()


def test_conscious_and_not_breathing_is_contradictory():
    obs = Observations(consciousness=Consciousness.CONSCIOUS, breathing=Breathing.ABSENT)
    d = decide(E.CARDIAC_ARREST, [], obs)
    assert d.status is ClassificationStatus.CLARIFICATION_REQUIRED
    assert d.emergency_type is E.UNDETERMINED
    assert d.fallback_reason is FallbackReason.CONTRADICTORY_INFORMATION
    assert E.CARDIAC_ARREST in d.candidate_types
    assert ValidationWarning.CONTRADICTORY_OBSERVATIONS in d.warnings


def test_category_contradicted_by_observation_is_not_forced():
    obs = Observations(consciousness=Consciousness.CONSCIOUS)
    assert not is_category_consistent(E.UNCONSCIOUSNESS, obs)
    d = decide(E.UNCONSCIOUSNESS, [], obs)
    assert d.emergency_type is E.UNDETERMINED
    assert d.fallback_reason is FallbackReason.CONTRADICTORY_INFORMATION
    assert ValidationWarning.CATEGORY_INCONSISTENT_WITH_OBSERVATIONS in d.warnings


def test_bleeding_category_with_explicit_absence_rejected():
    obs = Observations(external_bleeding=ExternalBleeding.ABSENT)
    assert decide(E.EXTERNAL_BLEEDING, [], obs).emergency_type is E.UNDETERMINED


def test_cardiac_arrest_with_normal_breathing_rejected():
    obs = Observations(consciousness=Consciousness.UNCONSCIOUS, breathing=Breathing.NORMAL)
    assert decide(E.CARDIAC_ARREST, [], obs).emergency_type is E.UNDETERMINED


def test_unknown_values_never_contradict_category():
    for category in (E.CARDIAC_ARREST, E.UNCONSCIOUSNESS, E.EXTERNAL_BLEEDING):
        assert is_category_consistent(category, Observations())


def test_genuine_ambiguity_yields_undetermined_with_candidates():
    d = decide(E.BURN, [E.EXTERNAL_BLEEDING], Observations())
    assert d.emergency_type is E.UNDETERMINED
    assert d.candidate_types == (E.BURN, E.EXTERNAL_BLEEDING)
    assert d.fallback_reason is FallbackReason.AMBIGUOUS_SITUATION
    assert d.requires_clarification


def test_unconsciousness_vs_cardiac_arrest_resolved_by_breathing_question():
    obs = Observations(consciousness=Consciousness.UNCONSCIOUS)
    d = decide(E.CARDIAC_ARREST, [E.UNCONSCIOUSNESS], obs)
    assert d.emergency_type is E.UNCONSCIOUSNESS
    assert d.candidate_types == (E.CARDIAC_ARREST,)
    assert d.missing_information == (B,)
    assert d.fallback_reason is None


def test_candidates_cleaned():
    d = decide(E.UNDETERMINED, [E.UNDETERMINED, E.OUT_OF_SCOPE, E.BURN, E.BURN], Observations())
    assert d.candidate_types == (E.BURN,)
    assert d.fallback_reason is FallbackReason.AMBIGUOUS_SITUATION


def test_undetermined_without_candidates_is_insufficient_information():
    d = decide(E.UNDETERMINED, [], Observations())
    assert d.status is ClassificationStatus.CLARIFICATION_REQUIRED
    assert d.fallback_reason is FallbackReason.INSUFFICIENT_INFORMATION
    assert d.missing_information == (C, B, X)


def test_out_of_scope():
    d = decide(E.OUT_OF_SCOPE, [], Observations())
    assert d.status is ClassificationStatus.OUT_OF_SCOPE
    assert d.fallback_reason is FallbackReason.UNSUPPORTED_SITUATION
    assert not d.requires_clarification


def test_out_of_scope_with_supported_candidate_is_ambiguous():
    d = decide(E.OUT_OF_SCOPE, [E.SUSPECTED_STROKE], Observations())
    assert d.emergency_type is E.UNDETERMINED
    assert d.fallback_reason is FallbackReason.AMBIGUOUS_SITUATION


def test_unconsciousness_without_grounded_unconsciousness_is_not_kept():
    # Observed in the live evaluation (ar_neg_01, da_neg_01): the model labelled the case
    # unconsciousness but its "unconscious" evidence was not in the message.
    d = decide(E.UNCONSCIOUSNESS, [], Observations(external_bleeding=ExternalBleeding.ABSENT))
    assert d.emergency_type is E.UNDETERMINED
    assert d.candidate_types == (E.UNCONSCIOUSNESS,)
    assert d.fallback_reason is FallbackReason.INSUFFICIENT_INFORMATION
    assert ValidationWarning.CATEGORY_UNSUPPORTED_BY_OBSERVATIONS in d.warnings


def test_cardiac_arrest_label_alone_is_not_enough():
    d = decide(E.CARDIAC_ARREST, [], Observations())
    assert d.emergency_type is E.UNDETERMINED
    assert d.candidate_types == (E.CARDIAC_ARREST,)


def test_categories_without_defining_observation_rule_unaffected():
    d = decide(E.BURN, [], Observations())
    assert d.emergency_type is E.BURN
    assert d.missing_information == (C,)


def test_unconscious_and_not_breathing_aligned_to_cardiac_arrest():
    # Observed in the live evaluation (ar_ca_01): correct observations, label unconsciousness.
    obs = Observations(consciousness=Consciousness.UNCONSCIOUS, breathing=Breathing.ABSENT)
    d = decide(E.UNCONSCIOUSNESS, [E.CARDIAC_ARREST], obs)
    assert d.emergency_type is E.CARDIAC_ARREST
    assert d.status is ClassificationStatus.CLASSIFIED
    assert d.candidate_types == ()
    assert ValidationWarning.CATEGORY_ALIGNED_WITH_OBSERVATIONS in d.warnings


def test_alignment_requires_explicit_absent_breathing():
    for breathing in (Breathing.UNKNOWN, Breathing.ABNORMAL, Breathing.NORMAL):
        obs = Observations(consciousness=Consciousness.UNCONSCIOUS, breathing=breathing)
        assert decide(E.UNCONSCIOUSNESS, [], obs).emergency_type is E.UNCONSCIOUSNESS
