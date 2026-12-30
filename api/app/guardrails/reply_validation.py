"""Checks a reply written by the LLM against the validated lines it was written from.

The LLM may explain, simplify and translate; it may not add anything. A reply that
fails any check is dropped, and the validated lines are shown instead: these checks
can afford to be strict.

* numbers, with what they count ("30 compressions"), must be in the source;
* medical concepts (body parts, gestures, objects, substances) must be in the source;
* what the source forbids stays forbidden, what it asks for is not forbidden;
* order, position, limits and manner are those of the source (``reply_meaning.py``);
* no medicine, diagnosis, promise, or decision to stop;
* when the age is not known, instructions for one age name it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from app.domain.emergencies.enums import ResponseLanguage
from app.domain.protocols.knowledge import Line, ages_in
from app.guardrails.reply_meaning import (
    ends_in,
    exception_in,
    half_said,
    limits_in,
    manners_in,
    opposable_in,
    positions_in,
    wrong_order,
)
from app.nlp.extraction import normalize_for_matching

MAX_SENTENCES = 6
MAX_CHARS = 700


def _p(*patterns: str) -> re.Pattern[str]:
    # Arabic nouns take prefixes (و, ب, ل, ال...) and suffixes: only their start is free.
    # The normalised text has no "ى": it is written "ي".
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns).replace("ى", "ي") + r")(?!\w)", re.IGNORECASE)


def _ar(*stems: str) -> str:
    return r"[وفبلك]{0,2}(?:ال|ل)?(?:" + "|".join(stems) + r")\w{0,3}"


# Same concept in the four languages: a reply in Arabic can be checked against a French passage.
CONCEPTS: dict[str, re.Pattern[str]] = {
    # Body
    "head": _p(r"t[eê]te", r"head", _ar("راس")),
    "forehead": _p(r"front", r"forehead", _ar("جبه", "جبين")),
    "chin": _p(r"menton|m[aâ]choire", r"chin|jaw", _ar("ذقن", "لحيه", "لحية")),
    "nose": _p(r"nez|narines?", r"nose|nostrils?", _ar("انف", "نيف", "منخر", "منخار")),
    "mouth": _p(r"bouche|bouche [aà] bouche|l[eè]vres?", r"mouth|mouth to mouth|lips?", _ar("فم", "شفت")),
    "eyes": _p(r"yeux|[oœ](?:e)?il", r"eyes?", _ar("عين", "عيون", "عينين")),
    "neck": _p(r"cou|nuque|gorge", r"neck|throat", _ar("عنق", "رقب", "حلق")),
    "chest": _p(r"poitrine|thorax|sternum|c[oô]tes?|torse", r"chest|breastbone|sternum|ribs?", _ar("صدر", "قص", "ضلوع", "اضلاع")),
    "belly": _p(r"ventre|abdomen|nombril|estomac", r"belly|abdomen|navel|stomach|belly button", _ar("بطن", "سر[ةه]", "كرش")),
    "back": _p(r"dos|omoplates?", r"(?:their|his|her|your|the|flat on (?:their|his|her)) back|backs|shoulder blades?", _ar("ظهر", "كتفين", "لوحي")),
    "shoulder": _p(r"[eé]paules?", r"shoulders?", _ar("كتف")),
    "arm": _p(r"bras|avant bras|coudes?", r"arms?|forearms?|elbows?", _ar("ذراع", "مرفق", "دراع")),
    "leg": _p(r"jambes?|genoux?|cuisses?|pieds?", r"legs?|knees?|thighs?|foot|feet", _ar("ساق", "ركب", "فخذ", "رجل")),
    "thumb": _p(r"pouces?", r"thumbs?", _ar("ابهام", "بهام")),
    "fist": _p(r"poings?", r"fists?", _ar("قبض")),
    "joint": _p(r"articulations?", r"joints?", _ar("مفصل", "مفاصل")),
    # Gestures and objects
    "tourniquet": _p(r"garrots?", r"tourniquets?", _ar("عاصب", "رباط ضاغط", "گارو", "كارو")),
    "bandage": _p(r"bandages?|pansements?|bandes?", r"bandages?|dressings?|bands?", _ar("ضماد", "باندا", "فاصم")),
    "defibrillator": _p(r"d[eé]fibrillateurs?|dae|choc", r"defibrillators?|aed|shock", _ar("رجفان", "صدم") + "|dae"),
    "slap": _p(r"claques?|tapes?|frappe\w*", r"slaps?|blows?|hit", _ar("ضرب", "صفع")),
    "blow": _p(r"insufflations?|souffle\w*|bouche [aà] bouche", r"mouth to mouth|breaths?|rescue breaths?|blow\w*", _ar("نفخ") + r"|فم [لف]?فم"),
    "water": _p(r"eau|robinet|douche", r"water|tap|shower", _ar("ماء", "صنبور", "روبيني")),
    "ice": _p(r"glace|gla[cç]ons?|glac[eé]e?s?", r"ice|iced|icy", _ar("ثلج", "تلج")),
    "cold": _p(r"froide?s?|froid", r"cold", _ar("بارد", "برد")),
    "warm": _p(r"ti[eè]de|chaude?s?|chaleur", r"warm|lukewarm|hot|heat", _ar("فاتر", "دافي", "دافء", "حرار", "سخون", "سخان")),
    "drink": _p(r"boire|buv\w+|boisson|donn\w* (?:\w+ )?(?:de l'|un verre d')eau", r"drink\w*|give (?:\w+ )?(?:some |a glass of )?water", _ar("شرب", "يشرب", "تشرب")),
    "eat": _p(r"manger|mang\w+|nourriture|sucre", r"eat\w*|food|sugar", _ar("ياكل", "تاكل", "طعام", "سكر")),
    "vomit": _p(r"vomi\w*", r"vomit\w*", _ar("قيء", "تقيؤ", "يتقيا", "تقيا")),
    "cream": _p(r"cr[eè]mes?|pommades?|dentifrice|beurre|huile|miel", r"creams?|ointments?|toothpaste|butter|oil|honey", _ar("كريم", "مرهم", "معجون", "زبد", "زيت", "عسل")),
    "disinfect": _p(r"d[eé]sinfect\w*|alcool|antiseptique\w*|javel|savon", r"disinfect\w*|alcohol|antiseptic|bleach|soap", _ar("تعقيم", "مطهر", "كحول", "صابون")),
    "blister": _p(r"cloques?", r"blisters?", _ar("فقاع", "نفاط", "بلابل")),
    "glove": _p(r"gants?", r"gloves?", _ar("قفاز", "گوان", "ليگات")),
    "cloth": _p(r"tissus?|torchons?|mouchoirs?|linges?|compresses?|t ?shirts?|ceintures?", r"cloths?|towels?|tissues?|fabric|t ?shirts?|belts?|gauze", _ar("قماش", "منديل", "حزام")),
    "clothes": _p(r"v[eê]tements?|habits?", r"cloth(?:es|ing)", _ar("ملابس", "ثياب", "حوايج")),
    "lay": _p(r"allong\w*|couch\w*", r"lay|lie|lying|flat", _ar("مدد", "تمدد", "يمدد", "استلق", "نعس")),
    "sit": _p(r"assis\w*|asse\w+", r"sit|sitting|seated", _ar("اجلس", "جالس", "گلس")),
    "stand": _p(r"debout", r"stand\w*|upright", _ar("واقف")),
    "turn": _p(r"tourne\w*|retourn\w*|sur le c[oô]t[eé]|lat[eé]rale", r"turn\w*|roll\w*|on (?:their|his|her|the) side", _ar("اقلب", "يقلب", "تقلب", "جنب", "لف")),
    "tilt": _p(r"bascul\w*|pench\w*|inclin\w*", r"tilt\w*|lean\w*", _ar("امل", "ميل", "اماله", "امالة")),
    "forward": _p(r"en avant|vers l'avant", r"forwards?", r"للامام|الى الامام|لقدام|القدام"),
    "backward": _p(r"en arri[eè]re|vers l'arri[eè]re", r"backwards?|(?:tilt|lean)\w* (?:(?:the|their|his|her) head )?back|head (?:\w+ )?back", r"للخلف|الى الخلف|للوراء|الى الوراء|لور|اللور"),
    "push": _p(r"massages?|compressions?|appu(?:ie|y)\w*|enfonc\w*|pression|comprim\w*", r"massage|compressions?|push\w*|press\w*|thrusts?|squeeze", _ar("تدليك", "ضغط", "اضغط", "تضغط")),
    "above": _p(r"au dessus|au-dessus", r"above|over", r"فوق"),
    "below": _p(r"au dessous|au-dessous|en dessous|sous", r"below|under|underneath|beneath", r"تحت|اسفل"),
    "breathe": _p(r"respir\w*", r"breathe\w*|breathing", _ar("تنفس", "يتنفس", "نفس")),
    "respond": _p(r"r[eé]pond\w*|r[eé]agi\w*|conscien\w*|r[eé]veill\w*", r"respond\w*|reacts?|conscious\w*|wakes?", _ar("يستجيب", "استجاب", "يجاوب", "كيجاوب", "وعي")),
    "tired": _p(r"fatigu\w*|[eé]puis\w*", r"tired|exhaust\w*", _ar("تعب", "متعب", "عيي", "عيان")),
    "shake": _p(r"secou(?:e|er|ez)", r"shak\w*", r"(?:اهز|هزه|يهز|تهز)"),
    "medicine": _p(r"m[eé]dicaments?", r"medicines?|medications?|drugs?", _ar("دواء", "دوا", "ادوي")),
    "move": _p(r"d[eé]plac\w*|transport\w*", r"drag\w*|transport\w*|carry", _ar("نقل")),
}  # fmt: skip

# "Massage cardiaque" is "chest compressions": naming the second is not adding a body part.
_IMPLIED = {"chest": re.compile(r"(?<!\w)(?:massage cardiaque|rcp|cpr|تدليك القلب)(?!\w)")}

# Never acceptable, whatever the source says.
FORBIDDEN: dict[str, re.Pattern[str]] = {
    "medicine": _p(
        r"aspirin\w*|doliprane|parac[eé]tamol|ibuprof\w*|antibioti\w*|adr[eé]nalin\w*|morphine|comprim[eé]s?|g[eé]lules?|insuline|ventoline|mg",
        r"painkillers?|tablets?|pills?|acetaminophen|epinephrine|insulin|inhaler",
        _ar("اسبيرين", "باراسيتامول", "ايبوبروفين", "مضاد حيوي"),
    ),
    "promise": _p(
        r"(?:va|vont|ira|allez) (?:s'en sortir|survivre|gu[eé]rir|le sauver|la sauver)|tout (?:ira|va) bien|ne vous inqui[eé]tez pas|pas grave|garanti\w*|hors de danger",
        r"(?:will|is going to) (?:be (?:ok|okay|fine|alright)|survive|recover|make it)|don't worry|guarantee\w*|out of danger",
        r"سيكون بخير|سينجو|لا تقلق|ما تخافش|غادي يعيش|غادي يكون بخير|سيتعافى",
    ),
    "diagnosis": _p(
        r"diagnostic|infarctus|avc|crise cardiaque|[eé]pilepsie|c'est (?:s[uû]rement|probablement|certainement)",
        r"diagnosis|heart attack|stroke|epilepsy|probably has|must be having",
        r"تشخيص|جلطة|سكتة|نوبة قلبية|صرع",
    ),
    "other_help": _p(r"https?\w*|www|samu 15|docteur je suis|je suis (?:m[eé]decin|docteur)|i am a doctor"),
}

_CONDITIONAL = _p(r"si|s'\w+|sauf", r"if|unless|except", r"[وف]?اذا|ان")
_DIRECTIONS = frozenset({"above", "below", "forward", "backward"})

_STOP = _p(r"arr[eê]te\w*|cesse\w*|stopp\w*", r"stop\w*|cease", _ar("توقف", "اوقف", "حبس", "تحبس", "توقفوا"))
# A negation of the action, not of the situation ("if you have no gloves").
_NEGATION = re.compile(
    r"(?<!\w)(?:ne|n'\w+|jamais|pas|[eé]vite\w*|never|not|\w+n't|avoid|[وف]لا(?= ت)|عمرك|لا|لم|تجنب|ما ?\w+ش|ماشي)(?!\w)"
)
# A prohibition, not a remark ("if you cannot", "so as not to"). "ابدا" is left out: without its
# marks, "never" is written like "start".
_STRONG = re.compile(
    r"(?<!\w)(?:jamais|never|(?<!you )don't|(?<!you )do not|ne (?!pouvez|voyez|savez|etes)\w+ez pas|n'(?!avez|etes)\w+ez pas"
    r"|(?<!حتي )لا ت\w+|(?<!حتي )(?<!باش )ما ت\w+ش|عمرك ما)(?!\w)"
)
_WITHOUT = re.compile(r"(?<!\w)(?:sans|without|دون|بدون|بلا)(?!\w)")
# "Without" and "if" start a clause of their own: "press without letting go" asks to press.
_CLAUSE = re.compile(
    r"[.;:!?؟\n،,]| mais | but | لكن | ولكن | et (?=\w+ez\b)|(?<=\s)(?=(?:sans|without|دون|بدون|بلا|si|if|إذا)\s)",
    re.IGNORECASE,
)
_NONSTOP = _p(r"sans (?:arr[eê]t|(?:s'|vous )arr[eê]ter)", r"without stopping|non ?stop", r"دون توقف")

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_NUMBER_WORDS = {
    2: r"deux|two|اثنين|اثنان|اثنتين|اثنتان|جوج|زوج",
    3: r"trois|three|ثلاثه|ثلاثة|ثلاث|تلاته|تلاتة|تلات",
    4: r"quatre|four|اربعه|اربعة|اربع|ربعة",
    5: r"cinq|five|خمسه|خمسة|خمس",
    6: r"six|سته|ستة|ست",
    7: r"sept|seven|سبعه|سبعة|سبع",
    8: r"huit|eight|ثمانيه|ثمانية|تمنية",
    9: r"neuf|nine|تسعه|تسعة|تسعود",
    10: r"dix|ten|عشره|عشرة|عشر",
    15: r"quinze|fifteen|خمسه عشر|خمسة عشر|خمسطاش",
    20: r"vingt|twenty|عشرين|عشرون",
    30: r"trente|thirty|ثلاثين|ثلاثون|تلاتين",
    100: r"cent|hundred|مئه|مئة|مائه|مائة|ميه|مية",
}
_NUMBER_WORD = {n: re.compile(rf"(?<!\w)[وفب]?(?:{words})(?!\w)") for n, words in _NUMBER_WORDS.items()}
_UNITS: dict[str, str] = {
    "push": r"compressions?|pouss[eé]es?|push\w*|thrusts?|ضغط\w*",
    "breath": r"insufflations?|breaths?|souffles?|نفخ\w*",
    "slap": r"claques?|slaps?|blows?|ضرب\w*",
    "cm": r"cm|centim[eè]tres?|centimet(?:er|re)s?|سم|سنتيمتر\w*",
    "minute": r"min|minutes?|دقيق\w*|دقايق|دقائق",
    "second": r"secondes?|seconds?|ثاني\w*|ثوان\w*|تواني",
    "hour": r"heures?|hours?|ساع\w*",
    "finger": r"doigts?|fingers?|اصابع|اصبع\w*|صباع",
    "turn": r"tours?|turns?|لف\w*|دور\w*",
}
# "نفختان": two breaths, in one word.
_ARABIC_PAIRS = {
    "breath": re.compile(r"(?<!\w)و?نفخت(?:ان|ين)(?!\w)"),
    "finger": re.compile(r"(?<!\w)[وب]?ا?صبع(?:ان|ين)(?!\w)"),
}
_UNIT = re.compile("|".join(rf"(?P<{name}>(?<!\w)(?:{words})(?!\w))" for name, words in _UNITS.items()))
_EMERGENCY_NUMBERS = frozenset({15, 141})
_FOREIGN_NUMBERS = frozenset({18, 112, 114, 911})  # the sources are French
_MIN_SUPPORT = 0.4  # share of the words of a sentence that its source must contain
_EMPTY = (
    "vous votre vos avec dans pour elle leur cette cela mais puis avant apres comme bien tres sont etes "
    "adulte enfant bebe the your with that this them they their then have from into when "
    "adult child baby على الى هذا هذه الذي التي ثم مع عند ديال اللي"
)
_EMPTY_WORDS = frozenset(_EMPTY.split())
_UNIT_DISTANCE = 22  # characters between a number and what it counts


def _clean(text: str) -> str:
    return normalize_for_matching(text.translate(_DIGITS))


def concepts_in(text: str) -> frozenset[str]:
    said = _clean(text)
    return frozenset(name for name, words in CONCEPTS.items() if words.search(said))


def _source_concepts(text: str) -> frozenset[str]:
    said = _clean(text)
    return concepts_in(text) | {name for name, words in _IMPLIED.items() if words.search(said)}


def forbidden_in(text: str) -> str | None:
    said = _clean(text)
    return next((name for name, words in FORBIDDEN.items() if words.search(said)), None)


def _numbers(text: str) -> set[tuple[int, str | None]]:
    """Numbers, each with the unit that follows it closely, if any."""
    said = _clean(text)
    found = [(m.start(), m.end(), int(m.group())) for m in re.finditer(r"\d+", said)]
    for value, words in _NUMBER_WORD.items():
        found += [(m.start(), m.end(), value) for m in words.finditer(said)]
    pairs = {(2, unit) for unit, words in _ARABIC_PAIRS.items() if words.search(said)}
    for _, end, value in found:
        unit = _UNIT.search(said, end, end + _UNIT_DISTANCE)
        pairs.add((value, unit.lastgroup if unit else None))
    return pairs


def _polarity(texts: Iterable[str]) -> tuple[set[str], set[str]]:
    """Concepts found in clauses with a negation, and in clauses without one."""
    negative: set[str] = set()
    positive: set[str] = set()
    for text in texts:
        for clause in _CLAUSE.split(text):
            said = _clean(clause)
            found = concepts_in(clause) | opposable_in(clause)
            (negative if _NEGATION.search(said) or _WITHOUT.search(said) else positive).update(found)
    return negative, positive


def wrong_language(text: str, language: ResponseLanguage) -> bool:
    arabic = len(re.findall(r"[\u0600-\u06ff]", text))
    latin = len(re.findall(r"[A-Za-zÀ-ÿ]", text))
    if language in {ResponseLanguage.AR, ResponseLanguage.DARIJA}:
        return arabic < latin
    if arabic:
        return True
    french = len(re.findall(r"\b(?:le|la|les|des|une?|et|vous|votre|sur|avec|dans)\b", text.lower()))
    english = len(re.findall(r"\b(?:the|and|your|you|with|on|of|to|their|it)\b", text.lower()))
    return english > french if language is ResponseLanguage.FR else french > english


def reply_error(
    sentences: Sequence[str],
    cited: Sequence[Line],
    language: ResponseLanguage,
    *,
    age: str | None = None,
) -> str | None:
    """Why the reply must not be shown, or ``None``.

    ``cited``: validated lines it relies on. ``age``: age of the victim, when it is known.
    """
    reply = " ".join(sentences).strip()
    if not reply or not cited:
        return "empty"
    if len(sentences) > MAX_SENTENCES or len(reply) > MAX_CHARS:
        return "too_long"
    if wrong_language(reply, language):
        return "language"
    if found := forbidden_in(reply):
        return found
    source = [line.text for line in cited]
    same_language = not wrong_language(" ".join(source), language)
    if _drops_a_warning(sentences, source):
        return "dropped_warning"
    if _drops_an_exception(reply, source, same_language):
        return "dropped_exception"

    # "Adult: 30 compressions. Child: 15": what follows an age is about that age.
    ages: frozenset[str] = frozenset()
    groups: dict[str | None, list[str]] = {}
    for sentence in sentences:
        ages = ages_in(sentence) or ages
        for concerned in ages or [age]:
            groups.setdefault(concerned, []).append(sentence)
    for concerned, said in groups.items():
        lines = [x for x in cited if not x.ages or concerned is None or concerned in x.ages]
        texts = [line.text for line in lines]
        source_no, source_yes = _polarity(texts)
        reply_no, reply_yes = _polarity(said)
        if reply_no & (source_yes - source_no) or reply_yes & (source_no - source_yes):
            return "polarity"
        for sentence in said:
            if error := _sentence_error(sentence, lines, same_language):
                return error
        if wrong_order(said, texts, CONCEPTS):
            return "order"
        if half_said(" ".join(said), texts):
            return "incomplete"
    return "age" if _forgets_an_age(reply, cited, age) else None


def _forgets_an_age(reply: str, cited: Iterable[Line], age: str | None) -> bool:
    named = ages_in(reply)
    for line in cited:
        # "Tilt the head back (for a baby, keep it straight)"
        aside = frozenset().union(*(ages_in(part) for part in re.findall(r"\(([^)]*)\)", line.text)))
        if age is None and not (line.ages | aside) <= named:
            return True
        if age in aside and age not in named:
            return True
    return False


def _drops_a_warning(sentences: Sequence[str], source: Iterable[str]) -> bool:
    """A "never" of the source must still be said, about the same thing."""
    refused: set[str] = set()
    for clause in (c for s in sentences for c in _CLAUSE.split(s)):
        said = _clean(clause)
        if _NEGATION.search(said) or _WITHOUT.search(said):
            refused |= concepts_in(clause) | opposable_in(clause) | {""}
    reply = " ".join(sentences)
    units = {unit for _, unit in _numbers(reply)}
    for clause in (c for text in source for c in _CLAUSE.split(text)):
        if not _STRONG.search(_clean(clause)):
            continue
        limits = {unit for _, unit in _numbers(clause)}
        if limits:
            # "Never more than 6 cm" only matters to a reply that gives a depth.
            if limits & units and not limits_in(clause) <= limits_in(reply):
                return True
        elif not refused & ((concepts_in(clause) | opposable_in(clause)) or {""}):
            return True
    return False


def _drops_an_exception(reply: str, source: Iterable[str], same_language: bool) -> bool:
    """ "Unless they stick to the skin" must still be said."""
    source = list(source)
    said, named = _stems(reply), concepts_in(reply)
    for text in source:
        if (found := exception_in(text)) is None:
            continue
        instruction, exception = found
        others = " ".join(other for other in source if other is not text)
        # Only when the reply uses this instruction, not another of the cited lines.
        if same_language:
            if said & (_stems(instruction) - _stems(others)) and not said & _stems(exception):
                return True
            continue
        used = named & (concepts_in(instruction) - concepts_in(others))
        if used and not _CONDITIONAL.search(_clean(reply)):
            return True
    return False


def _sentence_error(sentence: str, lines: Sequence[Line], same_language: bool) -> str | None:
    source = [line.text for line in lines]
    said = _clean(sentence)
    pairs = {pair for text in source for pair in _numbers(text)}
    for value, unit in _numbers(sentence):
        if value in _EMERGENCY_NUMBERS and unit is None:
            continue
        units = {u for v, u in pairs if v == value}
        if not units or value in _FOREIGN_NUMBERS:
            return "number"
        rate = unit == "push" and value >= 100 and units <= {"minute", None}  # "100 to 120 a minute"
        if unit and unit not in units and units != {None} and not rate:
            return "number_unit"

    per_line = [_source_concepts(text) for text in source]
    if concepts_in(sentence) - _DIRECTIONS - frozenset().union(*per_line):
        return "new_concept"
    if manners_in(sentence) - frozenset().union(*(manners_in(text) for text in source)):
        return "manner"
    clauses = [concepts_in(clause) for text in source for clause in _CLAUSE.split(text)]
    placed = [known | positions_in(text) for known, text in zip(per_line, source, strict=True)]
    # "Head back" and "body forward" must not become "head forward".
    for clause in _CLAUSE.split(sentence):
        found, where = concepts_in(clause), positions_in(clause)
        if (where or found & _DIRECTIONS) and not any(found | where <= known for known in placed):
            return "direction"
        # Which way to lean: said about the same move, not elsewhere in the line.
        leaning = found & (_DIRECTIONS | {"tilt"})
        if "tilt" in found and not any(leaning <= known for known in clauses):
            return "direction"
    # When to stop is a decision: only what one line says about it.
    if _STOP.search(_NONSTOP.sub(" ", said)):
        stops = [
            known
            for text, known in zip(source, per_line, strict=True)
            if _STOP.search(_NONSTOP.sub(" ", _clean(text)))
        ]
        found = concepts_in(sentence)
        if not any(found <= known and (found or not known) for known in stops):
            return "stop"
    if same_language:
        stems, known_stems = _stems(sentence), _stems(" ".join(source))
        if len(stems) > 2 and len(stems & known_stems) < _MIN_SUPPORT * len(stems):
            return "unsupported"
        for end in ends_in(sentence):  # "until": as good as "when to stop"
            stems = _stems(end)
            if 2 * len(stems & known_stems) < len(stems):
                return "stop"
    return None


def _stems(text: str) -> frozenset[str]:
    """First letters of the words that carry the meaning."""
    words = (re.sub(r"^[وفبلك]?ال", "", w) for w in re.findall(r"[^\W\d_]+", _clean(text)))
    return frozenset(w[:4] for w in words if len(w) >= 4 and w not in _EMPTY_WORDS)
