"""Validated observation objects shared by the domain layer and the public API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.domain.emergencies.enums import (
    Breathing,
    Consciousness,
    ExternalBleeding,
    ObservationField,
    ReportedSign,
)


class ReportedSignObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sign: ReportedSign
    evidence: str = Field(description="Verbatim excerpt of the user's message supporting the sign.")


class Observations(BaseModel):
    """Observations grounded in the user's message.

    ``unknown`` means "not reported"; it is never interpreted as a negative finding.
    Free-text fields are verbatim excerpts of the user's message, never model prose.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    consciousness: Consciousness = Consciousness.UNKNOWN
    breathing: Breathing = Breathing.UNKNOWN
    external_bleeding: ExternalBleeding = ExternalBleeding.UNKNOWN
    incident_description: str | None = None
    victim_count: int | None = Field(default=None, ge=1, le=100)
    location: str | None = None
    reported_signs: list[ReportedSignObservation] = Field(default_factory=list)
    evidence: dict[ObservationField, str] = Field(
        default_factory=dict,
        description="Verbatim excerpt supporting each known critical observation.",
    )

    def value_of(self, field: ObservationField) -> str:
        return str(getattr(self, field.value))
