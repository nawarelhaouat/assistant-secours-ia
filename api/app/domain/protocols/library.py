"""Loads and cross-checks the structured protocols (at import time of the application).

A broken link, an unknown question or an unhandled answer stops the API at
start-up: such an error must never be discovered during an emergency.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.domain.emergencies.enums import SUPPORTED_EMERGENCIES, EmergencyType, ResponseLanguage
from app.domain.protocols.models import DONE, Step, StructuredProtocol
from app.domain.protocols.questions import QUESTIONS

DATA_DIR = Path(__file__).parent / "data"
TEXTS_DIR = Path(__file__).parent / "texts"


class ProtocolLibrary:
    def __init__(self, protocols: list[StructuredProtocol]) -> None:
        self._protocols = {p.category: p for p in protocols}
        self._steps = {(p.category.value, s.id): s for p in protocols for s in p.steps}
        self._check(protocols)

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self._protocols.values())

    def get(self, category: EmergencyType | str) -> StructuredProtocol | None:
        return self._protocols.get(EmergencyType(category))

    def step(self, protocol: str, step_id: str) -> Step:
        return self._steps[(protocol, step_id)]

    @staticmethod
    def resolve(target: str, protocol: str) -> tuple[str, str]:
        """``"step"`` or ``"protocol/step"`` -> (protocol, step)."""
        head, separator, tail = target.partition("/")
        return (head, tail) if separator else (protocol, head)

    def _check(self, protocols: list[StructuredProtocol]) -> None:
        errors: list[str] = []
        if len(self._protocols) != len(protocols):
            errors.append("two files describe the same category")
        if len(self._steps) != sum(len(p.steps) for p in protocols):
            errors.append("duplicate step id")
        for protocol in protocols:
            name = protocol.category.value
            if (name, protocol.entry) not in self._steps:
                errors.append(f"{name}: unknown entry step {protocol.entry}")
            for step in protocol.steps:
                errors.extend(f"{name}/{step.id}: {e}" for e in self._step_errors(name, step))
        if errors:
            raise ValueError("invalid structured protocols: " + "; ".join(errors))

    def _step_errors(self, protocol: str, step: Step) -> list[str]:
        errors: list[str] = []
        if set(step.title) != set(ResponseLanguage):
            errors.append("title missing in one language")
        if step.instructions:
            wordings = [step.text, *(w for t in step.techniques for w in (t.text, t.title))]
            spoken = [step.text, step.self_text, *(w for t in step.techniques for w in (t.text, t.self_text))]
            wordings += [w for w in spoken if w]
            if any(set(w) != set(ResponseLanguage) or not all(w.values()) for w in wordings):
                errors.append("text missing in one language")
            # A line keeps its number in every language (see knowledge.py).
            if any(len({len(lines) for lines in w.values()}) > 1 for w in spoken):
                errors.append("a different number of lines in one language")
        if step.question is not None and step.question not in QUESTIONS:
            return [*errors, f"unknown question {step.question}"]
        expected = set(QUESTIONS[step.question].choices) if step.question else {DONE}
        if (step.question or step.next) and set(step.next) != expected:
            errors.append(f"choices {sorted(step.next)} instead of {sorted(expected)}")
        if not step.instructions and not step.question:
            errors.append("neither instruction nor question")
        targets = [
            *step.next.values(),
            *step.explains,
            *([step.if_unconscious] if step.if_unconscious else []),
        ]
        errors.extend(f"unknown target {t}" for t in targets if self.resolve(t, protocol) not in self._steps)
        return errors


def _read(file: Path) -> dict[str, Any]:
    return yaml.safe_load(file.read_text(encoding="utf-8"))


def _read_optional(file: Path) -> dict[str, Any]:
    return _read(file) if file.exists() else {}


def _with_texts(
    protocol: dict[str, Any], texts: dict[str, Any], to_victim: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Attach to each step, and to each of its techniques, the words that the user reads.

    ``to_victim``: the same for a user who is the hurt person. A step without it keeps its text.
    """
    to_victim = to_victim or {}
    unknown = (texts.keys() | to_victim.keys()) - {s["id"] for s in protocol["steps"]}
    if unknown:
        raise ValueError(f"texts of unknown steps: {sorted(unknown)}")
    for step in protocol["steps"]:
        text = dict(texts.get(step["id"], {}))
        how = text.pop("how", [])
        techniques = step.get("techniques", [])
        if len(how) != len(techniques):
            raise ValueError(f"{step['id']}: {len(how)} texts for {len(techniques)} techniques")
        step["text"] = text
        for technique, words in zip(techniques, how, strict=True):
            technique["title"] = words["title"]
            technique["text"] = {k: v for k, v in words.items() if k != "title"}
        own = dict(to_victim.get(step["id"], {}))
        own_how = own.pop("how", [])
        if own_how and len(own_how) != len(techniques):
            raise ValueError(
                f"{step['id']}: {len(own_how)} texts to the victim, {len(techniques)} techniques"
            )
        step["self_text"] = own
        for technique, words in zip(techniques, own_how, strict=False):
            technique["self_title"] = words["title"]
            technique["self_text"] = {k: v for k, v in words.items() if k != "title"}
    return protocol


def load_library(directory: Path = DATA_DIR, texts: Path = TEXTS_DIR) -> ProtocolLibrary:
    protocols = [
        StructuredProtocol.model_validate(
            _with_texts(_read(f), _read(texts / f.name), _read_optional(texts / f"{f.stem}.self.yaml"))
        )
        for f in sorted(directory.glob("*.yaml"))
    ]
    missing = SUPPORTED_EMERGENCIES - {p.category for p in protocols}
    if missing:
        raise ValueError(f"no structured protocol for: {sorted(c.value for c in missing)}")
    return ProtocolLibrary(protocols)


@lru_cache
def get_library() -> ProtocolLibrary:
    return load_library()
