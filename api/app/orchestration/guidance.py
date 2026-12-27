"""Guided mode: the LangGraph workflow that leads the user step by step.

One HTTP request is one run of the graph; the checkpointer restores the state
of the session before it and saves it after::

    START --(message)--> understand --> clarify | adapt | fallback
          --(answer)---> answer     --> clarify | adapt | navigate
          --(event)----> adapt      --> interpret | navigate
    interpret --> answer (the message answers the question) | navigate | END
    clarify  --> END (question asked) | navigate (protocol found) | fallback
    navigate --> END (step shown)     | retrieve (new protocol: full fiche)

Every path goes through ``record`` before END: it writes the turn in the
journal, from which the first aid report is built.

The LLM is only called for a typed message: ``understand`` classifies it and
extracts observations, then ``AnswerReader`` finds which fixed answer of a
question it gives, when plain keywords do not. Every branch is a rule in code, every text is predefined
or quoted from a reference document.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.core.exceptions import InputRejectedError
from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    Breathing,
    ClassificationStatus,
    Consciousness,
    EmergencyType,
    FallbackReason,
    ObservationField,
    ReportedSign,
    RequestLanguage,
)
from app.domain.protocols.adaptation import (
    SituationEvent,
    adapt_to_event,
    adapt_to_report,
    available_events,
)
from app.domain.protocols.clarification import (
    ANSWER_VALUES,
    GENERAL,
    Ask,
    Start,
    breathing_is_bad,
    decide_next,
)
from app.domain.protocols.library import ProtocolLibrary
from app.domain.protocols.models import DONE, Step
from app.domain.protocols.questions import CHOICE_LABELS, NO, QUESTIONS, YES, Texts
from app.guardrails.guidance import (
    CLARIFICATION_CHOICES,
    CLARIFICATION_TEXTS,
    SIMPLER_CLARIFICATIONS,
    Notice,
    fallback_notice,
)
from app.guardrails.input_validation import prepare_input
from app.nlp.answers import AnswerReader
from app.nlp.extraction import is_grounded
from app.nlp.keywords import (
    bleeding_controlled,
    find_answer,
    find_correction,
    is_limb,
    leading_yes_no,
    says_help_arrived,
)
from app.nlp.replies import read_reply
from app.nlp.service import ClassificationService
from app.orchestration.assistance import ProtocolStatus, fetch_protocol
from app.orchestration.journal import MAX_ENTRIES, empty_record, turn_entries
from app.orchestration.sessions import SessionStore
from app.orchestration.state import (
    GuidanceState,
    Phase,
    new_journal,
    new_situation,
    new_turn,
    to_observations,
)
from app.retrieval.retriever import ProtocolRetriever

logger = logging.getLogger(__name__)

_C = ObservationField.CONSCIOUSNESS.value
_B = ObservationField.BREATHING.value
_X = ObservationField.EXTERNAL_BLEEDING.value
# Answers accepted from what the user wrote before the question was asked. Where one
# answer is less cautious than the others, it is not accepted: the question is asked.
_KNOWN_EARLY: Mapping[str, frozenset[str]] = {
    "bleeding_site": frozenset({"wound", "nose", "orifice"}),
    "vomits_blood": frozenset({YES}),
    "burn_cause": frozenset({"heat", "electricity", "chemical"}),
    "burn_severe": frozenset({YES}),
    "able_to_cough": frozenset({YES, NO}),
    "helper_present": frozenset({YES, NO}),
    "trauma_or_unknown_cause": frozenset({YES}),
    # An adult may be pregnant or obese: only a child or a baby settles the technique.
    "compression_type": frozenset({"infant", "cannot_encircle"}),
}
# About the emergency itself: what was said of a previous one does not answer them.
_ABOUT_THIS_EMERGENCY = frozenset(
    {"bleeding_site", "vomits_blood", "burn_cause", "burn_severe", "able_to_cough"}
)
# The LLM tends to see an answer to these in unrelated words: keywords only, until they are asked.
_NOT_READ_EARLY_BY_LLM = frozenset({"helper_present"})
_HURT = frozenset({EmergencyType.EXTERNAL_BLEEDING, EmergencyType.BURN, EmergencyType.CHOKING})
# "no, it's his nose": the first question of these protocols can be corrected later.
_CORRECTABLE = {
    EmergencyType.EXTERNAL_BLEEDING.value: ("bleeding_site", "site"),
    EmergencyType.BURN.value: ("burn_cause", "cause"),
}
_MAX_JUMPS = 10  # steps skipped in a row; the protocols need two at most


@dataclass(frozen=True)
class Prompt:
    """What the user can answer now. ``id`` changes at every step, so a late click is recognised."""

    id: str
    text: Texts | None  # None: nothing asked, only "done"
    choices: Mapping[str, Texts]


def current_prompt(state: GuidanceState, library: ProtocolLibrary) -> Prompt | None:
    if state["phase"] == Phase.CLARIFICATION:
        name = state["question"] or GENERAL
        choices = {} if name == GENERAL else CLARIFICATION_CHOICES
        prompt_id = f"clarification:{name}"
        texts = SIMPLER_CLARIFICATIONS if state["missed"] == prompt_id else CLARIFICATION_TEXTS
        return Prompt(prompt_id, texts[name], choices)
    if state["phase"] != Phase.GUIDANCE:
        return None
    if state["recheck"]:
        name = state["recheck"]
        return Prompt(
            f"recheck:{name}:{state['step_count']}", CLARIFICATION_TEXTS[name], CLARIFICATION_CHOICES
        )
    step = library.step(state["protocol"] or "", state["step"] or "")
    if step.is_final:
        return None
    prompt_id = f"step:{state['protocol']}/{step.id}:{state['step_count']}"
    if step.question is None:
        return Prompt(prompt_id, None, {DONE: CHOICE_LABELS[DONE]})
    question = QUESTIONS[step.question]
    text = question.simpler if state["missed"] == prompt_id and question.simpler else question.text
    return Prompt(prompt_id, text, question.choices)


class GuidanceService:
    def __init__(
        self,
        classification: ClassificationService,
        retriever: ProtocolRetriever | None,
        library: ProtocolLibrary,
        sessions: SessionStore,
        *,
        reader: AnswerReader,
        max_message_length: int,
        retrieval_timeout_s: float = 10.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._classification = classification
        self._retriever = retriever
        self.library = library
        self._sessions = sessions
        self._reader = reader
        self._max_length = max_message_length
        self._retrieval_timeout_s = retrieval_timeout_s
        self._clock = clock
        self.graph = self._build()

    def _build(self):  # type: ignore[no-untyped-def]
        graph = StateGraph(GuidanceState)
        graph.add_node("understand", self._understand)
        graph.add_node("answer", self._answer)
        graph.add_node("clarify", self._clarify)
        graph.add_node("adapt", self._adapt)
        graph.add_node("interpret", self._interpret)
        graph.add_node("navigate", self._navigate)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("fallback", self._fallback)
        graph.add_node("record", self._record)
        graph.add_conditional_edges(START, self._first_node, ["understand", "answer", "adapt"])
        for node, targets in {
            "understand": ["clarify", "adapt", "fallback", END],
            "answer": ["clarify", "adapt", "navigate", END],
            "clarify": ["navigate", "fallback", END],
            "adapt": ["interpret", "navigate", END],
            "interpret": ["answer", "navigate", END],
            "navigate": ["retrieve", END],
        }.items():
            paths = {t: "record" if t == END else t for t in targets}
            graph.add_conditional_edges(node, lambda state: state["route"], paths)
        graph.add_edge("retrieve", "record")
        graph.add_edge("fallback", "record")
        graph.add_edge("record", END)
        return graph.compile(checkpointer=self._sessions.checkpointer)

    # ------------------------------------------------------------------ entry points

    async def start(self, message: str, language: RequestLanguage) -> tuple[str, GuidanceState]:
        """Open a session with a first description."""
        received = self._clock()
        text = prepare_input(message, self._max_length).text
        session_id = self._sessions.create()
        async with self._sessions.use(session_id):
            turn = new_turn(text=text, message_language=language.value, at=received)
            return session_id, await self._run(session_id, {**new_situation(), **new_journal(), **turn})

    async def send_message(self, session_id: str, message: str, language: RequestLanguage) -> GuidanceState:
        received = self._clock()
        text = prepare_input(message, self._max_length).text
        async with self._sessions.use(session_id):
            state = await self._state(session_id)
            if state["phase"] == Phase.GUIDANCE and says_help_arrived(text):
                arrived = new_turn(event=SituationEvent.HELP_ARRIVED.value, at=received)
                return await self._run(session_id, arrived)
            prompt = current_prompt(state, self.library)
            choice = read_reply(text, prompt.choices) if prompt else None
            turn = (
                new_turn(choice=choice, at=received)
                if choice
                else new_turn(text=text, message_language=language.value, at=received)
            )
            return await self._run(session_id, turn)

    async def send_choice(self, session_id: str, prompt_id: str, choice: str) -> GuidanceState:
        """Answer a prompt. A late or repeated click returns the current state unchanged."""
        async with self._sessions.use(session_id):
            state = await self._state(session_id)
            prompt = current_prompt(state, self.library)
            if prompt is None or prompt.id != prompt_id:
                return state
            if choice not in prompt.choices:
                raise InputRejectedError("invalid_choice", "This choice is not offered by the question.")
            return await self._run(session_id, new_turn(choice=choice, at=self._clock()))

    async def send_event(self, session_id: str, event: SituationEvent) -> GuidanceState:
        async with self._sessions.use(session_id):
            state = await self._state(session_id)
            if state["phase"] != Phase.GUIDANCE or event not in available_events(state["protocol"] or ""):
                return state
            return await self._run(session_id, new_turn(event=event.value, at=self._clock()))

    async def read(self, session_id: str) -> GuidanceState:
        """State of a session, journal included, without running a turn."""
        async with self._sessions.use(session_id):
            return await self._state(session_id)

    async def _state(self, session_id: str) -> GuidanceState:
        snapshot = await self.graph.aget_state({"configurable": {"thread_id": session_id}})
        return snapshot.values

    async def _run(self, session_id: str, turn: GuidanceState) -> GuidanceState:
        config: RunnableConfig = {"configurable": {"thread_id": session_id}}
        # "exit": one checkpoint per turn instead of one per node.
        state = await self.graph.ainvoke(turn, config, durability="exit")
        logger.info(
            "guidance_turn",
            extra={
                "phase": state["phase"],
                "protocol": state["protocol"],
                "step": state["step"],
                "notice": state["notice"],
                "fallback_reason": state["fallback_reason"],
            },
        )
        return state

    # ------------------------------------------------------------------ nodes

    @staticmethod
    def _first_node(state: GuidanceState) -> str:
        if state["event"]:
            return "adapt"
        return "answer" if state["choice"] else "understand"

    async def _understand(self, state: GuidanceState) -> GuidanceState:
        """Classify the message (LLM) and merge what it says into the state."""
        text = state["text"] or ""
        phase = state["phase"]
        if phase in {Phase.COMPLETED, Phase.STOPPED}:
            state = {**state, **new_situation()}
        guided = phase == Phase.GUIDANCE
        description = f"{state['description']}\n{text}".strip()[-self._max_length :]
        # While clarifying, an answer only makes sense with the description before it.
        outcome = await self._classification.classify(
            text if guided else description, RequestLanguage(state["message_language"])
        )
        base: GuidanceState = {
            "description": description,
            "language": outcome.language.value,
            "warnings": [w.value for w in outcome.warnings],
        }
        if phase in {Phase.COMPLETED, Phase.STOPPED}:
            base["case"], base["recorded"] = state["case"] + 1, empty_record()
        if outcome.status is ClassificationStatus.TECHNICAL_FAILURE:
            reason = outcome.fallback_reason or FallbackReason.INFERENCE_UNAVAILABLE
            base["fallback_reason"] = reason.value
            if guided:
                return {**base, "notice": Notice.ANALYSIS_FAILED.value, "route": END}
            if phase == Phase.CLARIFICATION:  # the question stays, its buttons need no LLM
                return {**base, "notice": fallback_notice(reason).value, "route": END}
            return {**base, "route": "fallback"}

        found = outcome.observations
        signs = list(dict.fromkeys([*state["signs"], *(s.sign.value for s in found.reported_signs)]))
        if guided:
            return {
                **base,
                "signs": signs,
                "reported": {f.value: found.value_of(f) for f in ObservationField},
                "reported_signs": [s.sign.value for s in found.reported_signs],
                "reported_category": outcome.emergency_type.value,
                "noted": bool(found.reported_signs)
                or any(found.value_of(f) != "unknown" for f in ObservationField),
                "route": "adapt",
            }

        observations = dict(state["observations"])
        for field in ObservationField:
            value = found.value_of(field)
            # What the user answered stays, unless this very message says otherwise.
            fresh = is_grounded(found.evidence.get(field), text)
            if value != "unknown" and (observations[field.value] == "unknown" or fresh):
                observations[field.value] = value
        # "She is crying", "he is talking to me": enough not to ask whether a hurt person responds.
        if observations[_C] == "unknown" and outcome.emergency_type in _HURT and find_answer(_C, text) == YES:
            observations[_C] = Consciousness.CONSCIOUS.value
        question = state["question"]
        asked, missed = state["asked"], None
        if question:
            understood = question == GENERAL or observations[question] != "unknown"
            # A choking person who cannot speak may well be conscious: that is not an answer.
            unclear = question == _C and any(
                s.sign is ReportedSign.UNABLE_TO_SPEAK_OR_COUGH for s in found.reported_signs
            )
            if not understood and not unclear and (choice := await self._read_vital(question, text)):
                observations[question] = str(ANSWER_VALUES[ObservationField(question)][choice])
                understood = True
            prompt_id = f"clarification:{question}"
            if understood or state["missed"] == prompt_id:
                asked = [*asked, question]
            else:  # asked again once, in plainer words
                missed = prompt_id
        return {
            **new_situation(),
            **base,
            "missed": missed,
            "noted": any(is_grounded(found.evidence.get(f), text) for f in ObservationField)
            or signs != state["signs"],
            "category": outcome.emergency_type.value,
            "candidates": [c.value for c in outcome.candidate_types],
            "contradictory": outcome.fallback_reason is FallbackReason.CONTRADICTORY_INFORMATION,
            "observations": observations,
            "signs": signs,
            "asked": asked,
            "route": "clarify",
        }

    def _answer(self, state: GuidanceState) -> GuidanceState:
        """Apply a predefined answer (button, or a short reply such as "oui")."""
        choice = state["choice"] or ""
        if state["phase"] == Phase.CLARIFICATION:
            name = state["question"] or GENERAL
            value = ANSWER_VALUES[ObservationField(name)][choice]
            return {
                "answered": {"step": None, "question": name, "choice": choice},
                "observations": {**state["observations"], name: str(value)},
                "asked": [*state["asked"], name],
                "route": "clarify",
            }
        if state["recheck"]:
            answered = {"step": None, "question": state["recheck"], "choice": choice}
            if choice == NO:
                return {"answered": answered, "route": "adapt"}
            return {"answered": answered, "recheck": None, "notice": Notice.WORSENED.value, "route": END}

        step = self._current_step(state)
        update: GuidanceState = {
            "answered": {
                "step": f"{state['protocol']}/{step.id}",
                "question": step.question,
                "choice": choice,
            },
            "target": self._target(step.next[choice], state["protocol"] or ""),
            "route": "navigate",
        }
        if step.question:
            question = QUESTIONS[step.question]
            if question.field is not None:
                value = ANSWER_VALUES[question.field][choice]
                update["observations"] = {**state["observations"], question.field.value: str(value)}
            if question.asked_once:
                update["answers"] = {**state["answers"], step.question: choice}
        return update

    def _clarify(self, state: GuidanceState) -> GuidanceState:
        """Ask the next predefined question, or choose the protocol."""
        decision = decide_next(
            EmergencyType(state["category"]),
            [EmergencyType(c) for c in state["candidates"]],
            to_observations(state),
            asked=state["asked"],
            contradictory=state["contradictory"],
        )
        if isinstance(decision, Ask):
            confirming = state["contradictory"] and decision.question in {_C, _B}
            again = state["missed"] == f"clarification:{decision.question}"
            notice = Notice.CONTRADICTION if confirming else Notice.QUESTION
            if again:
                notice = Notice.NOTED if state["noted"] else Notice.NOT_UNDERSTOOD
            return {
                "phase": Phase.CLARIFICATION.value,
                "question": decision.question,
                "missed": state["missed"] if again else None,
                "notice": notice.value,
                "route": END,
            }
        if isinstance(decision, Start):
            return {"target": self._target(decision.category.value, ""), "route": "navigate"}
        return {"fallback_reason": decision.reason.value, "route": "fallback"}

    def _adapt(self, state: GuidanceState) -> GuidanceState:
        """The situation changed (button or message): keep the step or change protocol."""
        protocol = state["protocol"] or ""
        if state["event"] == SituationEvent.HELP_ARRIVED:
            return {
                **new_situation(),
                "phase": Phase.COMPLETED.value,
                "category": protocol,
                "notice": Notice.COMPLETED.value,
                "observed": {"observations": state["observations"], "signs": state["signs"]},
                "route": END,
            }

        observations = state["observations"]
        news: dict[str, str] = {}
        if state["event"]:
            change = adapt_to_event(protocol, observations, SituationEvent(state["event"]))
        elif state["choice"]:  # "no" to the check of consciousness
            news = {_C: Consciousness.UNCONSCIOUS.value, _B: observations[_B]}
            change = adapt_to_report(protocol, observations, news)
        else:
            news = dict(state["reported"])
            if state["recheck"] and news[_C] != "unknown" and news[_B] == "unknown":
                news[_B] = observations[_B]  # just reported, still true
            change = adapt_to_report(protocol, observations, news, state["reported_category"])

        update: GuidanceState = {"observations": change.observations}
        if _X in change.changed or state["event"] == SituationEvent.BLEEDING:  # a new bleeding
            update["answers"] = {k: v for k, v in state["answers"].items() if k != "bleeding_site"}
        if change.target:
            return {**update, "target": self._target(change.target, protocol), "route": "navigate"}
        if change.recheck:
            return {
                **update,
                "recheck": change.recheck,
                "notice": Notice.RECHECK.value,
                "route": END,
            }
        if change.worsened:
            return {**update, "recheck": None, "notice": Notice.WORSENED.value, "route": END}
        if state["text"] and not state["choice"]:
            return {**update, "route": "interpret"}
        return {**update, "notice": Notice.KEEP_GOING.value, "route": END}

    async def _interpret(self, state: GuidanceState) -> GuidanceState:
        """The message does not change the protocol: does it answer the question on screen?"""
        text = state["text"] or ""
        protocol = state["protocol"] or ""
        if protocol in _CORRECTABLE:
            question, step_id = _CORRECTABLE[protocol]
            known, said = state["answers"].get(question), find_correction(question, text)
            if known and said and said != "orifice" and said != known:
                answers = {**state["answers"], question: said}
                return {"answers": answers, "target": f"{protocol}/{step_id}", "route": "navigate"}

        prompt = current_prompt(state, self.library)
        if prompt is None:
            return {"notice": Notice.KEEP_GOING.value, "route": END}
        if state["recheck"]:
            choice = self._reported_choice(state) or await self._read_vital(state["recheck"], text)
        else:
            question = self._current_step(state).question
            choice = self._reported_choice(state) or await self._read_choice(question or DONE, state)
        if choice in prompt.choices:
            return {"choice": choice, "missed": None, "route": "answer"}
        if prompt.text is None:
            return {"notice": Notice.KEEP_GOING.value, "route": END}
        notice = Notice.NOTED if state["noted"] else Notice.NOT_UNDERSTOOD
        return {"missed": prompt.id, "notice": notice.value, "route": END}

    async def _navigate(self, state: GuidanceState) -> GuidanceState:
        """Go to the target step, skipping questions whose answer is already known."""
        obs = to_observations(state)
        unconscious = obs.consciousness is Consciousness.UNCONSCIOUS
        protocol, _, step_id = (state["target"] or "").partition("/")
        answers = dict(state["answers"])
        may_read = bool(state["text"]) and protocol != state["protocol"]
        for _ in range(_MAX_JUMPS):
            if protocol == EmergencyType.UNCONSCIOUSNESS and breathing_is_bad(obs):
                target = EmergencyType.CARDIAC_ARREST.value
            else:
                step = self.library.step(protocol, step_id)
                if unconscious and step.if_unconscious:
                    target = step.if_unconscious
                elif known := self._known_answer(step, protocol, state, answers):
                    target = step.next[known]
                    if QUESTIONS[step.question or ""].asked_once:
                        answers[step.question or ""] = known
                elif (
                    may_read
                    and step.question in _KNOWN_EARLY.keys() - _NOT_READ_EARLY_BY_LLM
                    and not step.instructions
                ):
                    may_read = False  # one reading for all the questions of the protocol
                    answers |= await self._read_early(step.question, protocol, state, answers)
                    continue
                else:
                    break
            protocol, _, step_id = self._target(target, protocol).partition("/")

        previous = state["protocol"]
        changed = protocol != previous
        notice = Notice.NEXT_STEP
        if changed:
            notice = Notice.ADAPTED if previous else Notice.STARTED
        return {
            "phase": Phase.GUIDANCE.value,
            "category": protocol,
            "candidates": [],
            "question": None,
            "recheck": None,
            "answers": answers,
            "missed": None,
            "protocol": protocol,
            "step": step_id,
            "step_count": state["step_count"] + 1,
            "changed_from": previous if changed else None,
            "notice": notice.value,
            "route": "retrieve" if changed else END,
        }

    async def _retrieve(self, state: GuidanceState) -> GuidanceState:
        """Full fiche of the protocol (RAG), as a complement: the steps do not depend on it."""
        category = EmergencyType(state["protocol"] or "")
        protocol = self.library.get(category)
        query = state["description"] or (protocol.section_title if protocol else category.value)
        try:
            async with asyncio.timeout(self._retrieval_timeout_s):
                status, fiche, passages = await fetch_protocol(self._retriever, query, category)
        except TimeoutError:
            logger.warning("protocol_retrieval_timeout")
            status, fiche, passages = ProtocolStatus.UNAVAILABLE, None, ()
        return {
            "protocol_status": status.value,
            "fiche": asdict(fiche) if fiche else None,
            "passages": [asdict(p) for p in passages],
        }

    @staticmethod
    def _fallback(state: GuidanceState) -> GuidanceState:
        """Secure fallback: no guidance, only the emergency services."""
        reason = FallbackReason(state["fallback_reason"] or FallbackReason.INSUFFICIENT_INFORMATION)
        return {
            **new_situation(),
            "phase": Phase.STOPPED.value,
            "category": (
                EmergencyType.OUT_OF_SCOPE
                if reason is FallbackReason.UNSUPPORTED_SITUATION
                else EmergencyType.UNDETERMINED
            ).value,
            "notice": fallback_notice(reason).value,
            "observed": {"observations": state["observations"], "signs": state["signs"]},
        }

    def _record(self, state: GuidanceState) -> GuidanceState:
        """Last node of every turn: nothing here changes the guidance."""
        entries, recorded = turn_entries(state, self._clock())
        return {"journal": [*state["journal"], *entries][-MAX_ENTRIES:], "recorded": recorded}

    # ------------------------------------------------------------------ helpers

    def _current_step(self, state: GuidanceState) -> Step:
        return self.library.step(state["protocol"] or "", state["step"] or "")

    def _target(self, target: str, protocol: str) -> str:
        """Complete a target: a category becomes the entry step of its protocol."""
        if target in SUPPORTED_EMERGENCIES:
            found = self.library.get(target)
            assert found is not None  # noqa: S101 - load_library() requires all six
            return f"{target}/{found.entry}"
        return "/".join(self.library.resolve(target, protocol))

    @staticmethod
    def _early_text(question: str, protocol: str, state: GuidanceState) -> str:
        """What the user wrote that may already answer ``question``."""
        if state["event"]:
            return "" if question in _ABOUT_THIS_EMERGENCY else state["description"]
        changing = state["protocol"] not in {None, protocol}
        if changing and question in _ABOUT_THIS_EMERGENCY:
            return state["text"] or ""
        return state["description"]

    def _known_answer(
        self, step: Step, protocol: str, state: GuidanceState, answers: Mapping[str, str]
    ) -> str | None:
        """Answer already given. A step with instructions is shown, unless it only lists signs."""
        name = step.question
        if name is None or (step.instructions and name != "burn_severe"):
            return None
        question = QUESTIONS[name]
        if question.answered_by_sign and question.answered_by_sign[0].value in state["signs"]:
            return question.answered_by_sign[1]
        if name in answers:
            return answers[name]
        if name not in _KNOWN_EARLY:
            return None
        found = find_answer(name, self._early_text(name, protocol, state))
        if name == "compression_type" and found == "adult_or_child":
            return found  # the keywords only know it from the age of a child
        return found if found in _KNOWN_EARLY[name] else None

    async def _read_early(
        self, question: str, protocol: str, state: GuidanceState, answers: Mapping[str, str]
    ) -> dict[str, str]:
        """Answers to the coming questions of ``protocol`` that the user already wrote (LLM)."""
        found = self.library.get(protocol)
        assert found is not None  # noqa: S101 - load_library() requires all six
        text = self._early_text(question, protocol, state)
        names = [
            name
            for name in dict.fromkeys((question, *(s.question for s in found.steps)))
            if name in _KNOWN_EARLY
            and name not in _NOT_READ_EARLY_BY_LLM
            and name not in answers
            and self._early_text(name, protocol, state) == text
        ]
        read = await self._reader.read(names, text)
        return {name: answer for name, answer in read.items() if answer in _KNOWN_EARLY[name]}

    def _reported_choice(self, state: GuidanceState) -> str | None:
        """Answer given by the observations and signs that the classification found."""
        field = state["recheck"]
        question = None
        if not field:
            step = self._current_step(state)
            if step.question is None:
                return None
            question = QUESTIONS[step.question]
            field = question.field.value if question.field else None
        value = state["reported"].get(field, "unknown") if field else "unknown"
        if value != "unknown":
            return YES if value in {Breathing.NORMAL, Consciousness.CONSCIOUS} else NO
        sign = question.answered_by_sign if question else None
        return sign[1] if sign and sign[0].value in state["reported_signs"] else None

    async def _read_vital(self, question: str, text: str) -> str | None:
        """Does the person respond, breathe normally?

        "Yes" is never concluded by the LLM alone from loose words: the question is asked again.
        """
        choice = leading_yes_no(text) or find_answer(question, text)
        if choice is None and (await self._reader.read([question], text)).get(question) == NO:
            choice = NO
        return choice

    async def _read_choice(self, question: str, state: GuidanceState) -> str | None:
        """Which answer of ``question`` the message gives: plain words first, then the LLM."""
        text = state["text"] or ""
        if question == "bleeding_controlled":
            return await self._read_bleeding_controlled(state)
        if question in QUESTIONS and QUESTIONS[question].field:
            return await self._read_vital(question, text)
        choice = find_answer(question, text)
        if choice is None and question in QUESTIONS and {YES, NO} <= set(QUESTIONS[question].choices):
            choice = leading_yes_no(text)
        if choice is None:
            earlier = state["description"].removesuffix(text).strip()
            choice = (await self._reader.read([question], text, earlier)).get(question)
        return choice

    async def _read_bleeding_controlled(self, state: GuidanceState) -> str | None:
        """A tourniquet only goes on an arm or a leg: where the wound is must have been said."""
        name, text = "bleeding_controlled", state["text"] or ""
        stopped = bleeding_controlled(text)
        if stopped is None and (word := leading_yes_no(text)):
            stopped = word == YES
        if stopped is None:
            read = (await self._reader.read([name], text)).get(name)
            stopped = None if read is None else read == YES
        if stopped is None:
            return None
        if stopped:
            return YES
        limb = is_limb(text)
        if limb is None:
            limb = is_limb(state["description"])
        return None if limb is None else "no_limb" if limb else "no_other"
