"""Deterministic business validation of an NLP result (independent of the LLM).

Sprint 1 scope: category validity, observation consistency, missing information
and the clarification decision. No clinical protocol selection happens here.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    Breathing,
    ClassificationStatus,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
    FallbackReason,
    ObservationField,
    ValidationWarning,
)
from app.schemas.observations import Observations

_C = ObservationField.CONSCIOUSNESS
_B = ObservationField.BREATHING
_X = ObservationField.EXTERNAL_BLEEDING

# Observations that must be known before a potential category can be considered
# fully characterised. Missing ones trigger a clarification request.
REQUIRED_OBSERVATIONS: dict[EmergencyType, tuple[ObservationField, ...]] = {
    EmergencyType.CARDIAC_ARREST: (_C, _B),
    EmergencyType.CHOKING: (_C, _B),
    EmergencyType.EXTERNAL_BLEEDING: (_X, _C),
    EmergencyType.BURN: (_C,),
    EmergencyType.UNCONSCIOUSNESS: (_C, _B),
    EmergencyType.SUSPECTED_STROKE: (_C,),
    EmergencyType.UNDETERMINED: (_C, _B, _X),
    EmergencyType.OUT_OF_SCOPE: (),
}

# Pairs of categories whose distinction depends only on an observation that a
# clarification question will collect. They are not treated as ambiguity.
_RESOLVED_BY_CLARIFICATION: dict[frozenset[EmergencyType], tuple[EmergencyType, ObservationField]] = {
    frozenset({EmergencyType.UNCONSCIOUSNESS, EmergencyType.CARDIAC_ARREST}): (
        EmergencyType.UNCONSCIOUSNESS,
        _B,
    ),
}


@dataclass(frozen=True)
class RuleDecision:
    status: ClassificationStatus
    emergency_type: EmergencyType
    candidate_types: tuple[EmergencyType, ...]
    missing_information: tuple[ObservationField, ...]
    fallback_reason: FallbackReason | None
    warnings: tuple[ValidationWarning, ...]

    @property
    def requires_clarification(self) -> bool:
        return self.status is ClassificationStatus.CLARIFICATION_REQUIRED


def has_contradictory_observations(obs: Observations) -> bool:
    """A person reported as conscious cannot simultaneously be reported as not breathing."""
    return obs.consciousness is Consciousness.CONSCIOUS and obs.breathing is Breathing.ABSENT


def is_category_consistent(emergency_type: EmergencyType, obs: Observations) -> bool:
    """Reject categories explicitly contradicted by reported observations.

    Unknown values never contradict a category.
    """
    if emergency_type is EmergencyType.CARDIAC_ARREST:
        return obs.consciousness is not Consciousness.CONSCIOUS and obs.breathing is not Breathing.NORMAL
    if emergency_type is EmergencyType.UNCONSCIOUSNESS:
        return obs.consciousness is not Consciousness.CONSCIOUS
    if emergency_type is EmergencyType.EXTERNAL_BLEEDING:
        return obs.external_bleeding is not ExternalBleeding.ABSENT
    return True


# Categories defined by an observation: they are only kept when that observation
# is grounded in the message (an LLM label alone is not enough).
_DEFINING_OBSERVATION: dict[EmergencyType, tuple[ObservationField, str]] = {
    EmergencyType.UNCONSCIOUSNESS: (_C, Consciousness.UNCONSCIOUS.value),
    EmergencyType.CARDIAC_ARREST: (_C, Consciousness.UNCONSCIOUS.value),
}


def is_category_supported(emergency_type: EmergencyType, obs: Observations) -> bool:
    """False when the category's defining observation is not established (e.g. its evidence was rejected)."""
    defining = _DEFINING_OBSERVATION.get(emergency_type)
    return defining is None or obs.value_of(defining[0]) == defining[1]


def align_category_with_taxonomy(emergency_type: EmergencyType, obs: Observations) -> EmergencyType:
    """Apply the taxonomy definitions to grounded observations.

    ``unconsciousness`` is defined as unresponsive with breathing normal or not
    stated. When both "unconscious" and "breathing absent" are grounded in the
    message, the taxonomy category is ``cardiac_arrest`` (the more serious one).
    This is a label consistency rule, not a clinical decision or protocol selection.
    """
    if (
        emergency_type is EmergencyType.UNCONSCIOUSNESS
        and obs.consciousness is Consciousness.UNCONSCIOUS
        and obs.breathing is Breathing.ABSENT
    ):
        return EmergencyType.CARDIAC_ARREST
    return emergency_type


