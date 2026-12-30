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
from app.nlp.victim import who_is_hurt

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
# "May I...?" asks for a permission that only the sources can give, not for the next step.
MAY_I = words(
    r"(?:est ce que )?(?:je (?:peux|dois|pourrais)|on (?:peut|doit)|puis je|dois je|peut on|ai je le droit)(?! (?:pas|plus))",
    r"(?:can|may|should|could) (?:i|we|he|she|they)|am i allowed|is it (?:ok|okay|safe|fine)",
    r"هل (?:يمكنني|استطيع|يجوز|علي)|واش (?:نقدر|يمكن ليا|خاصني)|wach (?:n9der|na9der|ymken lia)",
)
_AUX = r"(?:can|should|could|may|must|do|does|did|is|are|will)"
_THEY = r"(?:i|you|we|he|she|it|they|this|that|there)"
_QUESTION_WORD = words(
    r"comment|combien|pourquoi|quoi|quel(?:le)?s?|est ce que?|est ce qu'\w+|qu'est ce|[aà] partir de quand|c'est normal|y a t il",
    r"que (?:dois|faire|faut|se passe|fait)|(?:[aà]|avec|chez|pour) qui|quand (?:est ce|dois|faut|puis)|depuis quand|jusqu'[aà] quand",
    r"où|(?:dois|peux|puis|faut|est|doit|peut) (?:je|il|on|elle)",
    rf"how|what|where|why|which|when {_AUX}|{_AUX} {_THEY}",
    r"هل|كيف|ماذا|متى|اين|لماذا|كم|واش|شنو|اش|اشنو|فين|علاش|شحال|كيفاش|امتى|وقتاش|شكون",
    r"wach|wash|chno|chnou|achno|ach (?:n|kh|gh)\w+|fin (?:n|kh|gh|ka)\w+|3lach|ch7al|kifach|kifash|imta|chkoun",
)
_CONFUSED = words(
    r"(?:comprends?|compris|pige|capte) (?:pas|rien)|quelle [eé]tape|c'est quoi|[cç]a veut dire quoi|perdue?",
    r"(?:don'?t|didn'?t|do not|did not) (?:understand|get)|confused|what (?:step|does)|i'?m lost",
    r"لا افهم|لم افهم|ما ?فهمتش|شنو هي|ma ?fhemtch|mafhmtch",
)

