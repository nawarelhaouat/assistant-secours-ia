"""Controlled enumerations. The LLM can only ever select values from these sets."""

from __future__ import annotations

from enum import StrEnum


class EmergencyType(StrEnum):
    """Potential emergency category. A category is not a medical diagnosis."""

    CARDIAC_ARREST = "cardiac_arrest"
    CHOKING = "choking"
    EXTERNAL_BLEEDING = "external_bleeding"
    BURN = "burn"
    UNCONSCIOUSNESS = "unconsciousness"
    SUSPECTED_STROKE = "suspected_stroke"
    OUT_OF_SCOPE = "out_of_scope"
    UNDETERMINED = "undetermined"


SUPPORTED_EMERGENCIES: frozenset[EmergencyType] = frozenset(
    {
        EmergencyType.CARDIAC_ARREST,
        EmergencyType.CHOKING,
        EmergencyType.EXTERNAL_BLEEDING,
        EmergencyType.BURN,
        EmergencyType.UNCONSCIOUSNESS,
        EmergencyType.SUSPECTED_STROKE,
    }
)


class Consciousness(StrEnum):
    CONSCIOUS = "conscious"
    UNCONSCIOUS = "unconscious"
    UNKNOWN = "unknown"


class Breathing(StrEnum):
    NORMAL = "normal"
    ABNORMAL = "abnormal"
    ABSENT = "absent"
    UNKNOWN = "unknown"


class ExternalBleeding(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    UNKNOWN = "unknown"


class ReportedSign(StrEnum):
    """Controlled list of signs the extractor may report (each needs textual evidence)."""

    FALL = "fall"
    CHEST_PAIN = "chest_pain"
    UNABLE_TO_SPEAK_OR_COUGH = "unable_to_speak_or_cough"
    OBJECT_IN_AIRWAY = "object_in_airway"
    FACIAL_DROOP = "facial_droop"
    SPEECH_DIFFICULTY = "speech_difficulty"
    LIMB_WEAKNESS = "limb_weakness"
    BURN_INJURY = "burn_injury"
    WOUND = "wound"
    SEIZURE = "seizure"
    CYANOSIS = "cyanosis"
    PAIN = "pain"
    OTHER = "other"


class ObservationField(StrEnum):
    """Critical observation fields tracked by the business rules."""

    CONSCIOUSNESS = "consciousness"
    BREATHING = "breathing"
    EXTERNAL_BLEEDING = "external_bleeding"


class RequestLanguage(StrEnum):
    """Language of the message, accepted in requests."""

    FR = "fr"
    EN = "en"
    AR = "ar"
    DARIJA = "darija"
    AUTO = "auto"


class ResponseLanguage(StrEnum):
    """Language of the predefined texts returned to the user (the interface language)."""

    FR = "fr"
    EN = "en"
    AR = "ar"
    DARIJA = "darija"


class DetectedLanguage(StrEnum):
    """Language identifiers produced by detection."""

    FR = "fr"
    EN = "en"
    AR = "ar"
    DARIJA = "darija"
    MIXED = "mixed"
    UNKNOWN = "unknown"


class ClassificationStatus(StrEnum):
    CLASSIFIED = "classified"
    CLARIFICATION_REQUIRED = "clarification_required"
    OUT_OF_SCOPE = "out_of_scope"
    TECHNICAL_FAILURE = "technical_failure"


class FallbackReason(StrEnum):
    INSUFFICIENT_INFORMATION = "insufficient_information"
    AMBIGUOUS_SITUATION = "ambiguous_situation"
    CONTRADICTORY_INFORMATION = "contradictory_information"
    UNSUPPORTED_SITUATION = "unsupported_situation"
    INVALID_MODEL_OUTPUT = "invalid_model_output"
    INFERENCE_TIMEOUT = "inference_timeout"
    INFERENCE_UNAVAILABLE = "inference_unavailable"


class ValidationWarning(StrEnum):
    """Non-fatal notes produced by guardrails and business validation."""

    UNSUPPORTED_EVIDENCE_DISCARDED = "unsupported_evidence_discarded"
    INCIDENT_DESCRIPTION_DISCARDED = "incident_description_discarded"
    LOCATION_DISCARDED = "location_discarded"
    SIGN_DISCARDED = "sign_discarded"
    CATEGORY_INCONSISTENT_WITH_OBSERVATIONS = "category_inconsistent_with_observations"
    CATEGORY_UNSUPPORTED_BY_OBSERVATIONS = "category_unsupported_by_observations"
    CATEGORY_ALIGNED_WITH_OBSERVATIONS = "category_aligned_with_observations"
    CONTRADICTORY_OBSERVATIONS = "contradictory_observations"
    POSSIBLE_PROMPT_INJECTION = "possible_prompt_injection"
    LANGUAGE_MISMATCH = "language_mismatch"
