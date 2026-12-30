"""Journal of a guidance session: what happened, and when.

It is the only source of the first aid report. It holds facts, never an
interpretation: what the user wrote, answered or reported, what changed in the
observations, and which steps were on the screen. In particular, a step that
was displayed is not a gesture that was performed: only the answer "done"
says so.

Like the rest of the state, entries are plain JSON values, kept in the memory of
the API and deleted with the session.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.orchestration.state import GuidanceState

# Far more than an emergency needs: only protects the memory of the server.
MAX_ENTRIES = 1000


class Kind(StrEnum):
    MESSAGE = "message"  # text: words of the user
    ANSWER = "answer"  # step (None for a clarification), question (None for "done"), choice
    EVENT = "event"  # event: SituationEvent
    OBSERVATION = "observation"  # field, value, origin
    SIGN = "sign"  # sign: ReportedSign, always extracted from a message
    REPLY = "reply"  # text: answer to a question, kept as context for the LLM
    STEP = "step"  # step: "protocol/step" shown on the screen
    END = "end"  # notice: why the guidance ended


class Origin(StrEnum):
    """Where an observation comes from. Only MESSAGE involves the LLM."""

    MESSAGE = "message"
    ANSWER = "answer"
    EVENT = "event"


def empty_record() -> dict[str, Any]:
    """What the journal already knows about the current case."""
    return {
        "observations": {"consciousness": "unknown", "breathing": "unknown", "external_bleeding": "unknown"},
        "signs": [],
        "step_count": 0,
    }


def conversation(state: GuidanceState, title: Callable[[str], str], last: int = 8) -> list[str]:
    """Last exchanges of the current case, both sides, oldest first: context for the LLM."""
    lines: list[str] = []
    for entry in state["journal"]:
        if entry["case"] != state["case"]:
            continue
        if entry["kind"] == Kind.MESSAGE:
            lines.append(f"user: {entry['text']}")
        elif entry["kind"] == Kind.ANSWER:
            lines.append(f"user answered {entry['question'] or 'the step'}: {entry['choice']}")
        elif entry["kind"] == Kind.EVENT:
            lines.append(f"user reported: {entry['event']}")
        elif entry["kind"] == Kind.STEP:
            lines.append(f"assistant showed: {title(entry['step'])}")
        elif entry["kind"] == Kind.REPLY:
            lines.append(f"assistant answered: {entry['text']}")
    return lines[-last:]


def turn_entries(state: GuidanceState, now: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Entries of the turn that just ended, and the updated record.

    What the user did is dated from the reception of the request; what was
    displayed is dated from ``now``, after the analysis of the message.
    """
    entries: list[dict[str, Any]] = []

    def add(kind: Kind, at: float, **data: Any) -> None:
        entries.append({"kind": kind.value, "case": state["case"], "at": at, **data})

    received = state["at"]
    # An answer found in a typed message is still something that was read in a message.
    tapped = state["choice"] and not state["text"]
    origin = Origin.EVENT if state["event"] else Origin.ANSWER if tapped else Origin.MESSAGE
    if state["text"]:
        add(Kind.MESSAGE, received, text=state["text"])
    if state["answered"]:
        add(Kind.ANSWER, received, **state["answered"])
    if state["event"]:
        add(Kind.EVENT, received, event=state["event"])

    record = {**state["recorded"]}
    # The end of a guidance empties the state: ``observed`` keeps what was known just before.
    known = state["observed"] or {"observations": state["observations"], "signs": state["signs"]}
    for field, value in known["observations"].items():
        if record["observations"][field] != value:
            add(Kind.OBSERVATION, received, field=field, value=value, origin=origin.value)
    for sign in known["signs"]:
        if sign not in record["signs"]:
            add(Kind.SIGN, received, sign=sign)
    record["observations"], record["signs"] = known["observations"], known["signs"]

    if state["lead"] and state["text"]:
        add(Kind.REPLY, now, text=state["lead"])
    if state["reply"]:
        add(Kind.REPLY, now, text=" ".join(state["reply"]["lines"])[:400])
    if state["phase"] == "guidance" and state["step_count"] != record["step_count"]:
        add(Kind.STEP, now, step=f"{state['protocol']}/{state['step']}")
        record["step_count"] = state["step_count"]
    if state["phase"] in {"completed", "stopped"} and state["notice"] not in {"thanks", "hello"}:
        add(Kind.END, now, notice=state["notice"])
    return entries, record