_AGO = r"(?<!depuis )(?<!il y a )(?<!since )(?<!for )(?<!منذ )"
_AGE = re.compile(
    _AGO + r"(?<!\d)(\d{1,3}) ?(?:ans?|years?|yrs?|yo|سنة|سنوات|سنين|عام|3am|snin)(?!\w)(?! ago)"
)
# The age of whoever writes, not of the hurt person.
_MY_AGE = re.compile(r"(?:j'? ?ai|i'? ?a?m|عندي|3ndi) \d{1,3} ?(?:ans?|years?|yrs?|سنة|عام|3am)(?!\w)")
_ADULT = words(
    r"(?:mon|ton|son|notre) (?:p[eè]re|mari|grand p[eè]re|papa)|(?:ma|ta|sa|notre) (?:m[eè]re|femme|grand m[eè]re|maman)",
    r"my (?:dad|father|mum|mom|mother|husband|wife|grand(?:father|mother|pa|ma))",
    r"(?:un|une|cette?|l') ?(?:adulte|homme|dame|vieux|vieille)",
    r"[اوب]?(?:ابي|امي|والدي|والدتي|زوجي|زوجتي|جدي|جدتي)|با|بابا|ماما|مي|baba|mama|jeddi|jedda",
)
_CHILD = words(
    r"(?:mon|ma|son|sa|notre) (?:fils|fille|petite?|gar[cç]on|gamine?)|enfants?|gamine?s?",
    r"my (?:son|daughter|kid|child|little (?:boy|girl))|child|kid|toddler",
    r"طفل|طفلة|طفلي|طفلتي|ابني|ابنتي|ولدي|بنتي|الدري|weldi|wldi|bnti|benti",
)
# Anybody who may be the hurt person instead of the adult that the message names.
_SOMEBODY_ELSE = words(
    r"b[eé]b[eé]s?|nourrisson|(?:le|la|les|l'|mon|ma|mes|son|sa|ses|notre|nos|un|une) ?(?:petite?s?|fr[eè]res?|s(?:oe|œ)urs?|neveux?|ni[eè]ces?|cousine?s?|copine?s?|amie?s?|voisine?s?|[eé]l[eè]ves?|coll[eè]gues?)",
    r"quelqu'? ?un|baby|babies|infant|(?:the|my|our|his|her|a) (?:little (?:one|boy|girl)|boy|girl|brother|sister|nephew|niece|cousin|friend|neighbou?r)|someone|somebody",
    r"[اوبل]?(?:رضيع|رضيعت|الرضيع|بيبي|اخي|اختي|خويا|ختي|خوه|ولد|بنت|الولد|البنت|الصغير|الصغيره|الصغيرة|صاحبي|صاحبتي|تربيه|تربية|التربيه|التربية)|khouya|khti|sghir|sghira|bibi",
)
# The adult is the one in trouble: said in the same clause.
_IN_TROUBLE = re.compile(
    r"[eé]touff|respir|r[eé]pond|r[eé]agi|inconscien|[eé]vanoui|[eé]croul|effondr|tomb[eé]|malaise|gorge|aval[eé]"
    r"|chok|breath|respond|answer|unconscious|collaps|faint|fell|swallow|throat|pass(?:ed)? out"
    r"|خنق|ختنق|خنوق|تنفس|يرد|ترد|يجيب|تجيب|جاوب|سقط|انهار|طاح|طايح|مغم|سخف|حلق|يستجيب|تستجيب"
    r"|tnefs|tnefes|jaweb|jawb|ta7|makhno"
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
    if MAY_I.search(said) and ("?" in text or "؟" in text) and Intent.ASK_NEXT not in found:
        found.add(Intent.ASK_OTHER)
    if _CONFUSED.search(said):
        found.add(Intent.CONFUSED)
    if _NO_PHONE.search(said) or _NO_AED.search(said):
        found.add(Intent.MISSING_RESOURCE)
    return frozenset(found)


_LACKS = words(
    r"pas|plus|aucune?|sans|rien|manque\w*|personne|seule?|trouve\w*|cass[eé]\w*|vide|perdue?s?|morte?|besoin",
    r"no|not|\w+n't|(?:do|does|did|ca|have|has|is|are)nt|without|nothing|nobody|none|alone|missing|out of|lost|broken|dead|empty|need|only",
    r"لا|ليس|ليست|بدون|بلا|لم|لن|ما|ما\w+ش|وحدي|بوحدي|ناقص\w*|خاسر|محتاج\w*|غير",
    r"ma|ma\w+(?:ch|sh)|bla|bou?7di|wa7di|khasser|ghir",
)


def lacks_something(text: str) -> bool:
    """ "My parents are travelling" names no missing object, whatever the LLM made of it."""
    return bool(_LACKS.search(normalize_for_matching(text)))


def asks_something(text: str) -> bool:
    """ "I'm all alone" or "it hurts" is not a question, whatever the LLM made of it."""
    said = normalize_for_matching(text)
    return "?" in text or "؟" in text or bool(_QUESTION_WORD.search(said) or ASKS_NEXT.search(said))


_HELLO = re.compile(
    r"(?:(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good (?:morning|evening)|salam\w*|slm|slt|bjr|cc|السلام عليكم|السلام|سلام|مرحبا|اهلا|صباح الخير|مساء الخير)"
    r"|(?:[cç]a va|comment (?:[cç]a va|allez vous|vas tu|tu vas)|tu vas bien|how are you|labas|لاباس|كيف حالك|كيداير|ki dayr?)|(?:toi|vous|you|bien|there)| )+"
)
_THANKS = re.compile(
    r"(?:(?:ok|okay|d'accord|super|cool)? ?(?:merci|thanks|thank you|thx|mrc|mersi|شكرا|choukran|chokran|بارك الله فيك|لله يرحم الوالدين)(?: (?:beaucoup|bcp|bien|infiniment|so much|a lot|جزيلا|بزاف|a toi|[aà] vous|pour tout|very much))*)"
)


def small_talk(text: str) -> str | None:
    """``"hello"`` or ``"thanks"`` when the whole message is only that. Read without the LLM."""
    said = normalize_for_matching(text)
    if _THANKS.fullmatch(said):
        return "thanks"
    return "hello" if said and _HELLO.fullmatch(said) else None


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
        elif _ADULT.search(said) and _IN_TROUBLE.search(said) and FactName.AGE_GROUP.value not in found:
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
    age_group = found.get(FactName.AGE_GROUP.value)
    if age_group and age_group["value"] == "adult":
        # "My mother is screaming, my son is choking": the age is asked rather than guessed.
        whole, clause = normalize_for_matching(text), normalize_for_matching(age_group["evidence"])
        others = [p for p in (_CHILD, _SOMEBODY_ELSE) if p.search(whole)]
        stated = age_group["status"] != FactStatus.ASSUMED
        if others and not (stated and any(p.search(clause) for p in others) and not _MY_AGE.search(clause)):
            del found[FactName.AGE_GROUP.value]
    if victim := who_is_hurt(text):
        add(FactName.VICTIM, victim, text)
    return found


def asks_help_for_someone(text: str) -> bool:
    """ "I need help for my mother": too vague to be called out of scope."""
    said = normalize_for_matching(text)
    return bool(_HELP_WANTED.search(said) and _SOMEONE.search(said))
