"""Schema of a structured protocol: verbatim steps linked by decision rules.

A protocol is a small directed graph written in YAML (``data/``). Every
instruction is an exact quote of the reference fiche named in the file header;
``scripts/check_protocol_steps.py`` compares the quotes with the PDF.

What the user reads is another text: the same instructions in plain words, written
once by the team in the four languages (``texts/``). The quotes stay attached to it.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain.emergencies.enums import EmergencyType, ResponseLanguage

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
# "step" (same protocol) or "protocol/step".
Target = Annotated[str, StringConstraints(pattern=r"^([a-z][a-z0-9_]*/)?[a-z][a-z0-9_]*$")]

DONE = "done"  # the only choice of a step that asks no question


# Lines in each language. The first one is the main action; "- " starts an item of a list.
Wording = dict[ResponseLanguage, tuple[str, ...]]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceQuote(_Strict):
    """Reference of a decision rule that does not come from the protocol's own fiche."""

    source_id: str
    page: int = Field(ge=1)
    quote: str = Field(min_length=1)


class Technique(_Strict):
    """How to perform a gesture: exact quotes of a technique fiche of the same document."""

    section_code: str
    section_title: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    instructions: tuple[str, ...] = Field(min_length=1)
    title: dict[ResponseLanguage, str]
    text: Wording
    self_title: dict[ResponseLanguage, str] = Field(default_factory=dict)
    self_text: Wording = Field(default_factory=dict)  # said to the hurt person, when they are the user

    def words(self, *, to_victim: bool) -> tuple[dict[ResponseLanguage, str], Wording]:
        """Title and text to show."""
        return (self.self_title, self.self_text) if to_victim and self.self_text else (self.title, self.text)


class Step(_Strict):
    id: Name
    # Short label written by the team (not a quote), so that the step can be
    # recognised in the four languages.
    title: dict[ResponseLanguage, str]
    # Bullets keep the marks of the source: "o " and "§ " are its sub-levels.
    instructions: tuple[str, ...] = ()
    text: Wording = Field(default_factory=dict)  # the same instructions, as the user reads them
    self_text: Wording = Field(default_factory=dict)  # the same, when the user is the hurt person
    techniques: tuple[Technique, ...] = ()
    question: Name | None = None
    # choice -> next step. Empty for a final step ("keep watching until help arrives").
    next: dict[Name, Target] = Field(default_factory=dict)
    # Followed instead of showing this step when the person is known to be unresponsive.
    if_unconscious: Target | None = None
    # Other steps whose texts may answer a question asked here. Never a gesture that the rules
    # have not chosen yet: a question about tourniquets must not teach one too early.
    explains: tuple[Target, ...] = ()
    rule_sources: tuple[SourceQuote, ...] = ()

    @property
    def is_final(self) -> bool:
        return not self.next

    def words(self, *, to_victim: bool) -> Wording:
        return self.self_text if to_victim and self.self_text else self.text


class StructuredProtocol(_Strict):
    category: EmergencyType
    source_id: str
    source_title: str
    section_code: str
    section_title: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    entry: Name
    steps: tuple[Step, ...] = Field(min_length=1)

    def step(self, step_id: str) -> Step:
        return next(s for s in self.steps if s.id == step_id)
