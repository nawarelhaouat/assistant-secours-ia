"""Short typed replies ("oui", "la", "c'est fait") read without the LLM.

Only a whole message that is exactly a known word is accepted: "oui mais il ne
respire plus" carries new information and goes to the classifier. "ok" is not
"done": it often only means that an explanation was understood.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.domain.protocols.models import DONE
from app.domain.protocols.questions import NO, UNKNOWN, YES, Texts
from app.nlp.extraction import normalize_for_matching

_WORDS: dict[str, tuple[str, ...]] = {
    YES: ("oui", "ouais", "yes", "yeah", "نعم", "اجل", "اه", "ايه", "اييه", "na3am", "ah", "iyeh", "iyyeh"),
    NO: ("non", "no", "nope", "لا", "كلا", "la", "lla"),
    UNKNOWN: (
        "je ne sais pas",
        "je sais pas",
        "i don't know",
        "i dont know",
        "لا اعرف",
        "لا ادري",
        "ما عرفتش",
        "معرفتش",
        "ma3reftch",
        "ma 3reftch",
        "ma3raftch",
    ),
    DONE: (
        "c'est fait",
        "fait",
        "done",
        "تم",
        "درتها",
        "صافي",
        "derteha",
        "dertha",
        "safi",
    ),
}


def read_reply(text: str, choices: Mapping[str, Texts]) -> str | None:
    """Choice named by ``text`` among those offered, or ``None``."""
    said = normalize_for_matching(text)
    for choice, labels in choices.items():
        # "Non (enceinte, obèse ou alitée)" is also chosen by a plain "non".
        wordings = {x for label in labels.values() for x in (label, label.split("(")[0])}
        if said in {normalize_for_matching(x) for x in wordings}:
            return choice
    for choice, words in _WORDS.items():
        if choice in choices and said in {normalize_for_matching(w) for w in words}:
            return choice
    return None
