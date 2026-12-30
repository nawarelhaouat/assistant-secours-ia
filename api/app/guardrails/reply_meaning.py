"""What words alone do not show: how, where, how long and in which order.

``reply_validation.py`` checks that a reply names the same things as its source. "2 breaths,
then 30 pushes" or "head leaning back" name the same things and are wrong. The vocabulary
below is closed: a direction, a limit or a manner that the source does not give is refused.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise, product

from app.nlp.extraction import normalize_for_matching


def fold(text: str) -> str:
    """Text without punctuation, case, French accents or Arabic letter variants."""
    return _strip(normalize_for_matching(text))


def _strip(text: str) -> str:
    bare = unicodedata.normalize("NFD", text)
    return "".join(c for c in bare if not unicodedata.combining(c)).replace("ى", "ي").replace("œ", "oe")


def _q(*patterns: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(_strip(p) for p in patterns) + r")(?!\w)")


# Where: must be said by one line of the source, with the same things around it.
POSITIONS: dict[str, re.Pattern[str]] = {
    "upwards": _q(r"vers le (?:haut|ciel|plafond)", r"upwards?|(?:face|palms?|facing) up", r"[وف]?(?:الي|نحو) الاعلي|للاعلي|لفوق"),
    "downwards": _q(r"vers le (?:bas|sol)", r"downwards?|(?:face|palms?|facing) down", r"[وف]?(?:الي|نحو) (?:الاسفل|الارض)|للاسفل|لتحت"),
    "higher": _q(r"plus (?:haute?s?|elevee?s?)", r"higher", r"اعلي من"),
    "lower": _q(r"plus bas(?:se)?s?", r"lower than", r"اخفض|اسفل من"),
    "upper_half": _q(r"(?:moitie|partie) (?:haute|superieure)|haut du sternum", r"upper (?:half|part)", r"العلوي\w?"),
    "lower_half": _q(r"(?:moitie|partie) (?:basse|inferieure)|bas du sternum", r"lower (?:half|part)", r"السفلي\w?"),
    "lift": _q(r"(?:re|sou)?lev\w+", r"lift\w*|rais(?:e|es|ing)", r"[وف]?(?:ارفع\w*|رفع\w*|مرفوع\w*)"),
    "bring_down": _q(r"(?:r?a)?baiss\w+", r"lower(?:ing)? (?:the|their|his|her)|bring(?:ing)? \w+ \w+ down", r"[وف]?(?:خفض|انزل|تنزيل)\w*"),
    "straight": _q(r"tendu\w*|align\w*|tete droite", r"straight|in line", r"مستقيم\w*|ممدود\w*|مد"),
    "bent": _q(r"plie\w*|flechi\w*", r"bent|bend\w*", r"مثني\w*|اثن"),
    "in_front": _q(r"devant", r"in front", r"امام|قدام"),
    "behind": _q(r"derriere", r"behind", r"خلف|ورا|وراء"),
}  # fmt: skip

# How, with what, how much: must be said by the source for this age.
MANNERS: dict[str, re.Pattern[str]] = {
    "other_hand": _q(r"autre main|deux mains", r"other (?:\w+ )?hand|both hands|two hands", r"\w*يد\w* الاخري"),
    "one_hand": _q(r"seule main", r"one hand only|(?:only|just) one hand", r"\w*يد واحده|\w*يد واحدة|يد وحدة"),
    "pinch": _q(r"pinc\w+", r"pinch\w*", r"\w?قرص\w*|\w*فتحتي"),
    "together": _q(r"a la fois", r"both (?:the |their )?(?:mouth|nose)", r"معا"),
    "hard": _q(r"fort(?:e|s|es|ement)?|franchement|fermement", r"hard|firm(?:ly)?", r"بقوة|باحكام"),
    "gentle": _q(r"doucement|leger\w*|delicatement", r"gent(?:ly|le)|softly|light(?:ly)?", r"بلطف|برفق|خفيف\w*"),
    "sudden": _q(r"brusque\w*|brutal\w*", r"sudden\w*|jerk\w*", r"بعنف|عنف|فجاة"),
    "release": _q(r"relach\w*|lachez", r"let(?:ting)? go|releas\w*", r"[وف]?ارخ\w*"),
    "nonstop": _q(r"sans (?:arret|s'arreter|vous arreter|relacher|interruption)", r"without (?:stopping|letting go|a break)|all the time|non ?stop", r"دون توقف|باستمرار"),
    "touch": _q(r"touche[rz]", r"touch", r"\w*لمس\w*"),
    "pierce": _q(r"perce[rz]", r"pop\w*|burst\w*|pierc\w*", r"\w*ثقب\w*"),
    "product": _q(r"produits?", r"products?", r"منتج\w*"),
    "air_in": _q(r"air (?:r?entre|penetre)", r"air (?:coming|going|goes|comes) in", r"دخول الهواء|يدخل الهواء"),
    "one_nostril": _q(r"une (?:seule )?narine", r"(?:one|a|single) nostril", r"فتحة واحدة|منخر واحد"),
    "pulse": _q(r"pouls|battements?", r"pulse|heartbeat", r"نبض\w*"),
    "even_if": _q(r"meme (?:si|s'ils?|s'elles?|sur|au|aux|a la)", r"even (?:if|on|when|with)", r"حتي (?:لو|علي)"),
    "needless": _q(r"pas besoin|inutile|pas necessaire|laisse\w* (?:la |le )?seule?", r"no need|don't need|not necessary|leave them alone", r"لا داعي|لا حاجة"),
    "before": _q(r"(?<!en )(?<!vers )(?<!l')avant(?! bras)", r"before", r"قبل"),
    "after": _q(r"apres(?! (?:ca|cela))", r"after(?! that)", r"بعد(?! ذلك)"),
}  # fmt: skip

# Said with a "never", these words do not mean the contrary.
_NEUTRAL = frozenset({"one_hand", "nonstop", "even_if", "needless", "before", "after"})

_NUMBER = r"(?= (?:\d|un tiers|a third|half|la moitie|ثلث|deux|trois|two|three|six|dix|ten))"
_NOT_MORE = _q(
    r"(?:jamais|pas|non) plus", r"(?:sans|ne|jamais)(?: \w+)? depass\w*", r"(?:never|not|no|don't)(?: \w+){0,3} (?:more|over|exceed)", r"لا [تي]تجاوز\w*"
)  # fmt: skip
_NOT_LESS = _q(r"(?:jamais|pas) moins", r"(?:never|not|no) less")
_LEAST = _q(
    r"au moins|(?:au )?minimum", r"at least", r"علي الاقل|كحد ادني", r"plus de" + _NUMBER, r"plus d'un tiers", r"depass\w*",
    r"(?:more than|over)" + _NUMBER, r"اكثر من|يتجاوز|تجاوز",
)  # fmt: skip
_MOST = _q(
    r"(?:tout )?au plus|(?:au )?maximum|(?:au )?max", r"at most", r"علي الاكثر|كحد اقصي", r"moins de" + _NUMBER, r"moins d'un tiers",
    r"(?:less than|under|up to)" + _NUMBER, r"اقل من",
)  # fmt: skip

_THEN = re.compile(_strip(r"(?<!\w)(?:puis|ensuite|then|and(?= tie )|[وف]?بعد ذلك|من بعد|ثم)(?!\w)"))
_SENTENCE = re.compile(r"(?<=[.!?؟])\s+")
# Moves whose order matters and that have no concept of their own.
_MOVES: dict[str, re.Pattern[str]] = {
    "blow_nose": _q(r"mouche[rz]?", r"blow(?:ing)? (?:the|their|his|her|your) nose", r"\w{0,2}تمخط\w*"),
    "knot": _q(r"noeuds?", r"knots?", r"\w{0,2}عقد\w*"),
    "wrap": _q(r"tours?", r"wrap\w*", r"[وف]?لف\w*"),
    "open": _q(r"ouvr\w+", r"open\w*", r"[وف]?افتح"),
    "cover": _q(r"couvr\w+", r"cover\w*", r"[وف]?غط\w*"),
    "danger": _q(r"danger|electri\w*", r"electric\w*", r"خطر|كهربا\w*|الكهربا\w*"),
}

_HEEL = _q(r"talon", r"heel", r"\w{0,2}كعب")
_BREATHS = _q(r"insufflations?|souffle\w*|bouche a bouche", r"breaths?|mouth to mouth", r"\w{0,2}نفخ\w*")
_UNLESS = re.compile(_strip(r"(?<!\w)(?:sauf|unless|except|الا اذا)(?!\w)"))
_UNTIL = re.compile(_strip(r"(?<!\w)(?:jusqu'\w+|until|till|الي ان|حتي(?! (?:لو|لا)))(?!\w)"))


def positions_in(text: str) -> frozenset[str]:
    return _found(POSITIONS, fold(text))


def manners_in(text: str) -> frozenset[str]:
    """Manners and limits ("at least", "at most")."""
    said = fold(text)
    return _found(MANNERS, said) | limits_in(text)


def opposable_in(text: str) -> frozenset[str]:
    """What becomes wrong when a "never" is added or lost."""
    said = fold(text)
    return (_found(POSITIONS, said) | _found(MANNERS, said)) - _NEUTRAL


def limits_in(text: str) -> frozenset[str]:
    said, found = fold(text), set()
    # "Never more than" is read before "more than".
    for pattern, name in (
        (_NOT_MORE, "at_most"),
        (_NOT_LESS, "at_least"),
        (_LEAST, "at_least"),
        (_MOST, "at_most"),
    ):
        said, times = pattern.subn(" ", said)
        if times:
            found.add(name)
    return frozenset(found)


def _found(vocabulary: Mapping[str, re.Pattern[str]], said: str) -> frozenset[str]:
    return frozenset(name for name, words in vocabulary.items() if words.search(said))


def _moves(said: str, concepts: Mapping[str, re.Pattern[str]]) -> dict[str, int]:
    """Where each move or thing is first named."""
    words = {**concepts, "pinch": MANNERS["pinch"], "touch": MANNERS["touch"], **_MOVES}
    return {name: m.start() for name, pattern in words.items() if (m := pattern.search(said))}


def _order(text: str, concepts: Mapping[str, re.Pattern[str]]) -> dict[str, int]:
    # Accents are kept for the concepts, which are written with them.
    return _moves(normalize_for_matching(text), concepts) | _moves(fold(text), {})


def wrong_order(
    sentences: Sequence[str], source: Sequence[str], concepts: Mapping[str, re.Pattern[str]]
) -> bool:
    """True when the source says "A, then B" and the reply names B before A."""
    whole, written = _order(" ".join(sentences), concepts), _order(" ".join(source), concepts)
    each = [_order(s, concepts) for s in sentences]
    told = [_order(s, concepts) for line in source for s in _SENTENCE.split(line)]

    def reversed_in(said: Mapping[str, int], a: str, b: str) -> bool:
        return a in said and b in said and said[b] < said[a]

    # "Then" in the reply: the source, too, names these things in this order.
    for sentence in sentences:
        parts = [set(_order(p, concepts)) for p in _THEN.split(normalize_for_matching(sentence))]
        for first, second in pairwise(parts):
            for a, b in product(first - second, second - first):
                said_so = any(reversed_in(s, b, a) for s in told)
                if reversed_in(written, a, b) and not said_so:
                    return True

    previous: set[str] = set()
    for sentence in (s for line in source for s in _SENTENCE.split(line)):
        parts = [set(_order(p, concepts)) for p in _THEN.split(normalize_for_matching(sentence))]
        if len(parts) > 1 and not parts[0]:  # "Then, ...": follows the sentence before
            parts[0] = previous
        for i, earlier in enumerate(parts):
            for later in parts[i + 1 :]:
                for a in earlier - later:
                    for b in later - earlier:
                        # When the source also names B first elsewhere, only a sentence with both tells.
                        replies = each if reversed_in(written, a, b) else [whole]
                        if any(reversed_in(said, a, b) for said in replies):
                            return True
        previous = set().union(*parts)
    return False


def half_said(reply: str, source: Iterable[str]) -> bool:
    """True when the reply gives one half of a gesture: 30 pushes without the breaths, one hand of two."""
    said, numbers = fold(reply), set(re.findall(r"\d+", fold(reply)))
    for sentence in (s for line in source for s in _SENTENCE.split(line)):
        parts = [p for p in _THEN.split(fold(sentence)) if p.strip()]
        for first, second in pairwise(parts):
            counted = set(re.findall(r"\d+", first))
            if counted and counted <= numbers and _BREATHS.search(second) and not _BREATHS.search(said):
                return True
    text = fold(" ".join(source))
    two_hands = _HEEL.search(text) and MANNERS["other_hand"].search(text)
    return bool(two_hands and _HEEL.search(said) and not MANNERS["other_hand"].search(said))


def exception_in(text: str) -> tuple[str, str] | None:
    """An instruction, and what follows its "unless"."""
    parts = _UNLESS.split(fold(text), maxsplit=1)
    return (parts[0], parts[1]) if len(parts) == 2 else None


def ends_in(text: str) -> list[str]:
    """What follows "until", in one clause."""
    return [part for part in _UNTIL.split(fold(text))[1:] if part.strip()]
