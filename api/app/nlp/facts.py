"""Intents and facts read by plain keywords: instant, and available without the LLM.

Cautious like ``keywords.py``: a question states no fact, and a negation only
counts where the pattern itself expects it.
"""

from __future__ import annotations

import re

from app.domain.conversation import (
    AVAILABLE,
    CALLED,
    UNAVAILABLE,
    FactName,
    Facts,
    FactSource,
    FactStatus,
    Intent,
    fact,
)
from app.domain.protocols.questions import NO, YES
from app.nlp.extraction import normalize_for_matching
from app.nlp.keywords import ASKS_NEXT, UNFINISHED, find_answer, split_clauses, words

_DISTRESS = words(
    r"scared|afraid|panick?\w*|terrified|stress\w*|oh my god|omg|i can'?t do (?:it|this)",
    r"peur|stress\w*|paniqu\w*|angoiss\w*|au secours|mon dieu|je (?:n'y |n')?(?:arrive|en peux) (?:pas|plus)|j'y arrive pas"
    r"|flipp\w*|perdue? la t[eê]te",
    r"خايف|خايفة|خفت|مخلوع|مخلوعة|مرعوب|مرعوبة|خائف|خائفة|متوتر|متوترة",
    r"khayfa?|khay9a|mkhlou?3a?|makhlou?3a?",
)
_ANGER = words(
    r"con|conne|connard|putain|merde|nul|nulle|ptn|tg|ta gueule|sers? [aà] rien|d[eé]bile|idiote?",
    r"stupid|useless|idiot|fuck\w*|shit|damn",
    r"حمار|غبي|تفو",
)
_ASKS_HOW = words(
    r"comment (?:on |je |tu |il faut |dois je |fai\w*|faut|mass\w*|appu\w*|mett\w*|plac\w*|pos\w*|utilis\w*|le |la |les |l'\w*)\w*",
    r"o[uù] (?:je |on |dois je |il faut |mettre|placer|appuyer|poser)\w*|montre\w* moi|explique\w*(?: moi)?",
    r"how (?:do|to|can|should|does)|show me|where (?:do|should) i",
    r"كيف (?:اضغط|افعل|اضع|اقوم|يمكن\w*)|كيفاش|kifach|kifash|wach kifach",
)
_CONFUSED = words(
    r"(?:comprends?|compris|pige|capte) (?:pas|rien)|quelle [eé]tape|c'est quoi|[cç]a veut dire quoi|perdue?",
    r"(?:don'?t|didn'?t|do not|did not) (?:understand|get)|confused|what (?:step|does)|i'?m lost",
    r"لا افهم|لم افهم|ما ?فهمتش|شنو هي|ma ?fhemtch|mafhmtch",
)

