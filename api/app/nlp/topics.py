"""Corrects the text that the LLM chose for a question, with the words of the question.

"How do I tilt the head?" names a head and a tilt: a text that speaks of neither is the
wrong one when another open text does. Every candidate is a validated text that the step
opens, so the worst case is an answer beside the question, never a new instruction.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import replace

from app.domain.conversation import Intent
from app.domain.protocols.knowledge import Line, Topic, answer_lines
from app.guardrails.reply_validation import concepts_in
from app.nlp.extraction import normalize_for_matching

# What a question asks for, and how a line that says it looks.
_HAND = re.compile(
    r"\b(?:mains?|doigts?|hands?|fingers?|paume|talon)\b|(?<!\w)[وبال]{0,3}(?:يد|أصابع|اصابع|صباع)\w{0,3}(?!\w)"
)
_CUES: dict[str, tuple[re.Pattern[str], re.Pattern[str]]] = {
    "hand": (_HAND, _HAND),
    "pace": (
        re.compile(r"rythme|vitesse|fr[eé]quence|how fast|\brate\b|rhythm|وتير[هة]|سرع[هة]|ايقاع"),
        re.compile(r"\b120\b"),
    ),
    "stop": (
        re.compile(r"arr[eê]te|\bstop|\bjusqu'[aà] quand|until when|توقف|نحبس|نوقف"),
        re.compile(r"jusqu'[aà]|\buntil\b|حتى"),
    ),
    "depth": (
        re.compile(r"profond|how (?:deep|hard)|quelle force|عمق|شحال نضغط"),
        re.compile(r"\d+ ?(?:cm|centi|سم|سنتي)"),
    ),
    "distance": (
        re.compile(r"distance|how far|مساف[هة]|بعد من"),
        re.compile(r"\d+ ?(?:cm|centi|سم|سنتي)"),
    ),
    "breaths": (
        re.compile(r"how many breaths|combien (?:d'insufflations|de souffles)|كم نفخ[هة]|شحال من نفخ[هة]"),
        re.compile(r"\b30\b"),
    ),
    "product": (
        re.compile(
            r"dentifrice|cr[eè]mes?|pommade|beurre|huile|miel|yaourt|blanc d'?(?:e|\u0153)uf|\u0153uf|gla[cç]ons?|glace|biafine|toothpaste|cream|ointment|butter|\\boil\\b|honey|\\bice\\b|\\begg|معجون|كريم|زبد[هة]|زيت|عسل|ثلج|بيض|ma3joun|zebda|3sel|zit"
        ),
        re.compile(r"aucun produit|any product|اي منتج|أي منتج|حتى حاجة بلا"),
    ),
    "bleeding_again": (
        re.compile(
            r"re+ssaign|resaign|saigne\w* (?:encore|de nouveau|[aà] nouveau|toujours)|bleed\w* again|(?:start|still) \w*bleed|(?:عاد|عاود|رجع) \S*(?:نزيف|دم|يسيل|ينزف)"
        ),
        re.compile(r"reste arr[eê]t|bleeding stays|(?:باقي|بقي|زال|يزال|ظل|يظل)\S* \S*(?:متوقف|حابس|واقف)"),
    ),
    "duration": (
        re.compile(r"combien de temps|how long|كم من الوقت|شحال ديال الوقت"),
        re.compile(r"\bminutes?\b|دقيق|دقايق"),
    ),
}
# One line answers these, whatever the LLM found.
_CLEAR = frozenset({"product", "bleeding_again"})
_CANNOT = re.compile(
    r"(?<!\w)(?:(?:peux|pouvez|veux|voulez|arrive|arrivez|ai|avez|a) pas|can'?t|cannot|don'?t (?:have|want)"
    r"|have no|no \w+ here"
    r"|لا (?:استطيع|تستطيع|يمكنك|املك|اريد)"
    r"|لم تستطع|ليس (?:لدي|عندي)|ما ?(?:نقدرش|تقدرش|قدرتيش|قدرتش|عنديش|كاينش|بغيتش))(?!\w)"
)
_IF = re.compile(r"\bsi\b")
# "Clean if you have one", not "5 to 7 cm if possible".
_CONDITION = re.compile(r"si vous en avez")


def _named(text: str) -> frozenset[str]:
    """Things that a question names. Somebody without a bandage looks for a cloth."""
    found = concepts_in(text)
    return found | {"cloth"} if "bandage" in found else found


def _in_question(text: str) -> frozenset[str]:
    said = normalize_for_matching(text)
    return _named(text) | {name for name, (asked, _) in _CUES.items() if asked.search(said)}


def _in_line(text: str) -> frozenset[str]:
    said = normalize_for_matching(text)
    return concepts_in(text) | {name for name, (_, told) in _CUES.items() if told.search(said)}


def choose_topic(
    question: str,
    topics: Sequence[Topic],
    index: int | None,
    chosen: Sequence[int],
    intents: Collection[str],
) -> tuple[int | None, tuple[int, ...]]:
    """Text and lines that answer: the choice of the LLM, unless the words contradict it."""
    asked = _in_question(question)
    if index is not None and index >= len(topics):
        index = None
    if not asked:
        return index, tuple(chosen)
    # "How many", "how fast", "my hands" say more than the name of the gesture.
    precise = asked & _CUES.keys()
    scores = [
        [len(asked & (told := _in_line(line.text))) + len(asked) * len(precise & told) for line in t.lines]
        for t in topics
    ]
    enough = len(asked) if precise and any(s > len(asked) for t in scores for s in t) else 1
    if index is not None and (highest := max(scores[index], default=0)) >= enough:
        hit = tuple(i for i, score in enumerate(scores[index]) if score == highest)
        if highest > len(asked) and chosen and not set(hit) & set(chosen):
            return index, hit  # the right text, but not the line that says what is asked
        return index, tuple(chosen)
    common = max((len(asked & _in_line(line.text)) for t in topics for line in t.lines), default=0)
    best = max(range(len(topics)), key=lambda i: max(scores[i], default=0), default=None)
    top = max(scores[best], default=0) if best is not None else 0
    # One common word is not enough when the LLM says that no text answers.
    sure = (
        common > 1
        or bool(precise & _CLEAR and top > len(asked))
        or (len(asked - {"bandage"}) == 1 and Intent.ASK_OTHER not in intents)
    )
    if best is None or not top or (index is None and not sure):
        return index, tuple(chosen)
    return best, tuple(i for i, score in enumerate(scores[best]) if score == top)


def lines_for(
    question: str,
    topic: Topic,
    french: Topic,
    chosen: Sequence[int],
    intents: Collection[str],
    age: str | None,
) -> tuple[Line, ...]:
    """Validated lines to show word for word. Empty: the text does not help this user.

    ``french``: the same text in French. A line has the same number in every language, so the
    conditions are read in one language only.
    """
    lacks = Intent.MISSING_RESOURCE in intents and Intent.ASK_HOW not in intents
    if lacks or _CANNOT.search(normalize_for_matching(question)):
        instead = _without_it(question, french)
        if instead:
            return answer_lines(replace(topic, procedure=False), instead, age)
        if lacks:  # explaining the same thing again would be no answer
            return ()
    return answer_lines(topic, chosen, age)


def _without_it(question: str, topic: Topic) -> tuple[int, ...]:
    """Lines that say what to do when what the user lacks is missing ("if you cannot...")."""
    asked = _named(question)
    said = {
        i: normalize_for_matching(line.text)
        for i, line in enumerate(topic.lines)
        if asked & concepts_in(line.text)
    }
    exact = tuple(i for i, text in said.items() if _CANNOT.search(text) and _IF.search(text))
    return exact or tuple(
        i for i, text in said.items() if _CONDITION.search(text) and not topic.lines[i].ages
    )
