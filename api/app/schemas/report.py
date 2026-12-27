"""First aid report ("bilan secouriste"), built from the journal of a session.

Structure: PSE 04PR06 "Transmission du bilan" (p. 72): nature of the
intervention, state of the person, actions carried out, "concise, complète,
structurée, logique et présentée de façon chronologique". What the assistant
never asks (place, age, sex, history) is filled in by the user, in the browser only.

No LLM here: every text is predefined, quoted from the user, or a step title.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictStr

from app.domain.emergencies.enums import (
    DetectedLanguage,
    EmergencyType,
    ObservationField,
    ReportedSign,
    ResponseLanguage,
)
from app.domain.protocols.library import ProtocolLibrary
from app.domain.protocols.questions import QUESTIONS
from app.guardrails.fallback import content_language
from app.guardrails.guidance import Notice
from app.guardrails.report import FIELD_LABELS, SIGN_LABELS, value_label
from app.orchestration.journal import Kind, Origin
from app.orchestration.state import GuidanceState
from app.schemas.responses import DISCLAIMERS


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: StrictStr = Field(max_length=64)
    case: int | None = Field(default=None, ge=1, description="Default: the current case of the session.")
    response_language: ResponseLanguage | None = None


class ReportObservation(BaseModel):
    field: ObservationField
    label: str
    value: str
    value_label: str
    at: datetime | None = Field(description="Null when it was never reported.")
    origin: Origin | None = Field(description="'message': extracted by the LLM, to be checked.")


class ReportSign(BaseModel):
    sign: ReportedSign
    label: str
    at: datetime


class ReportAnswer(BaseModel):
    at: datetime
    question: str
    answer: str


class ReportStep(BaseModel):
    """A step with instructions. Displayed does not mean performed: see ``done_at``."""

    at: datetime = Field(description="When it was displayed.")
    title: str
    section_code: str
    done_at: datetime | None = Field(description="When the user pressed 'done'.")
    answer: ReportAnswer | None = Field(description="Answer to the question asked with this step.")


class ReportProtocol(BaseModel):
    at: datetime
    emergency_type: EmergencyType


class ReportMessage(BaseModel):
    at: datetime
    text: str


class ReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    case: int
    generated_at: datetime
    started_at: datetime = Field(description="First message of the user.")
    help_arrived_at: datetime | None
    protocols: list[ReportProtocol] = Field(description="Potential situations, in order; not a diagnosis.")
    observations: list[ReportObservation] = Field(description="Last known state, one entry per field.")
    history: list[ReportObservation] = Field(description="Every change of the observations, in order.")
    signs: list[ReportSign] = Field(description="Extracted from the messages by the LLM, to be checked.")
    answers: list[ReportAnswer] = Field(description="Answers that are not attached to a step.")
    steps: list[ReportStep]
    messages: list[ReportMessage] = Field(description="Exact words of the user.")
    disclaimer: str

    @classmethod
    def from_state(
        cls,
        state: GuidanceState,
        library: ProtocolLibrary,
        *,
        case: int,
        now: float,
        request_id: str,
        response_language: ResponseLanguage | None,
    ) -> ReportResponse:
        lang = content_language(DetectedLanguage(state["language"]), response_language)
        journal = [e for e in state["journal"] if e["case"] == case]
        history = [_observation(e, lang) for e in journal if e["kind"] == Kind.OBSERVATION]
        last = {o.field: o for o in history}
        steps, answers, protocols = _guidance(journal, library, lang)
        return cls(
            request_id=request_id,
            case=case,
            generated_at=_time(now),
            started_at=_time(journal[0]["at"]),
            help_arrived_at=next(
                (
                    _time(e["at"])
                    for e in journal
                    if e["kind"] == Kind.END and e["notice"] == Notice.COMPLETED
                ),
                None,
            ),
            protocols=protocols,
            observations=[last.get(f) or _never_reported(f, lang) for f in ObservationField],
            history=history,
            signs=[
                ReportSign(
                    sign=e["sign"], label=SIGN_LABELS[ReportedSign(e["sign"])][lang], at=_time(e["at"])
                )
                for e in journal
                if e["kind"] == Kind.SIGN
            ],
            answers=answers,
            steps=steps,
            messages=[
                ReportMessage(at=_time(e["at"]), text=e["text"]) for e in journal if e["kind"] == Kind.MESSAGE
            ],
            disclaimer=DISCLAIMERS[lang],
        )


def _time(at: float) -> datetime:
    return datetime.fromtimestamp(at, UTC)


def _observation(entry: dict[str, Any], lang: ResponseLanguage) -> ReportObservation:
    field, value, origin = entry["field"], entry["value"], Origin(entry["origin"])
    return ReportObservation(
        field=field,
        label=FIELD_LABELS[field][lang],
        value=value,
        value_label=value_label(field, value, from_message=origin is Origin.MESSAGE)[lang],
        at=_time(entry["at"]),
        origin=origin,
    )


def _never_reported(field: ObservationField, lang: ResponseLanguage) -> ReportObservation:
    return ReportObservation(
        field=field,
        label=FIELD_LABELS[field.value][lang],
        value="unknown",
        value_label=value_label(field.value, "unknown", from_message=False)[lang],
        at=None,
        origin=None,
    )


def _guidance(
    journal: list[dict[str, Any]], library: ProtocolLibrary, lang: ResponseLanguage
) -> tuple[list[ReportStep], list[ReportAnswer], list[ReportProtocol]]:
    steps: list[ReportStep] = []
    answers: list[ReportAnswer] = []
    protocols: list[ReportProtocol] = []
    shown: ReportStep | None = None  # None while a step without instructions is on the screen
    for entry in journal:
        at = _time(entry["at"])
        if entry["kind"] == Kind.STEP:
            category, _, step_id = entry["step"].partition("/")
            if not protocols or protocols[-1].emergency_type != category:
                protocols.append(ReportProtocol(at=at, emergency_type=EmergencyType(category)))
            step, protocol = library.step(category, step_id), library.get(category)
            assert protocol is not None  # noqa: S101 - the library has a protocol for each category
            shown = None
            if step.instructions:
                shown = ReportStep(
                    at=at,
                    title=step.title[lang],
                    section_code=protocol.section_code,
                    done_at=None,
                    answer=None,
                )
                steps.append(shown)
        # Clarifications (no step) are about the three observations: already in ``history``.
        elif entry["kind"] == Kind.ANSWER and entry["step"]:
            if entry["question"] is None:
                if shown:
                    shown.done_at = at
                continue
            question = QUESTIONS[entry["question"]]
            answer = ReportAnswer(
                at=at, question=question.text[lang], answer=question.choices[entry["choice"]][lang]
            )
            if shown:
                shown.answer = answer
            else:
                answers.append(answer)
    return steps, answers, protocols
