"""Guided mode: the LangGraph workflow that leads the user step by step.

One HTTP request is one run of the graph; the checkpointer restores the state
of the session before it and saves it after::

    START --(description)-> understand --> clarify | fallback
          --(message)--> read       --> adapt | END (a message typed during the guidance)
          --(answer)---> answer     --> clarify | adapt | navigate
          --(event)----> adapt      --> interpret | navigate
    interpret --> answer (the message answers the question) | navigate
              --> respond (the message is a question) | END
    clarify  --> END (question asked) | navigate (protocol found) | fallback
    navigate --> END (step shown)     | retrieve (new protocol: full fiche)

Every path goes through ``record`` before END: it writes the turn in the
journal, from which the first aid report is built.

The LLM is only called for a typed message. Before a protocol starts,
``understand`` classifies the description, and ``AnswerReader`` finds which fixed
answer a reply gives when plain keywords do not. Once a step is on screen,
``read`` gets everything from one call (``nlp/understanding.py``): what the message
is for, what it says about the person and the place, and its answer to the question.
Every branch is a rule in code, and the text of a step is always predefined. A question
or a fear never moves the guidance: ``respond`` answers it with the validated lines of the
step, or with a rewording of them that passed ``guardrails/reply_validation.py``.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.core.exceptions import (
    InferenceError,
    InferenceTimeoutError,
    InputRejectedError,
    InvalidModelOutputError,
    VectorStoreError,
)
from app.domain.conversation import (
    ASKING,
    CALLED,
    FactName,
    Facts,
    FactSource,
    FactStatus,
    Intent,
    fact,
    merge_facts,
    settled,
)
from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    Breathing,
    ClassificationStatus,
    Consciousness,
    DetectedLanguage,
    EmergencyType,
    ExternalBleeding,
    FallbackReason,
    ObservationField,
    ReportedSign,
    RequestLanguage,
    ResponseLanguage,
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
from app.domain.protocols.knowledge import Topic, answer_lines, for_age, topics_for
from app.domain.protocols.library import ProtocolLibrary
from app.domain.protocols.models import DONE, Step
from app.domain.protocols.questions import CHOICE_LABELS, NO, QUESTIONS, YES, Texts, asked
from app.guardrails.conversation_texts import (
    AFTER_ANSWER,
    AFTER_EVENT,
    OPENING_OTHER,
    OPENINGS_SELF,
    SELF_CHOICE,
    SELF_CLARIFICATIONS,
    VICTIM_CONFIRMED,
    VICTIM_IS_OTHER,
    VICTIM_IS_USER,
)
from app.guardrails.fallback import content_language
from app.guardrails.guidance import (
    CHOKING_CONSCIOUSNESS,
    CHOKING_CONSCIOUSNESS_SIMPLER,
    CLARIFICATION_CHOICES,
    CLARIFICATION_TEXTS,
    SIMPLER_CLARIFICATIONS,
    Notice,
    fallback_notice,
)
from app.guardrails.input_validation import prepare_input
from app.nlp.answers import AnswerReader, answer_in_words
from app.nlp.extraction import is_grounded
from app.nlp.facts import asks_help_for_someone, facts_in, intents_in, small_talk
from app.nlp.keywords import (
    bleeding_controlled,
    find_answer,
    find_correction,
    says_bleeding,
    says_help_arrived,
    says_something,
)
from app.nlp.language import detect_language, resolve_language
from app.nlp.replies import read_reply
from app.nlp.responder import ReplyWriter
from app.nlp.service import ClassificationService
from app.nlp.talk import Talker
from app.nlp.topics import choose_topic, lines_for
from app.nlp.understanding import MessageReader, read_without_llm
from app.nlp.victim import OTHER, SELF, feels_faint, insists_it_is_me, speaks_of_someone_else
from app.orchestration.assistance import ProtocolStatus, fetch_protocol
from app.orchestration.journal import MAX_ENTRIES, conversation, empty_record, turn_entries
from app.orchestration.policy import (
    answer_from_facts,
    correct_answers,
    deserves_an_answer,
    facts_from_answer,
    known_age,
    move_for_facts,
    reminder_for,
    reply_to,
    rules_out,
)
from app.orchestration.sessions import SessionStore
from app.orchestration.state import (
    HELPER_PROTOCOLS,
    GuidanceState,
    Phase,
    new_journal,
    new_situation,
    new_turn,
    to_observations,
    user_is_victim,
)
from app.retrieval.retriever import ProtocolRetriever
from app.retrieval.side_topics import side_topics

logger = logging.getLogger(__name__)

_C = ObservationField.CONSCIOUSNESS.value
_B = ObservationField.BREATHING.value
_X = ObservationField.EXTERNAL_BLEEDING.value
# Answers accepted from what the user wrote before the question was asked. Only keywords are
# trusted there: the LLM tends to see an answer in unrelated words. Where one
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
    "victim_age": frozenset(),  # only from the facts: "my son" may be a baby
}
# About the emergency itself: what was said of a previous one does not answer them.
_ABOUT_THIS_EMERGENCY = frozenset(
    {"bleeding_site", "vomits_blood", "burn_cause", "burn_severe", "able_to_cough"}
)
_HURT = frozenset({EmergencyType.EXTERNAL_BLEEDING, EmergencyType.BURN, EmergencyType.CHOKING})
# "no, it's his nose": the first question of these protocols can be corrected later.
_CORRECTABLE = {
    EmergencyType.EXTERNAL_BLEEDING.value: ("bleeding_site", "site"),
    EmergencyType.BURN.value: ("burn_cause", "cause"),
}
# Citizen first aid only: the ERC guidelines of the same collection are for professionals.
_SIDE_SOURCES = ("psc-rtn-2026",)
_EN = ResponseLanguage.EN  # the reader gets the texts in one language: lines keep their number
# The fixed message is about safety: nobody chats over it.
_NO_TALK = frozenset(
    {
        Notice.RECHECK,
        Notice.CONTRADICTION,
        Notice.WORSENED,
        Notice.ADAPTED,
        Notice.UNSURE,
        Notice.ANALYSIS_FAILED,
        Notice.COMPLETED,
        Notice.HELLO,
        Notice.THANKS,
        Notice.STOPPED_FAILURE,
    }
)
_AND = re.compile(r"\b(?:et|and|mais|but)\b", re.IGNORECASE)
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
        to_victim = user_is_victim(state)
        if name == _C and FactName.VICTIM not in state["facts"] and state["category"] not in HELPER_PROTOCOLS:
            choices = {**choices, SELF: SELF_CHOICE}
        prompt_id = f"clarification:{name}"
        again = state["missed"] == prompt_id
        if name == _C and EmergencyType.CHOKING in {state["category"], *state["candidates"]}:
            return Prompt(
                prompt_id, CHOKING_CONSCIOUSNESS_SIMPLER if again else CHOKING_CONSCIOUSNESS, choices
            )
        texts = SIMPLER_CLARIFICATIONS if again else CLARIFICATION_TEXTS
        own = SELF_CLARIFICATIONS.get(name) if to_victim else None
        return Prompt(prompt_id, own or texts[name], choices)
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
    text, simpler, choices = asked(step.question, to_victim=user_is_victim(state))
    return Prompt(prompt_id, simpler if state["missed"] == prompt_id and simpler else text, choices)


def _failure_reason(exc: Exception) -> FallbackReason:
    if isinstance(exc, InferenceTimeoutError):
        return FallbackReason.INFERENCE_TIMEOUT
    if isinstance(exc, InvalidModelOutputError):
        return FallbackReason.INVALID_MODEL_OUTPUT
    return FallbackReason.INFERENCE_UNAVAILABLE


class GuidanceService:
    def __init__(
        self,
        classification: ClassificationService,
        retriever: ProtocolRetriever | None,
        library: ProtocolLibrary,
        sessions: SessionStore,
        *,
        reader: AnswerReader,
        messages: MessageReader,
        writer: ReplyWriter,
        talker: Talker,
        max_message_length: int,
        retrieval_timeout_s: float = 10.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._classification = classification
        self._retriever = retriever
        self.library = library
        self._sessions = sessions
        self._reader = reader
        self._messages = messages
        self._writer = writer
        self._talker = talker
        self._max_length = max_message_length
        self._retrieval_timeout_s = retrieval_timeout_s
        self._clock = clock
        self.graph = self._build()

    def _build(self):  # type: ignore[no-untyped-def]
        graph = StateGraph(GuidanceState)
        graph.add_node("understand", self._understand)
        graph.add_node("read", self._read)
        graph.add_node("answer", self._answer)
        graph.add_node("clarify", self._clarify)
        graph.add_node("adapt", self._adapt)
        graph.add_node("interpret", self._interpret)
        graph.add_node("respond", self._respond)
        graph.add_node("navigate", self._navigate)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("fallback", self._fallback)
        graph.add_node("talk", self._talk)
        graph.add_node("record", self._record)
        graph.add_conditional_edges(START, self._first_node, ["understand", "read", "answer", "adapt"])
        for node, targets in {
            "understand": ["clarify", "fallback", END],
            "read": ["adapt", END],
            "answer": ["clarify", "adapt", "navigate", END],
            "clarify": ["navigate", "fallback", END],
            "adapt": ["interpret", "navigate", END],
            "interpret": ["answer", "navigate", "respond", END],
            "navigate": ["retrieve", END],
        }.items():
            paths = {t: "talk" if t == END else t for t in targets}
            graph.add_conditional_edges(node, lambda state: state["route"], paths)
        graph.add_edge("respond", "talk")
        graph.add_edge("retrieve", "talk")
        graph.add_edge("fallback", "talk")
        graph.add_edge("talk", "record")
        graph.add_edge("record", END)
        return graph.compile(checkpointer=self._sessions.checkpointer)

    # ------------------------------------------------------------------ entry points

    async def start(
        self,
        message: str,
        language: RequestLanguage,
        response_language: ResponseLanguage | None = None,
    ) -> tuple[str, GuidanceState]:
        """Open a session with a first description."""
        received = self._clock()
        text = prepare_input(message, self._max_length).text
        session_id = self._sessions.create()
        async with self._sessions.use(session_id):
            turn = new_turn(
                text=text,
                message_language=language.value,
                reply_language=response_language,
                at=received,
            )
            return session_id, await self._run(session_id, {**new_situation(), **new_journal(), **turn})

    async def send_message(
        self,
        session_id: str,
        message: str,
        language: RequestLanguage,
        response_language: ResponseLanguage | None = None,
    ) -> GuidanceState:
        received = self._clock()
        text = prepare_input(message, self._max_length).text
        async with self._sessions.use(session_id):
            state = await self._state(session_id)
            if state["phase"] == Phase.GUIDANCE and says_help_arrived(text):
                arrived = new_turn(
                    event=SituationEvent.HELP_ARRIVED.value, reply_language=response_language, at=received
                )
                return await self._run(session_id, arrived)
            prompt = current_prompt(state, self.library)
            choice = read_reply(text, prompt.choices) if prompt else None
            turn = (
                new_turn(choice=choice, reply_language=response_language, at=received)
                if choice
                else new_turn(
                    text=text,
                    message_language=language.value,
                    reply_language=response_language,
                    at=received,
                )
            )
            return await self._run(session_id, turn)

    async def send_choice(
        self,
        session_id: str,
        prompt_id: str,
        choice: str,
        response_language: ResponseLanguage | None = None,
    ) -> GuidanceState:
        """Answer a prompt. A late or repeated click returns the current state unchanged."""
        async with self._sessions.use(session_id):
            state = await self._state(session_id)
            prompt = current_prompt(state, self.library)
            if prompt is None or prompt.id != prompt_id:
                return state
            if choice not in prompt.choices:
                raise InputRejectedError("invalid_choice", "This choice is not offered by the question.")
            return await self._run(
                session_id, new_turn(choice=choice, reply_language=response_language, at=self._clock())
            )

    async def send_event(
        self,
        session_id: str,
        event: SituationEvent,
        response_language: ResponseLanguage | None = None,
    ) -> GuidanceState:
        async with self._sessions.use(session_id):
            state = await self._state(session_id)
            if state["phase"] != Phase.GUIDANCE or event not in available_events(
                state["protocol"] or "", state["step"], to_victim=user_is_victim(state)
            ):
                return state
            return await self._run(
                session_id, new_turn(event=event.value, reply_language=response_language, at=self._clock())
            )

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
        if state["choice"]:
            return "answer"
        return "read" if state["phase"] == Phase.GUIDANCE else "understand"

    async def _read(self, state: GuidanceState) -> GuidanceState:
        """A message typed while a step is on screen: one LLM call, checked against its words."""
        text = state["text"] or ""
        language = RequestLanguage(state["message_language"])
        step = self._current_step(state)
        base: GuidanceState = {
            "description": f"{state['description']}\n{text}".strip()[-self._max_length :],
        }
        if chat := small_talk(text):
            thanks = chat == "thanks"
            return {"notice": (Notice.THANKS if thanks else Notice.KEEP_GOING).value, "route": END}
        try:
            reading = await self._messages.read(
                text,
                language,
                question=state["recheck"] or step.question or DONE,
                texts=[(t.title, [line.text for line in t.lines]) for t in self._topics(state, _EN)],
                conversation=conversation(state, self._step_title),
            )
        except (InferenceError, InvalidModelOutputError) as exc:
            logger.warning("message_reading_failed", extra={"reason": type(exc).__name__})
            plain = read_without_llm(text, language)
            base |= {**self._merge_facts(state, plain.facts), "language": plain.language.value}
            reported = {f.value: plain.observations.value_of(f) for f in ObservationField}
            if any(v not in {"unknown", state["observations"][k]} for k, v in reported.items()):
                # "He stopped breathing" in plain words is followed even without the LLM.
                return {**base, "reported": reported, "noted": True, "route": "adapt"}
            if user_is_victim(state) and feels_faint(text):
                return {**base, "notice": Notice.WORSENED.value, "route": END}
            # Anything else could hide what keywords miss: nothing moves.
            return {
                **base,
                "fallback_reason": _failure_reason(exc).value,
                "notice": Notice.ANALYSIS_FAILED.value,
                "route": END,
            }
        found = reading.observations
        signs = [s.sign.value for s in found.reported_signs]
        return {
            **base,
            **self._merge_facts(state, reading.facts),
            "language": reading.language.value,
            "warnings": [w.value for w in reading.warnings],
            "signs": list(dict.fromkeys([*state["signs"], *signs])),
            "distressed": state["distressed"] or Intent.DISTRESS in reading.intents,
            "intents": sorted(reading.intents),
            "doubtful": sorted(reading.doubtful),
            "read_answer": reading.answer,
            "topic": reading.topic,
            "topic_lines": list(reading.lines),
            "reported": {f.value: found.value_of(f) for f in ObservationField},
            "reported_signs": signs,
            "reported_category": reading.category.value,
            "noted": says_something(text)
            or bool(signs)
            or any(found.value_of(f) != "unknown" for f in ObservationField),
            "route": "adapt",
        }

    @staticmethod
    def _merge_facts(state: GuidanceState, new: Facts) -> GuidanceState:
        known = state["facts"]
        if state["protocol"] in HELPER_PROTOCOLS:  # "it's me": the one who is helping
            new = {n: f for n, f in new.items() if n != FactName.VICTIM}
        facts = merge_facts(known, new)
        # A guess that the user confirms is news too: "he is 70" deserves more than silence.
        fresh = [
            n
            for n, f in facts.items()
            if n not in known
            or f["value"] != known[n]["value"]
            or (known[n]["status"] == FactStatus.ASSUMED and f["status"] != FactStatus.ASSUMED)
        ]
        return {
            "facts": facts,
            "fresh_facts": [n for n in fresh if n != FactName.VICTIM],
            "victim_news": FactName.VICTIM in fresh,
            "answers": correct_answers(state["answers"], facts) if fresh else state["answers"],
        }

    async def _understand(self, state: GuidanceState) -> GuidanceState:
        """Classify the description (LLM) and merge what it says into the state."""
        text = state["text"] or ""
        phase = state["phase"]
        if phase in {Phase.COMPLETED, Phase.STOPPED}:
            state = {**state, **new_situation()}
        if phase != Phase.CLARIFICATION and (chat := small_talk(text)):
            thanks = chat == "thanks" and phase != Phase.NEW
            language = resolve_language(
                RequestLanguage(state["message_language"]), None, detect_language(text)
            )
            return {
                "language": language.value,
                "notice": (Notice.THANKS if thanks else Notice.HELLO).value,
                "route": END,
            }
        description = f"{state['description']}\n{text}".strip()[-self._max_length :]
        # While clarifying, an answer only makes sense with the description before it.
        outcome = await self._classification.classify(description, RequestLanguage(state["message_language"]))
        facts = merge_facts(state["facts"], facts_in(text))
        victim, known_victim = (f.get(FactName.VICTIM, {}).get("value") for f in (facts, state["facts"]))
        base: GuidanceState = {
            "description": description,
            "language": outcome.language.value,
            "warnings": [w.value for w in outcome.warnings],
            "facts": facts,
            "victim_news": victim != known_victim and phase == Phase.CLARIFICATION,
            "distressed": state["distressed"] or Intent.DISTRESS in intents_in(text),
            "intents": sorted(intents_in(text)),
        }
        if phase in {Phase.COMPLETED, Phase.STOPPED}:
            base["case"], base["recorded"] = state["case"] + 1, empty_record()
        if outcome.status is ClassificationStatus.TECHNICAL_FAILURE:
            reason = outcome.fallback_reason or FallbackReason.INFERENCE_UNAVAILABLE
            base["fallback_reason"] = reason.value
            if phase == Phase.CLARIFICATION:  # the question stays, its buttons need no LLM
                return {**base, "notice": fallback_notice(reason).value, "route": END}
            return {**base, "route": "fallback"}

        found = outcome.observations
        signs = list(dict.fromkeys([*state["signs"], *(s.sign.value for s in found.reported_signs)]))
        observations = dict(state["observations"])
        for field in ObservationField:
            value = found.value_of(field)
            # What the user answered stays, unless this very message says otherwise.
            fresh = is_grounded(found.evidence.get(field), text)
            if value != "unknown" and (observations[field.value] == "unknown" or fresh):
                observations[field.value] = value
        # The model may quote these words badly: nobody is asked "are you bleeding?" after saying so.
        if (
            outcome.emergency_type in {EmergencyType.EXTERNAL_BLEEDING, EmergencyType.UNDETERMINED}
            and observations[_X] == "unknown"
            and says_bleeding(text)
        ):
            observations[_X] = ExternalBleeding.PRESENT.value
        # "She is crying", "he is talking to me": enough not to ask whether a hurt person responds.
        # "I burned my hand": the person who writes responds.
        awake = find_answer(_C, text) == YES
        if observations[_C] == "unknown" and outcome.emergency_type in _HURT and awake:
            observations[_C] = Consciousness.CONSCIOUS.value
        if victim == SELF and not (observations[_C] != "unknown" and speaks_of_someone_else(text)):
            observations[_C] = Consciousness.CONSCIOUS.value  # they are writing
        elif known_victim == SELF and victim == OTHER and not is_grounded(found.evidence.get(_C), text):
            observations[_C] = Consciousness.UNKNOWN.value  # that was about the user
        question = state["question"]
        asked, missed = state["asked"], None
        if question:
            understood = question == GENERAL or observations[question] != "unknown"
            # A choking person who cannot speak may well be conscious: that is not an answer.
            unclear = question == _C and any(
                s.sign is ReportedSign.UNABLE_TO_SPEAK_OR_COUGH for s in found.reported_signs
            )
            if not understood and not unclear and (choice := await self._reader.answer(question, text)):
                observations[question] = str(ANSWER_VALUES[ObservationField(question)][choice])
                understood = True
            prompt_id = f"clarification:{question}"
            if understood or state["missed"] == prompt_id:
                asked = [*asked, question]
            else:  # asked again once, in plainer words
                missed = prompt_id
        category = outcome.emergency_type
        if category is EmergencyType.OUT_OF_SCOPE and asks_help_for_someone(description):
            category = EmergencyType.UNDETERMINED  # "I need help for my mother": ask what happens
        return {
            **new_situation(),
            **base,
            "missed": missed,
            "noted": says_something(text)
            or any(is_grounded(found.evidence.get(f), text) for f in ObservationField)
            or signs != state["signs"],
            "category": category.value,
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
            facts = state["facts"]
            if choice == SELF:  # whoever taps it responds
                choice = YES
                facts = merge_facts(
                    facts, {FactName.VICTIM.value: fact(SELF, FactStatus.CONFIRMED, FactSource.TAP)}
                )
            value = ANSWER_VALUES[ObservationField(name)][choice]
            return {
                "facts": facts,
                "victim_news": facts is not state["facts"],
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
            "facts": merge_facts(
                state["facts"],
                facts_from_answer(
                    f"{state['protocol']}/{step.id}", step.question, choice, tapped=not state["text"]
                ),
            ),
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
            if Intent.DISTRESS in state["intents"] and not confirming and not state["noted"]:
                notice = Notice.REASSURE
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

        if user_is_victim(state) and not state["event"]:
            # "I'm going to faint", "I can't breathe well": the user still responds.
            someone = speaks_of_someone_else(state["text"] or "")
            if change.recheck or (news.get(_C) == Consciousness.UNCONSCIOUS and not someone):
                kept = {**change.observations, _C: Consciousness.CONSCIOUS.value}
                return {"observations": kept, "notice": Notice.WORSENED.value, "route": END}

            text = state["text"] or ""
            if feels_faint(text) and not change.target and bleeding_controlled(text) is not False:
                # The user is the only witness of their own state: nobody comforts over "I'm dizzy".
                return {"notice": Notice.WORSENED.value, "route": END}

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

    def _interpret(self, state: GuidanceState) -> GuidanceState:
        """The message does not change the protocol: does it answer the question on screen?"""
        text = state["text"] or ""
        protocol = state["protocol"] or ""
        if state["victim_news"]:
            if state["facts"][FactName.VICTIM]["value"] == SELF:
                # Same step, said to the right person.
                kept = {**state["observations"], _C: Consciousness.CONSCIOUS.value}
                return {"observations": kept, "notice": Notice.FACT_NOTED.value, "route": END}
            if (
                state["observations"][_C] == Consciousness.CONSCIOUS
                and state["reported"].get(_C) == "unknown"
            ):
                return {"recheck": _C, "notice": Notice.RECHECK.value, "route": END}
        if protocol in _CORRECTABLE:
            question, step_id = _CORRECTABLE[protocol]
            known, said = state["answers"].get(question), find_correction(question, text)
            if known and said and said != "orifice" and said != known:
                answers = {**state["answers"], question: said}
                return {"answers": answers, "target": f"{protocol}/{step_id}", "route": "navigate"}

        step = self._current_step(state)
        if (
            protocol == EmergencyType.EXTERNAL_BLEEDING
            and step.question is None
            and not state["recheck"]
            and bleeding_controlled(text) is False
        ):
            if step.id in {"pressure_dressing", "watch"}:  # the sheet: press by hand again, on top of it
                return {"target": f"{protocol}/keep_pressing", "route": "navigate"}
            return {"notice": Notice.WORSENED.value, "route": END}

        prompt = current_prompt(state, self.library)
        if prompt is not None:
            earlier = state["description"].removesuffix(text).strip()
            choice = (
                self._reported_choice(state)
                or answer_in_words(state["recheck"] or step.question or DONE, text, earlier)
                or (
                    state["fresh_facts"]
                    and step.question
                    and answer_from_facts(step.question, state["facts"])
                )
                or state["read_answer"]
            )
            if choice in prompt.choices:
                return {"choice": choice, "missed": None, "route": "answer"}

        moved = move_for_facts(f"{protocol}/{step.id}", state["answers"], state["facts"])
        if moved and state["fresh_facts"]:
            return {"target": moved, "route": "navigate"}
        reply = reply_to(state["intents"], state["doubtful"], state["facts"], state["fresh_facts"])
        asks = reply is not None and deserves_an_answer(state["intents"], reply)
        route = "respond" if asks else END
        if prompt is None or prompt.text is None:
            return {"notice": (reply or Notice.KEEP_GOING).value, "route": route}
        if asks and Intent.CONFUSED not in state["intents"]:
            # The user asked something: nothing says that they did not understand our question.
            return {"notice": reply.value, "route": route}
        notice = Notice.NOTED if state["noted"] else Notice.NOT_UNDERSTOOD
        return {"missed": prompt.id, "notice": (reply or notice).value, "route": route}

    async def _respond(self, state: GuidanceState) -> GuidanceState:
        """Answer a question from the validated texts. The step does not change."""
        text = state["text"] or ""
        asked = Intent.ASK_OTHER in state["intents"]  # a real question is never left without a word
        lang = self._language(state)
        age = self._age(state)
        topics = self._topics(state, lang)
        index, picked = choose_topic(text, topics, state["topic"], state["topic_lines"], state["intents"])
        topic = topics[index] if index is not None else None
        history = conversation(state, self._step_title, last=4)

        if topic is not None and index is not None:
            lines = answer_lines(topic, (), age)
            written = await self._writer.write(
                text, lines, lang, age=age, conversation=history, to_victim=user_is_victim(state)
            )
            if written is None:
                french = self._topics(state, ResponseLanguage.FR)[index]
                chosen = lines_for(text, topic, french, picked, state["intents"], age)
                if not chosen:
                    return {"notice": Notice.NO_ANSWER.value}
                on_screen = index == 0 and bool(self._current_step(state).text)
                if on_screen and len(chosen) == len(lines):
                    return {}  # the whole step: it is shown again, which says the same
                shown, _ = for_age([line.text for line in chosen], age)
                return self._reply(state, shown, [topic], reworded=False)
            if written.sentences:
                return self._reply(state, written.sentences, [topic], reworded=True)
        # Not in the texts of the step: the reference documents, for a side question.
        if not self._writer.writes(lang):
            return {"notice": Notice.NO_ANSWER.value} if topic is not None or asked else {}
        found = await self._side_topics(text, state["protocol"] or "", topics)
        numbered = [(line, t) for t in found for line in t.lines]
        written = await self._writer.write(
            text,
            [line for line, _ in numbered],
            lang,
            age=age,
            conversation=history,
            to_victim=user_is_victim(state),
        )
        if written is None or not written.sentences:
            return {"notice": Notice.NO_ANSWER.value} if topic is not None or asked else {}
        cited: list[Topic] = []
        for t in found:
            quotes = tuple(numbered[i][0].text for i in written.lines if numbered[i][1] is t)
            if quotes:
                cited.append(replace(t, quotes=quotes))
        return self._reply(state, written.sentences, cited, reworded=True)

    async def _side_topics(self, text: str, category: str, topics: Sequence[Topic]) -> list[Topic]:
        if self._retriever is None:
            return []
        try:
            async with asyncio.timeout(self._retrieval_timeout_s):
                passages = await self._retriever.side_passages(text, category, _SIDE_SOURCES)
        except (TimeoutError, VectorStoreError, InferenceError) as exc:
            logger.warning("side_passages_failed", extra={"reason": type(exc).__name__})
            return []
        return side_topics(passages, topics)

    @staticmethod
    def _reply(
        state: GuidanceState, lines: Sequence[str], topics: Sequence[Topic], *, reworded: bool
    ) -> GuidanceState:
        calm = Intent.DISTRESS in state["intents"]
        reminder = reminder_for(f"{state['protocol']}/{state['step']}", state["facts"])
        return {
            "notice": (Notice.ANSWER_CALM if calm else Notice.ANSWER).value,
            "reply": {
                "lines": list(lines),
                "reworded": reworded,
                "reminder": reminder.value if reminder else None,
                "sources": [
                    {
                        "source_title": t.source_title,
                        "section_code": t.section_code,
                        "section_title": t.section_title,
                        "page_start": t.page_start,
                        "page_end": t.page_end,
                        "quotes": list(t.quotes),
                    }
                    for t in topics
                ],
            },
        }

    def _navigate(self, state: GuidanceState) -> GuidanceState:
        """Go to the target step, skipping questions whose answer is already known."""
        obs = to_observations(state)
        unconscious = obs.consciousness is Consciousness.UNCONSCIOUS
        protocol, _, step_id = (state["target"] or "").partition("/")
        answers = dict(state["answers"])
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
                else:
                    break
            protocol, _, step_id = self._target(target, protocol).partition("/")

        previous = state["protocol"]
        changed = protocol != previous
        # The step follows what was just said (a baby, someone arriving), not a finished action.
        notice = Notice.FACT_NOTED if state["fresh_facts"] and not state["choice"] else Notice.NEXT_STEP
        if changed:
            called = settled(state["facts"], FactName.EMERGENCY_CALL) == CALLED
            notice = Notice.STARTED_CALLED if called else Notice.STARTED
            if previous:
                # "Done" may lead to the next protocol: the person has not changed.
                planned = state["answered"] and state["observations"] == state["recorded"]["observations"]
                notice = Notice.NEXT_STEP if planned else Notice.ADAPTED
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

    async def _talk(self, state: GuidanceState) -> GuidanceState:
        """First words of the answer. The step, the question and the safety messages do not change."""
        notice = Notice(state["notice"] or Notice.NEXT_STEP)
        text, protocol = state["text"], state["protocol"] or ""
        to_victim = user_is_victim(state)
        moved = state["target"] is not None
        fixed: Texts | None = None
        if state["victim_news"]:
            fixed = VICTIM_IS_USER if to_victim else VICTIM_IS_OTHER
        elif to_victim and not moved and insists_it_is_me(text or ""):
            return {"lead": VICTIM_CONFIRMED[self._language(state)]}
        elif state["event"]:
            fixed = AFTER_EVENT.get(SituationEvent(state["event"]))
        elif notice in {Notice.STARTED, Notice.STARTED_CALLED} and state["question"] is None:
            if to_victim:
                fixed = OPENINGS_SELF.get(protocol)
            elif not state["journal"]:  # said once, not after every question
                fixed = OPENING_OTHER
        elif notice is Notice.QUESTION and not state["journal"]:
            fixed = OPENING_OTHER  # true whoever is hurt
        elif state["choice"] and moved and state["answered"] and protocol not in HELPER_PROTOCOLS:
            answered = state["answered"]
            fixed = AFTER_ANSWER.get((answered["question"] or "", answered["choice"]))

        lang = self._language(state)
        asking = bool(ASKING & set(state["intents"])) or "?" in (text or "") or "؟" in (text or "")
        talks = (
            text
            and notice not in _NO_TALK
            and not state["victim_news"]
            and not (state["reply"] and state["reply"]["reworded"])  # already in its own words
            # An instruction does not wait for small talk, and the small model does not comment
            # on a question ("may I sleep?"): the sources answer it, or nobody does.
            and (self._talker.fast or not (moved or asking))
        )
        if talks:
            guided = state["phase"] == Phase.GUIDANCE
            topics = self._topics(state, lang) if guided else []
            said = await self._talker.first_words(
                text or "",
                topics[0].lines if topics else (),
                lang,
                to_victim=to_victim,
                asking=asking,
                doing=self._doing(state, notice),
                conversation=conversation(state, self._step_title, last=6),
                age=self._age(state),
            )
            if said:
                return {"lead": said}
        if fixed is None or notice in {Notice.RECHECK, Notice.CONTRADICTION, Notice.ADAPTED}:
            return {}
        return {"lead": fixed[lang]}

    def _doing(self, state: GuidanceState, notice: Notice) -> str:
        """What the application shows under the first words, for the LLM."""
        if state["phase"] == Phase.STOPPED:
            return "that this chat only helps with a few emergencies, and the emergency numbers"
        if state["phase"] != Phase.GUIDANCE:
            return "a short question about what happened"
        if notice is Notice.NO_ANSWER:
            return "that the first aid sheets do not answer this, so to ask the emergency services"
        step = self._current_step(state).title["en"]
        if state["reply"]:
            return "the lines of the first aid sheet that answer the message"
        return f"the step: {step}" if state["target"] else f"a reminder of the step in progress: {step}"

    @staticmethod
    def _language(state: GuidanceState) -> ResponseLanguage:
        wanted = ResponseLanguage(state["reply_language"]) if state["reply_language"] else None
        return content_language(DetectedLanguage(state["language"]), wanted)

    @staticmethod
    def _age(state: GuidanceState) -> str | None:
        return known_age(state["facts"])

    def _record(self, state: GuidanceState) -> GuidanceState:
        """Last node of every turn: nothing here changes the guidance."""
        entries, recorded = turn_entries(state, self._clock())
        return {"journal": [*state["journal"], *entries][-MAX_ENTRIES:], "recorded": recorded}

    # ------------------------------------------------------------------ helpers

    def _topics(self, state: GuidanceState, lang: ResponseLanguage) -> list[Topic]:
        protocol, step = state["protocol"] or "", state["step"] or ""
        return topics_for(self.library, protocol, step, lang, to_victim=user_is_victim(state))

    def _step_title(self, step: str) -> str:
        protocol, _, step_id = step.partition("/")
        return self.library.step(protocol, step_id).title["en"]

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
            sign = question.answered_by_sign[1]
            # "she is choking, she is crying": the words contradict the sign that the LLM saw.
            said = find_answer(name, self._early_text(name, protocol, state))
            return sign if said in {None, sign} else None
        if name in answers:
            return answers[name]
        if name not in _KNOWN_EARLY:
            return None
        if name == "victim_age" and user_is_victim(state):
            return "adult"  # whoever writes is no baby, and their texts are the same at any age
        if known := answer_from_facts(name, state["facts"]):
            return known
        early = self._early_text(name, protocol, state)
        found = find_answer(name, early)
        if found is None and name == "bleeding_site":
            # "I cut myself and I can't stop it": the negation is not about the cut.
            found = next((a for part in _AND.split(early) if (a := find_answer(name, part))), None)
        if rules_out(name, found, state["facts"]):
            return None
        if name == "compression_type" and found == "adult_or_child":
            return found  # the keywords only know it from the age of a child
        return found if found in _KNOWN_EARLY[name] else None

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