def missing_observations(emergency_type: EmergencyType, obs: Observations) -> tuple[ObservationField, ...]:
    """Required observations whose value is still ``unknown``."""
    return tuple(f for f in REQUIRED_OBSERVATIONS[emergency_type] if obs.value_of(f) == "unknown")


def _clean_candidates(primary: EmergencyType, candidates: list[EmergencyType]) -> list[EmergencyType]:
    seen: list[EmergencyType] = []
    for candidate in candidates:
        if candidate in SUPPORTED_EMERGENCIES and candidate is not primary and candidate not in seen:
            seen.append(candidate)
    return seen


def _clarify(
    emergency_type: EmergencyType,
    candidates: list[EmergencyType],
    obs: Observations,
    reason: FallbackReason | None,
    warnings: list[ValidationWarning],
) -> RuleDecision:
    return RuleDecision(
        status=ClassificationStatus.CLARIFICATION_REQUIRED,
        emergency_type=emergency_type,
        candidate_types=tuple(candidates),
        missing_information=missing_observations(emergency_type, obs),
        fallback_reason=reason,
        warnings=tuple(warnings),
    )


def decide(
    emergency_type: EmergencyType,
    candidate_types: list[EmergencyType],
    obs: Observations,
) -> RuleDecision:
    """Turn a grounded NLP result into a controlled decision.

    Never forces a category: contradictions and genuine ambiguity yield
    ``undetermined`` with the plausible categories listed as candidates.
    """
    warnings: list[ValidationWarning] = []
    candidates = _clean_candidates(emergency_type, candidate_types)
    undetermined = EmergencyType.UNDETERMINED
    supported_primary = [emergency_type] if emergency_type in SUPPORTED_EMERGENCIES else []

    if has_contradictory_observations(obs):
        warnings.append(ValidationWarning.CONTRADICTORY_OBSERVATIONS)
        return _clarify(
            undetermined,
            supported_primary + candidates,
            obs,
            FallbackReason.CONTRADICTORY_INFORMATION,
            warnings,
        )

    aligned = align_category_with_taxonomy(emergency_type, obs)
    if aligned is not emergency_type:
        warnings.append(ValidationWarning.CATEGORY_ALIGNED_WITH_OBSERVATIONS)
        emergency_type = aligned
        candidates = [c for c in candidates if c is not aligned]
        supported_primary = [aligned]

    if emergency_type in SUPPORTED_EMERGENCIES and not is_category_consistent(emergency_type, obs):
        warnings.append(ValidationWarning.CATEGORY_INCONSISTENT_WITH_OBSERVATIONS)
        return _clarify(
            undetermined,
            supported_primary + candidates,
            obs,
            FallbackReason.CONTRADICTORY_INFORMATION,
            warnings,
        )

    if not is_category_supported(emergency_type, obs):
        warnings.append(ValidationWarning.CATEGORY_UNSUPPORTED_BY_OBSERVATIONS)
        return _clarify(
            undetermined,
            supported_primary + candidates,
            obs,
            FallbackReason.INSUFFICIENT_INFORMATION,
            warnings,
        )

    if emergency_type is EmergencyType.OUT_OF_SCOPE:
        if candidates:
            return _clarify(undetermined, candidates, obs, FallbackReason.AMBIGUOUS_SITUATION, warnings)
        return RuleDecision(
            status=ClassificationStatus.OUT_OF_SCOPE,
            emergency_type=EmergencyType.OUT_OF_SCOPE,
            candidate_types=(),
            missing_information=(),
            fallback_reason=FallbackReason.UNSUPPORTED_SITUATION,
            warnings=tuple(warnings),
        )

    if emergency_type is undetermined:
        reason = FallbackReason.AMBIGUOUS_SITUATION if candidates else FallbackReason.INSUFFICIENT_INFORMATION
        return _clarify(undetermined, candidates, obs, reason, warnings)

    # Supported, consistent primary category.
    if candidates:
        pair = frozenset({emergency_type, *candidates})
        resolution = _RESOLVED_BY_CLARIFICATION.get(pair)
        if resolution is not None and obs.value_of(resolution[1]) == "unknown":
            kept = resolution[0]
            others = [c for c in pair if c is not kept]
            return _clarify(kept, others, obs, None, warnings)
        return _clarify(
            undetermined,
            [emergency_type, *candidates],
            obs,
            FallbackReason.AMBIGUOUS_SITUATION,
            warnings,
        )

    missing = missing_observations(emergency_type, obs)
    if missing:
        return _clarify(emergency_type, [], obs, None, warnings)
    return RuleDecision(
        status=ClassificationStatus.CLASSIFIED,
        emergency_type=emergency_type,
        candidate_types=(),
        missing_information=(),
        fallback_reason=None,
        warnings=tuple(warnings),
    )
