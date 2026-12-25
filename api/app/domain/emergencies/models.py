"""Validated domain result of the classification pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.emergencies.enums import (
    ClassificationStatus,
    DetectedLanguage,
    EmergencyType,
    FallbackReason,
    ObservationField,
    ResponseLanguage,
    ValidationWarning,
)
from app.schemas.observations import Observations


@dataclass(frozen=True)
class ClassificationOutcome:
    """Application-owned result. The public response is built only from this object."""

    status: ClassificationStatus
    language: DetectedLanguage
    emergency_type: EmergencyType
    observations: Observations
    requires_clarification: bool
    user_message: str
    prompt_version: str
    candidate_types: tuple[EmergencyType, ...] = ()
    missing_information: tuple[ObservationField, ...] = ()
    clarification_questions: tuple[str, ...] = ()
    fallback_reason: FallbackReason | None = None
    warnings: tuple[ValidationWarning, ...] = field(default_factory=tuple)
    # Language of user_message and clarification_questions.
    response_language: ResponseLanguage = ResponseLanguage.FR