_AGO = r"(?<!depuis )(?<!il y a )(?<!since )(?<!for )(?<!منذ )"
_AGE = re.compile(
    _AGO + r"(?<!\d)(\d{1,3}) ?(?:ans|years?|yrs?|yo|سنة|سنوات|سنين|عام|3am|snin)(?!\w)(?! ago)"
)
_ADULT = words(
    r"(?:mon|ton|son|notre) (?:p[eè]re|mari|grand p[eè]re|papa)|(?:ma|ta|sa|notre) (?:m[eè]re|femme|grand m[eè]re|maman)",
    r"my (?:dad|father|mum|mom|mother|husband|wife|grand(?:father|mother|pa|ma))",
    r"(?:un|une|cette?|l') ?(?:adulte|homme|dame|vieux|vieille)",
    r"[اوب]?(?:ابي|امي|والدي|والدتي|زوجي|زوجتي|جدي|جدتي)|با|مي|baba|mama|jeddi|jedda",
)
_CHILD = words(
    r"(?:mon|ma|son|sa|notre) (?:fils|fille|petite?|gar[cç]on|gamine?)|enfants?|gamine?s?",
    r"my (?:son|daughter|kid|child|little (?:boy|girl))|child|kid|toddler",
    r"طفل|طفلة|طفلي|طفلتي|ابني|ابنتي|ولدي|بنتي|الدري|weldi|wldi|bnti|benti",
)
_PREGNANT = words(r"enceinte|pregnant|حامل|حاملة|7amla|hamla")
_NOT = r"(?:pas|plus|aucun|sans|ni)"
_PHONE = r"(?:t[eé]l[eé]phone|tel|portable|r[eé]seau|batterie|cr[eé]dit)"
_NO_PHONE = words(
    rf"{_NOT} (?:de |d'|mon |le )?{_PHONE}",
    r"(?:no|without(?: a| my)?|don'?t have (?:a|my|any)) (?:phone|signal|battery|network)|phone is dead",
    r"(?:ما عنديش|ماعنديش|ليس لدي|لا يوجد|بلا|ما كاينش) (?:تيليفون|تلفون|هاتف|الريزو|شبكة)",
    r"ma ?3ndich (?:tilifoun|telephone|tel|rizo|reseau)|bla (?:tilifoun|telephone)",
)
# "ma voisine vient d'arriver": someone can now call or fetch things. Not the ambulance.
_JOINED = words(
    r"(?:mon|ma|mes|un|une|des|quelqu'un) ?(?!\w*(?:ambulance|pompier|secours|medecin|médecin))\w* (?:(?:vient|viennent) d'arriver|est arriv[eé]e?|sont arriv[eé]e?s)$",
    r"(?:(?:my|a|an|some) (?!ambulance|doctor|paramedic)\w+|someone|somebody) (?:has |have )?(?:just )?(?:arrived|came|joined)(?: me)?$",
    r"(?:جا|جات|وصل|وصلت) (?:خويا|ختي|جاري|جارتي|صاحبي|صاحبتي|شي واحد)|(?:ja|jat) (?:khouya|khti|jari|jarti|sa7bi|chi wa7d)",
)
_AED = r"(?:dae|d[eé]fibrillateur|defibrillator|aed|defib)"
_NO_AED = words(
    rf"{_NOT} (?:de |d'|le |un )?{_AED}",
    rf"(?:no|without an?|don'?t have an?|there is no|there'?s no) {_AED}",
    r"(?:ما عنديش|ماعنديش|ما كاينش|ماكاينش|لا يوجد|ليس لدي) (?:جهاز|dae)",
)
_AED_HERE = words(
    rf"(?:j'ai|on a|il y a|y a|voil[aà]|voici) (?:un |le |trouv[eé] (?:un |le )?)?{_AED}",
    rf"(?:i have|we have|there is|there'?s|i found|got) (?:an? |the )?{_AED}",
)
_SERVICES = r"(?:secours|samu|pompiers?|ambulance|urgences?|15|141|protection civile)"
_CALLED = words(
    rf"(?:j'ai|on a|il a|elle a|ils ont|c'est) (?:d[eé]j[aà] |bien )?(?:appel[eé]|pr[eé]venu)(?: (?:les |le |l'|la )?{_SERVICES}|$)",
    rf"(?:les )?{_SERVICES} (?:arrivent?|sont en route|est en route|vont arriver|va arriver)|ils (?:arrivent|sont en route)",
    r"(?:i|we|he|she|they)(?:'ve| have| has)?(?: already)? called(?: (?:the |an )?(?:ambulance|emergency\w*|15|141|them|911|112)|$)"
    r"|(?:ambulance|help|they'?re|they are) (?:is |are )?(?:coming|on (?:the|its|their) way)",
    r"(?:اتصلت|عيطت|عيّطت)(?: (?:ب|ل)\S+)?|3ayt\w*(?: l\S+)?",
)
_NEGATED_CALL = words(r"pas|jamais|not|never|haven'?t|لم|ما", r"si|when|quand|if|avant")

_HELP_WANTED = words(
    r"aide[zr]?|aidez moi|au secours|besoin d'aide|help|urgent|urgence|venez",
    r"ساعد\w*|النجدة|مساعدة|عاون\w*|عتق\w*|3awn\w*|3te9\w*|3tqo\w*",
)
_SOMEONE = words(
    r"elle|lui|quelqu'un|une? (?:personne|homme|femme|ami[es]?|enfant|dame)|(?:mon|ma|mes|notre) (?!devoirs?|exercice)\w+"
    r"|(?:he|she|him|her|someone|somebody)|my (?!homework|maths?|computer|phone|car|exam)\w+",
    r"شخص|احد|\S*(?:امي|ابي|ولدي|بنتي|خويا|ختي|جدي|جدتي|با|مي|صديقي)",
)


