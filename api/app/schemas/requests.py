"""Public request schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator, model_validator

from app.domain.emergencies.enums import RequestLanguage, ResponseLanguage
from app.domain.protocols.adaptation import SituationEvent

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


class GuidanceAnswer(BaseModel):
    """Answer to the prompt of the previous response."""

    model_config = ConfigDict(extra="forbid")

    prompt_id: StrictStr = Field(max_length=120)
    choice: StrictStr = Field(max_length=40)


class GuidanceRequest(BaseModel):
    """One turn of the guided mode: a message, an answer or a change of situation."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"message": "Il saigne beaucoup du bras, il est conscient."},
                {
                    "session_id": "4f0c...",
                    "answer": {"prompt_id": "step:external_bleeding/site:1", "choice": "wound"},
                },
                {"session_id": "4f0c...", "event": "unresponsive"},
            ]
        },
    )

    session_id: StrictStr | None = Field(
        default=None, max_length=64, description="Omit it to start a session with a first message."
    )
    message: StrictStr | None = Field(default=None, max_length=HARD_MESSAGE_LIMIT)
    answer: GuidanceAnswer | None = None
    event: SituationEvent | None = Field(default=None, description="Change of the situation.")
    language: RequestLanguage = RequestLanguage.AUTO
    response_language: ResponseLanguage | None = None

    @model_validator(mode="after")
    def _one_input(self) -> GuidanceRequest:
        if sum(value is not None for value in (self.message, self.answer, self.event)) != 1:
            raise ValueError("send exactly one of message, answer or event")
        if self.session_id is None and self.message is None:
            raise ValueError("a session starts with a message")
        return self
