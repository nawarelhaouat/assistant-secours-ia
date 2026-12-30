"""Response of the guided mode, rendered from the session state in the requested language."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.conversation import FactName, FactStatus
from app.domain.emergencies.enums import (
    DetectedLanguage,
    EmergencyType,
    FallbackReason,
    ResponseLanguage,
    ValidationWarning,
)
from app.domain.protocols.adaptation import SituationEvent, available_events
from app.domain.protocols.library import ProtocolLibrary
from app.domain.protocols.questions import Texts
from app.guardrails.fallback import content_language
from app.guardrails.guidance import EVENT_LABELS, NOTICES, REMINDERS, Notice, Reminder
from app.orchestration.assistance import ProtocolStatus
from app.orchestration.guidance import current_prompt
from app.orchestration.state import GuidanceState, Phase
from app.schemas.responses import (
    DISCLAIMERS,
    PROTOCOL_NOTICES,
    ProtocolResponse,
    SourceReference,
)


class ChoiceResponse(BaseModel):
    id: str
    label: str


class PromptResponse(BaseModel):
    """What the user can answer now. No choices: free text is expected."""

    id: str
    question: str | None = Field(description="Predefined question; null when only 'done' is expected.")
    choices: list[ChoiceResponse]


class SourceSection(BaseModel):
    source_title: str
    section_code: str
    section_title: str
    page_start: int
    page_end: int


class TechniqueResponse(BaseModel):
    title: str
    instructions: list[str]


class QuotedSection(BaseModel):
    source: SourceSection
    lines: list[str] = Field(description="Exact quotes of the source, in French.")


class StepResponse(BaseModel):
    id: str
    number: int = Field(description="Position in this guidance, from 1.")
    title: str = Field(description="Short label written by the team, in the response language.")
    instructions: list[str] = Field(
        description="Written by the team from the quotes, in the response language."
    )
    techniques: list[TechniqueResponse]
    source: SourceSection
    quotes: list[QuotedSection] = Field(description="What the instructions were written from.")
    is_final: bool


class EventResponse(BaseModel):
    id: SituationEvent
    label: str


class ReplyResponse(BaseModel):
    """Answer to a question of the user. It never changes the step."""

    lines: list[str]
    reworded: bool = Field(
        description="True: written by the LLM from the quoted sources, and checked. "
        "False: validated wording, or an exact quote."
    )
    reminder: str | None = Field(description="Who to ask when in doubt.")
    sources: list[QuotedSection]


class FactResponse(BaseModel):
    value: str
    status: FactStatus


class GuidanceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    session_id: str
    case: int = Field(description="Increases when a new situation starts in the same session.")
    phase: Phase
    language: DetectedLanguage
    emergency_type: EmergencyType = Field(description="Potential emergency category (not a diagnosis).")
    changed_from: EmergencyType | None = Field(description="Protocol left because the situation changed.")
    notice: Notice
    user_message: str = Field(description="Predefined application message.")
    reply: ReplyResponse | None = Field(description="Answer to the question asked in the message.")
    step: StepResponse | None
    prompt: PromptResponse | None
    events: list[EventResponse] = Field(description="Changes of situation that can be reported now.")
    observations: dict[str, str]
    facts: dict[FactName, FactResponse] = Field(
        description="What is known about the victim and the place. A missing fact is unknown."
    )
    fallback_reason: FallbackReason | None
    warnings: list[ValidationWarning]
    protocol_status: ProtocolStatus
    protocol: ProtocolResponse | None = Field(
        description="Complete fiche, verbatim, returned once when a protocol starts."
    )
    sources: list[SourceReference]
    disclaimer: str

    @classmethod
    def from_state(
        cls,
        state: GuidanceState,
        library: ProtocolLibrary,
        *,
        session_id: str,
        request_id: str,
        response_language: ResponseLanguage | None,
    ) -> GuidanceResponse:
        language = DetectedLanguage(state["language"])
        lang = content_language(language, response_language)
        notice = Notice(state["notice"] or Notice.NEXT_STEP)
        guided = state["phase"] == Phase.GUIDANCE
        prompt = current_prompt(state, library)
        fiche = state["fiche"]
        return cls(
            request_id=request_id,
            session_id=session_id,
            case=state["case"],
            phase=Phase(state["phase"]),
            language=language,
            emergency_type=EmergencyType(state["category"]),
            changed_from=EmergencyType(state["changed_from"]) if state["changed_from"] else None,
            notice=notice,
            user_message=NOTICES[notice][lang],
            reply=_reply(state["reply"], lang) if state["reply"] else None,
            step=_step(state, library, lang) if guided else None,
            prompt=PromptResponse(
                id=prompt.id,
                question=prompt.text[lang] if prompt.text else None,
                choices=_choices(prompt.choices, lang),
            )
            if prompt
            else None,
            events=[
                EventResponse(id=e, label=EVENT_LABELS[e][lang])
                for e in available_events(state["protocol"] or "")
            ]
            if guided
            else [],
            observations=state["observations"],
            facts={
                FactName(name): FactResponse(value=f["value"], status=FactStatus(f["status"]))
                for name, f in state["facts"].items()
            },
            fallback_reason=(FallbackReason(state["fallback_reason"]) if state["fallback_reason"] else None),
            warnings=[ValidationWarning(w) for w in state["warnings"]],
            protocol_status=ProtocolStatus(state["protocol_status"]),
            protocol=_fiche(fiche, lang) if fiche else None,
            sources=[
                SourceReference(
                    **{k: p[k] for k in SourceReference.model_fields if k != "score"},
                    score=round(p["score"], 4),
                )
                for p in state["passages"]
            ],
            disclaimer=DISCLAIMERS[lang],
        )


def _reply(reply: dict[str, Any], lang: ResponseLanguage) -> ReplyResponse:
    return ReplyResponse(
        lines=reply["lines"],
        reworded=reply["reworded"],
        reminder=REMINDERS[Reminder(reply["reminder"])][lang] if reply["reminder"] else None,
        sources=[
            QuotedSection(
                source=SourceSection(**{k: s[k] for k in SourceSection.model_fields}), lines=s["quotes"]
            )
            for s in reply["sources"]
        ],
    )


def _choices(choices: Any, lang: ResponseLanguage) -> list[ChoiceResponse]:
    texts: dict[str, Texts] = dict(choices)
    return [ChoiceResponse(id=choice, label=label[lang]) for choice, label in texts.items()]


def _step(state: GuidanceState, library: ProtocolLibrary, lang: ResponseLanguage) -> StepResponse:
    protocol = library.get(state["protocol"] or "")
    assert protocol is not None  # noqa: S101 - guidance phase always has a protocol
    step = library.step(protocol.category.value, state["step"] or "")
    title = protocol.source_title
    source = SourceSection(
        source_title=title,
        section_code=protocol.section_code,
        section_title=protocol.section_title,
        page_start=protocol.page_start,
        page_end=protocol.page_end,
    )
    return StepResponse(
        id=f"{protocol.category.value}/{step.id}",
        number=state["step_count"],
        title=step.title[lang],
        instructions=list(step.text.get(lang, ())),
        techniques=[
            TechniqueResponse(title=t.title[lang], instructions=list(t.text[lang])) for t in step.techniques
        ],
        source=source,
        quotes=[
            QuotedSection(source=source, lines=list(step.instructions)),
            *(
                QuotedSection(
                    source=SourceSection(
                        source_title=title, **t.model_dump(include=set(SourceSection.model_fields))
                    ),
                    lines=list(t.instructions),
                )
                for t in step.techniques
            ),
        ]
        if step.instructions
        else [],
        is_final=step.is_final,
    )


def _fiche(fiche: dict[str, Any], lang: ResponseLanguage) -> ProtocolResponse:
    fields = {k: fiche[k] for k in ProtocolResponse.model_fields if k != "notice"}
    return ProtocolResponse(**fields, notice=PROTOCOL_NOTICES[lang])