def intents_in(text: str) -> frozenset[Intent]:
    said = normalize_for_matching(text)
    found: set[Intent] = set()
    if _DISTRESS.search(said) or _ANGER.search(said):
        found.add(Intent.DISTRESS)
    if _ASKS_HOW.search(said):
        found.add(Intent.ASK_HOW)
    if ASKS_NEXT.search(said):
        found.add(Intent.ASK_NEXT)
    if _CONFUSED.search(said):
        found.add(Intent.CONFUSED)
    if _NO_PHONE.search(said) or _NO_AED.search(said):
        found.add(Intent.MISSING_RESOURCE)
    return frozenset(found)


def facts_in(text: str) -> Facts:
    found: Facts = {}

    def add(name: FactName, value: str, clause: str, status: FactStatus = FactStatus.REPORTED) -> None:
        found[name.value] = fact(value, status, FactSource.WORDS, clause.strip()[:300])

    for clause in split_clauses(text):
        if UNFINISHED.search(clause):
            continue
        said = normalize_for_matching(clause)
        if not said:
            continue
        # Assumptions first: what is stated in the same words replaces them.
        if _CHILD.search(said) and not _ADULT.search(said) and FactName.AGE_GROUP.value not in found:
            add(FactName.AGE_GROUP, "child", clause, FactStatus.ASSUMED)
        elif _ADULT.search(said) and not _CHILD.search(said) and FactName.AGE_GROUP.value not in found:
            add(FactName.AGE_GROUP, "adult", clause, FactStatus.ASSUMED)
        if age := _AGE.search(said):
            years = int(age[1])
            if years <= 120:
                add(FactName.AGE_GROUP, "infant" if years < 1 else "child" if years < 18 else "adult", clause)
        if find_answer("compression_type", clause) == "infant":
            add(FactName.AGE_GROUP, "infant", clause)
        if _PREGNANT.search(said) and find_answer("compression_type", clause) == "cannot_encircle":
            add(FactName.PREGNANT, "yes", clause)
        helper = find_answer("helper_present", clause)
        if helper is None and _JOINED.search(said):
            helper = YES
        if helper in {YES, NO}:
            add(FactName.HELPER, AVAILABLE if helper == YES else UNAVAILABLE, clause)
        if _NO_PHONE.search(said):
            add(FactName.PHONE, UNAVAILABLE, clause)
        if _NO_AED.search(said):
            add(FactName.DEFIBRILLATOR, UNAVAILABLE, clause)
        elif _AED_HERE.search(said):
            add(FactName.DEFIBRILLATOR, AVAILABLE, clause)
        if _CALLED.search(said) and not _NEGATED_CALL.search(said):
            add(FactName.EMERGENCY_CALL, CALLED, clause)
    return found


_I_AM_HURT = re.compile(
    r"\bje me suis (?:br[uû]l|coup|bless|ouvert|entaill|[eé]bouillant)|\bje saigne\b"
    r"|\bi(?: have|'ve)? (?:just )?(?:burn(?:ed|t)|cut|hurt) (?:myself|my (?:left |right )?"
    r"(?:hand|finger|thumb|wrist|arm|forearm|leg|knee|foot|head|face|palm))\b|\bi(?:'m| am) bleeding\b"
    r"|(?<!\w)(?:حرقت|احرقت|جرحت|قطعت) (?:يدي|اصبعي|أصبعي|ذراعي|رجلي|ساقي|راسي|رأسي|نفسي)(?!\w)"
    r"|(?<!\w)(?:انا انزف|أنا أنزف)(?!\w)"
)


def is_the_victim(text: str) -> bool:
    """ "I burned my hand": the user is the hurt person."""
    return bool(_I_AM_HURT.search(normalize_for_matching(text)))


def asks_help_for_someone(text: str) -> bool:
    """ "I need help for my mother": too vague to be called out of scope."""
    said = normalize_for_matching(text)
    return bool(_HELP_WANTED.search(said) and _SOMEONE.search(said))
