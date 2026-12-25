"""Public request schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.domain.emergencies.enums import RequestLanguage, ResponseLanguage

# Hard upper bound applied at schema level. The operational limit
# (MAX_MESSAGE_LENGTH) is enforced by the input guardrail.
HARD_MESSAGE_LIMIT = 10_000


class ClassificationRequest(BaseModel):
    """Natural language description of a (simulated) emergency situation."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"message": "Une personne est tombée et ne répond plus.", "language": "fr"},
                {"message": "طاح وما كيجاوبش", "language": "auto"},
            ]
        },
    )

    message: StrictStr = Field(
        max_length=HARD_MESSAGE_LIMIT,
        description="Free-text description written by the user.",
    )
    language: RequestLanguage = Field(
        default=RequestLanguage.AUTO,
        description="Language of the message: fr, en, ar, darija or auto (detection).",
    )
    response_language: ResponseLanguage | None = Field(
        default=None,
        description=(
            "Language of the predefined texts in the response: fr, en, ar or darija. "
            "By default they follow the language of the message."
        ),
    )

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be empty or whitespace only")
        return value
