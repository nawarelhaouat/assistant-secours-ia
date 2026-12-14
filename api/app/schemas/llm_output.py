"""Contract for the (untrusted) structured output requested from the LLM.

The model output is parsed against this schema with ``extra="forbid"`` and
controlled enumerations: any unknown field or value invalidates the whole output.
There is deliberately no free-text "answer", "advice" or "confidence" field.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.emergencies.enums import (
    Breathing,
    Consciousness,
    DetectedLanguage,
    EmergencyType,
    ExternalBleeding,
    ReportedSign,
)


def _evidence() -> Any:
    return Field(max_length=300, description="Verbatim excerpt of the message, or null.")


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConsciousnessFinding(_StrictModel):
    value: Consciousness
    evidence: str | None = _evidence()


class BreathingFinding(_StrictModel):
    value: Breathing
    evidence: str | None = _evidence()


class BleedingFinding(_StrictModel):
    value: ExternalBleeding
    evidence: str | None = _evidence()


class SignFinding(_StrictModel):
    sign: ReportedSign
    evidence: str = Field(min_length=1, max_length=300)


class ModelClassificationOutput(_StrictModel):
    """Everything the model is allowed to return. All fields are required."""

    language: DetectedLanguage
    emergency_type: EmergencyType
    candidate_types: list[EmergencyType] = Field(max_length=3)
    consciousness: ConsciousnessFinding
    breathing: BreathingFinding
    external_bleeding: BleedingFinding
    reported_signs: list[SignFinding] = Field(max_length=8)
    incident_description: str | None = Field(max_length=300)
    victim_count: int | None = Field(ge=1, le=100)
    location: str | None = Field(max_length=200)


def _inline_refs(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            name = node["$ref"].split("/")[-1]
            return _inline_refs(defs[name], defs)
        return {k: _inline_refs(v, defs) for k, v in node.items() if k not in {"$defs", "title"}}
    if isinstance(node, list):
        return [_inline_refs(item, defs) for item in node]
    return node


def model_output_json_schema() -> dict[str, Any]:
    """JSON schema passed to Ollama's ``format`` parameter (refs inlined for grammar support)."""
    schema = ModelClassificationOutput.model_json_schema()
    return _inline_refs(schema, schema.get("$defs", {}))
