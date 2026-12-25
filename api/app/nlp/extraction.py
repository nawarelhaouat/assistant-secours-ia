"""Grounding of extracted observations in the original message.

The model must quote the message to justify every known critical observation,
sign and free-text field. Anything that cannot be found verbatim (after light
normalization) in the message is discarded: an unsupported observation becomes
``unknown``, it is never kept as a model assumption.
"""

from __future__ import annotations

import re
import unicodedata

from app.domain.emergencies.enums import (
    Breathing,
    Consciousness,
    ExternalBleeding,
    ObservationField,
    ValidationWarning,
)
from app.schemas.llm_output import ModelClassificationOutput
from app.schemas.observations import Observations, ReportedSignObservation

_ARABIC_MARKS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ALEF_VARIANTS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي"})
_NON_WORD = re.compile(r"[^\w\s']", re.UNICODE)
_SPACES = re.compile(r"\s+")

_NUMBER_WORDS: dict[int, tuple[str, ...]] = {
    1: (
        "un homme",
        "une femme",
        "une personne",
        "un enfant",
        "quelqu'un",
        "شخص",
        "رجل",
        "امرأة",
        "واحد",
        "wa7ed",
        "wahed",
        "one person",
        "someone",
        "a man",
        "a woman",
        "a child",
    ),
    2: ("deux", "two", "2", "اثنان", "اثنين", "جوج", "زوج", "jouj", "jooj", "zouj"),
    3: ("trois", "three", "3", "ثلاثة", "ثلاث", "تلاتة", "تلاثة", "tlata", "tlate"),
    4: ("quatre", "four", "4", "أربعة", "اربعة", "ربعة", "reb3a", "rb3a"),
    5: ("cinq", "five", "5", "خمسة", "خمسه", "khamsa"),
}


def normalize_for_matching(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).casefold()
    value = _ARABIC_MARKS.sub("", value).translate(_ALEF_VARIANTS)
    value = value.replace("’", "'").replace("‘", "'")
    value = _NON_WORD.sub(" ", value)
    return _SPACES.sub(" ", value).strip()


def is_grounded(excerpt: str | None, message: str) -> bool:
    """True when ``excerpt`` appears (normalized) in ``message``."""
    if not excerpt:
        return False
    needle = normalize_for_matching(excerpt)
    if len(needle) < 2:
        return False
    return needle in normalize_for_matching(message)


def _victim_count_grounded(count: int, message: str) -> bool:
    normalized = f" {normalize_for_matching(message)} "
    if re.search(rf"(?<!\d){count}(?!\d)", normalized):
        return True
    return any(f" {normalize_for_matching(w)} " in normalized for w in _NUMBER_WORDS.get(count, ()))


def ground_observations(
    output: ModelClassificationOutput, message: str
) -> tuple[Observations, tuple[ValidationWarning, ...]]:
    """Keep only observations supported by verbatim evidence from ``message``."""
    warnings: list[ValidationWarning] = []
    evidence: dict[ObservationField, str] = {}

    def keep(field: ObservationField, value: str, excerpt: str | None) -> bool:
        if value == "unknown":
            return False
        if is_grounded(excerpt, message):
            evidence[field] = (excerpt or "").strip()
            return True
        warnings.append(ValidationWarning.UNSUPPORTED_EVIDENCE_DISCARDED)
        return False

    consciousness = (
        output.consciousness.value
        if keep(ObservationField.CONSCIOUSNESS, output.consciousness.value, output.consciousness.evidence)
        else Consciousness.UNKNOWN
    )
    breathing = (
        output.breathing.value
        if keep(ObservationField.BREATHING, output.breathing.value, output.breathing.evidence)
        else Breathing.UNKNOWN
    )
    bleeding = (
        output.external_bleeding.value
        if keep(
            ObservationField.EXTERNAL_BLEEDING,
            output.external_bleeding.value,
            output.external_bleeding.evidence,
        )
        else ExternalBleeding.UNKNOWN
    )

    signs: list[ReportedSignObservation] = []
    for finding in output.reported_signs:
        if not is_grounded(finding.evidence, message):
            warnings.append(ValidationWarning.SIGN_DISCARDED)
            continue
        if all(s.sign is not finding.sign for s in signs):
            signs.append(ReportedSignObservation(sign=finding.sign, evidence=finding.evidence.strip()))

    description = output.incident_description
    if description is not None and not is_grounded(description, message):
        warnings.append(ValidationWarning.INCIDENT_DESCRIPTION_DISCARDED)
        description = None

    location = output.location
    if location is not None and not is_grounded(location, message):
        warnings.append(ValidationWarning.LOCATION_DISCARDED)
        location = None

    victim_count = output.victim_count
    if victim_count is not None and not _victim_count_grounded(victim_count, message):
        victim_count = None

    observations = Observations(
        consciousness=consciousness,
        breathing=breathing,
        external_bleeding=bleeding,
        incident_description=description.strip() if description else None,
        victim_count=victim_count,
        location=location.strip() if location else None,
        reported_signs=signs,
        evidence=evidence,
    )
    return observations, tuple(dict.fromkeys(warnings))
