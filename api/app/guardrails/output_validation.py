"""Strict enforcement of the model output contract.

The raw model content is untrusted. It is accepted only if it is a single JSON
object that validates against ``ModelClassificationOutput`` (closed enumerations,
no extra fields, bounded sizes). Any deviation raises ``InvalidModelOutputError``
and the raw content is never propagated further.
"""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.exceptions import InvalidModelOutputError
from app.schemas.llm_output import ModelClassificationOutput


def parse_model_output(raw: str, max_chars: int) -> ModelClassificationOutput:
    return parse_strict(raw, max_chars, ModelClassificationOutput)


_Model = TypeVar("_Model", bound=BaseModel)


def parse_strict(raw: str, max_chars: int, contract: type[_Model]) -> _Model:
    if len(raw) > max_chars:
        raise InvalidModelOutputError("model output exceeds size limit")
    stripped = raw.strip()
    if not (stripped.startswith("{") and stripped.endswith("}")):
        raise InvalidModelOutputError("model output is not a single JSON object")
    try:
        return contract.model_validate_json(stripped, strict=True)
    except ValidationError as exc:
        # Only error types/locations are kept (never the raw content).
        summary = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}:{e['type']}" for e in exc.errors()[:5])
        raise InvalidModelOutputError(f"model output failed schema validation ({summary})") from None
