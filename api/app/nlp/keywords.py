"""Answers read in a free message by plain keywords, without the LLM.

Instant, and it still works when the LLM is down. Deliberately cautious: a
negation, a question or two different answers in the same text give nothing,
and the text then goes to the LLM (see ``answers.py``). Neither ever decides
what to do: they only pick one of the fixed answers of a predefined question.
"""

from __future__ import annotations

import re

from app.domain.protocols.models import DONE
from app.domain.protocols.questions import NO, YES
from app.nlp.extraction import normalize_for_matching


def words(*patterns: str) -> re.Pattern[str]:
    """Whole words, in text already normalised (lower case, no punctuation, bare alef)."""
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)")


_words = words


# Arabic nouns take prefixes (و ب ل ك ال) and possessive endings.
def _ar(*stems: str) -> str:
    return r"[وفبلك]?(?:ال|ل)?(?:" + "|".join(stems) + r")(?:ي|ك|ه|ها|و|هم|نا|ته|تها|تو)?"


_CHILD_AGE = r"(?:[1-9]|1\d) ?(?:years?|yrs?|yo|ans|سنوات|سنين|عام|3am|snin)"
_BABY_AGE = r"(?:\d|1[01]) ?(?:months?|mois|weeks?|semaines?|شهور|اشهر|شهر|chhor|chhour)"

_TALKS = _words(
    r"talk\w*|speak\w*|answer\w*|respond\w*|reacts?|awake|conscious|mumbl\w*|cr(?:ies|ying)|scream\w*",
    r"parle|r[eé]pond|r[eé]agit|r[eé]veill[eé]e?|consciente?|marmonne|pleure|crie",
    r"و?[يت]تكلم|[يت]جيب|[يت]رد|[يت]ستجيب|واع|واعي|واعية|و?[يت]بكي",
    r"و?(?:كي?[ته]?هضر|كتهضر|كيجاوب|كتجاوب|فايق|فايقة|كيبكي|كتبكي)",
    r"ka[yt]?hder|ka[yt]hdar|ka[yt]ja[wo]\w*b|faye?9a?",
)
_BREATHES_WELL = _words(
    r"breath\w* (?:is |are )?(?:normal\w*|well|fine|ok|okay|good)",
    r"respire (?:tr[eè]s |plut[oô]t )?(?:bien|normalement)|respiration (?:est )?normale",
    r"و?[يت]تنفس (?:جيدا|بشكل طبيعي|بشكل جيد|طبيعيا|عادي)|و?(?:كيتنفس|كتتنفس) (?:مزيان|عادي)",
    r"ka[yt]tn[ea]f+[ei]?s (?:mzyan|mezyan|3adi)",
)

KEYWORDS: dict[str, dict[str, re.Pattern[str]]] = {
    "able_to_cough": {
        YES: _words(
            r"cough(?:s|ing)|cr(?:ies|ying)|scream(?:s|ing)|shout(?:s|ing)|talk(?:s|ing)",
            r"tousse|pleure|crie|parle|[يت]بكي|كي?بكي|كيبكي|كتبكي",
            r"[يت]سعل|كي?كح|كيكح|كتكح",
            r"ka[yt]ko7|ka[yt]kohh?",
        ),
    },
    "consciousness": {YES: _TALKS},
    "breathing": {YES: _BREATHES_WELL},
    "breathing_normally": {YES: _BREATHES_WELL},
    "bleeding_site": {
        "wound": _words(
            r"arms?|hands?|legs?|foot|feet|fingers?|thumb|toes?|heads?|forehead|knees?|elbows?|thighs?|wrists?|shoulders?"
            r"|ankles?|belly|stomach|chest|back of|neck|skin|wounds?|cuts?|gash|stab(?:bed)?",
            r"bras|mains?|jambes?|pieds?|doigts?|pouce|orteils?|t[eê]te|front|genoux?|coudes?|cuisses?|poignets?|[eé]paules?"
            r"|chevilles?|ventre|torse|dos|cou|peau|plaies?|coup[eé]e?|coupure|blessures?|entaille",
            _ar(
                "ذراع",
                "يد",
                "يدي",
                "ساق",
                "قدم",
                "اصبع",
                "صباع",
                "راس",
                "ركبة",
                "ركبت",
                "فخذ",
                "كتف",
                "بطن",
                "كرش",
                "جرح",
            ),
            r"yed(?:do|ha|i|dih|diha)?|iddo|dra3o?|rejlo?|rajlo|rejliha|sba3o?|raso|rasso|rasha|rokbto|jer7|jr7|jarh|jrah|kercho",
        ),
        "nose": _words(
            r"nose|noze|nostrils?|nosebleed|nez|narines?",
            _ar("انف", "نيف", "منخر", "مناخر"),
            r"(?:n|l)?nif(?:o|ha|i)?",
        ),
        "orifice": _words(
            r"mouth|ears?|bouche|oreilles?|vagina|vaginal|anus|rectum|urine",
            r"(?:vomit\w*|throw\w* up|threw up|cough\w*(?: up)?|spit\w*|crach\w*) (?:up )?(?:du |le |some )?(?:blood|sang)",
            _ar("فم", "اذن", "ودن"),
            r"(?:f|l)?fomm?(?:o|ha)|wedno|wednha",
        ),
    },
    "helper_present": {
        YES: _words(
            r"i'?m not alone|(?:is|are) (?:here )?with me",
            r"(?:est|sont) (?:l[aà] )?avec moi",
            r"معايا",
        ),
        NO: _words(
            r"i'?m (?:all )?alone|i am (?:all )?alone|(?:all )?by myself|on my own|nobody (?:else|here|with me)|no one (?:else|here|with me)",
            r"(?:tout|toute) seule?|je suis seule?|personne (?:d'autre|avec moi)",
            r"وحدي|لوحدي|بوحدي|براسي|bo7di|bou7di|bouhdi|wa7di|wahdi",
        ),
    },
    "trauma_or_unknown_cause": {
        YES: _words(
            r"(?:fell|fallen) (?:off|from|down|over|on|in)|a fall|slipped|accident|crash\w*|hit by|was hit|car hit|punched|beaten",
            r"tomb[eé]e? (?:d[eu]s?|dans l\w*(?! pommes)|sur l\w*|d'(?!un coup)\w*)|chut[eé]|glissé|renvers[eé]e?|percut[eé]e?|frapp[eé]e?",
            _ar("حادث", "حادثة", "حادته", "كسيدة", "سقط", "سقوط") + r"|سقطت|(?:وقع|طاح|طاحت) من|طيحة",
            r"ta7(?:at)? mn|ti7a|kssida|ksida|aksidan",
        ),
    },
    # An age in years is read by ``facts_in``: "17 ans" and "18 ans" are not the same answer.
    "victim_age": {
        "infant": _words(
            r"baby|babies|infant|newborn|b[eé]b[eé]|nourrisson|nouveau n[eé]e?",
            _BABY_AGE,
            _ar("رضيع", "رضيعت", "مولود", "بيبي") + r"|تربية|التربية",
            r"bibi|bebe|radi3|terbiya",
        ),
        "child": _words(
            r"child|kid|toddler|(?:little|small) (?:boy|girl)|enfant|gamine?|gar[cç]onnet|fillette|petite? (?:gar[cç]on|fille)",
            _ar("طفل", "طفلة", "دري", "درية"),
            r"derri|deri|drari",
        ),
        "adult": _words(
            r"adult|grown ?up|man|woman|teenager|adulte|homme|(?<!ma )femme|dame|monsieur|ado(?:lescente?)?|grande personne",
            _ar("بالغ", "رجل", "امراة", "كبير", "كبيرة", "راجل", "مراة"),
            r"kbir|kbira|rajel|mra",
        ),
    },
    "compression_type": {
        "infant": _words(
            r"baby|babies|infant|newborn|b[eé]b[eé]|nourrisson|nouveau n[eé]e?",
            _BABY_AGE,
            _ar("رضيع", "رضيعت", "مولود", "بيبي"),
            r"bibi|bebe|radi3",
        ),
        "cannot_encircle": _words(
            r"pregnant|obese|bedridden|enceinte|ob[eè]se|alit[eé]e?",
            _ar("حامل", "حاملة", "سمين", "بدين") + r"|طريح الفراش",
            r"7amla|hamla",
        ),
        "adult_or_child": _words(_CHILD_AGE),
    },
    "burn_cause": {
        "heat": _words(
            r"boiling|hot|fire|flames?|oven|steam|iron|stove|candle|tea|coffee|soup|oil|barbecue|kettle",
            r"bouillante?|chaude?|feu|flammes?|four|vapeur|fer [aà] repasser|cuisini[eè]re|huile|th[eé]|caf[eé]|po[eê]le|casserole|braise",
            _ar("نار", "عافية", "زيت", "بخار", "فران", "فرن", "مغلي", "مغلية", "ساخن", "سخون", "مقلة")
            + r"|طايب|طايبة",
            r"l?3afia|zit|skhoun|skhou?na?|lma skhoun|ferran|atay",
        ),
        "electricity": _words(
            r"electr\w*|[eé]lectr\w*|[eé]lectrocut\w*|socket|outlet|live wire|prise de courant",
            _ar("كهرباء", "كهربا", "تريسيان", "ضو"),
            r"trisinti|trissian|tri?sian|(?:darb\w*|b|mn) (?:d?do|daw|daou)",
        ),
        "chemical": _words(
            r"acids?|bleach|chemicals?|caustic|ammonia|smoke|fumes",
            r"acide|javel|chimiques?|soude|ammoniaque|fum[eé]es?|d[eé]boucheur",
            _ar("حمض", "اسيد", "جافيل", "دخان", "دخانة", "كيميائي", "كيميائية", "كيماوي", "كيماوية")
            + r"|الما القاطع",
            r"lma l?9ate3|jafil|jabil|dokhan",
        ),
    },
    "burn_severe": {
        YES: _words(
            r"face|neck|hands?|joint|genitals?|blisters?|knee|elbow",
            r"visage|cou|mains?|articulation|cloques?|ph?lyct[eè]nes?|genou|coude|organes g[eé]nitaux",
            _ar("وجه", "عنق", "يد", "يدي", "رقبة", "رقبت", "ركبة", "نفاخات"),
            r"wajho|wjho|wjeh|wejho|yed(?:do|ha|i|dih|diha)?",
        ),
    },
    "airway_cleared": {
        YES: _words(r"came out|c'est sorti|est sortie?|خرجت|خرجات|طلعت|khrjat|kherjat"),
        NO: _words(
            r"still stuck|still choking|nothing|same|toujours (?:pareil|coinc[eé]e?|bloqu[eé]e?)|rien|باقي حاصل\w*|مازال\w*|mazal\w*|ba9i\w*"
        ),
    },
    DONE: {
        DONE: _words(
            r"(?:i )?(?:did|done) (?:it|that)|it'?s done|(?:i )?put it on|it'?s on",
            r"c'est (?:fait|bon)|c bon|je l'ai (?:fait|mis|pos[eé])",
            r"درتها|درتو|فعلت ذلك",
            r"derteha|dertha|derto",
        ),
    },
}

_NEGATION = _words(
    r"no|not|non|pas|never|jamais|without|sans|aucune?|neither|nor|cannot|(?:do|does|did|is|was|are|were|has|have|ca|could|wo|would|ai)n'?t",
    r"لا|ليس|ليست|لم|لن|ماشي|بلا|بدون|ما كاين\w*|مكاين\w*|ما\w+ش",
    r"machi|bla|makayn\w*|ma\w+ch",
)
# These answers are themselves worded with a negation.
_NEGATION_IS_FINE = frozenset({"helper_present"})
_NOT_ABOUT_THE_PERSON = re.compile(
    r"\b(?:with|avec) (?:my|both|a|ma|mes|la|les|une) (?:hands?|mains?)\b"  # "I am pressing with my hand"
)
# "not the nose, it is his arm": the negation only concerns its own part of the sentence.
_CLAUSES = re.compile(r"(?<=[?؟])|[.,;:!\n،؛]+")
# "il parle plus", "she barely answers": never read as a good sign.
_NOT_FINE = _words(
    r"ne|n'\w+|plus|peine|difficilement|longer|was|were|until|stopped|barely|hardly|almost|nearly|before|earlier|avant|[eé]tait|presque|كان|كانت|بصعوبة|ما|مش|ma ka\w+|توقف|بقاش|حبس"
)
VITAL = frozenset({"consciousness", "breathing", "breathing_normally"})
UNFINISHED = _UNFINISHED = re.compile(r"\?|؟")
# Asking what comes next is not saying that the step is done.
ASKS_NEXT = _words(
    r"(?:and )?(?:now )?what(?:'s)? (?:now|next)|next step|what (?:do|should|can) i do",
    r"et maintenant|et apr[eè]s|ensuite|(?:je |on )?fai[st] quoi|(?:je |on )?doi[st] faire quoi|(?:que|quoi) faire"
    r"|qu'est ce (?:que|qu') (?:je|on) (?:fai[st]|doi[st])|quelle [eé]tape|[eé]tape suivante",
    r"و?من بعد|والان ماذا|ماذا (?:افعل|الان)|(?:شنو|اش|اشنو) (?:ندير|نديرو|غندير|خصني ندير)",
    r"w daba|mn b3d|(?:chno|chnou|ach|achno) (?:ndir|ghandir|khasni ndir)",
)
# "ok" to an explanation or to a reassurance means "understood".
_AGREES = _words(r"ok|okay|okey|d'accord|dac|واخا|حسنا|wakha")

_YES = _words(r"yes|yeah|yep|oui|ouais|نعم|اجل|اه|ايه|na3am|iyeh")
_NO = _words(r"no|nope|non|لا|كلا|lla")
_DOUBT = _words(
    r"idea|sure|know|sais|s[uû]re?|id[eé]e|اعرف|ادري|متاكد|عرفت|\w*عرفتش|3reft|3reftch|3raft|but|mais|لكن|ولكن|walakin|crois|pense|peu|peut|think|maybe|bit|شوية|chwiya"
)
_MAX_WORDS_AFTER = 2


_STILL_BLEEDS = _words(
    r"still (?:bleed\w*|flowing|coming)|(?:(?:wo|does|did|is|has|ca|do)n'?t|not) (?:\w+ )?stop\w*|(?:does|did|is|has)n'?t (?:work\w*|help\w*)|keeps? bleeding",
    r"(?:coule|saigne) (?:toujours|encore)|toujours (?:du sang|en train)|(?:ne )?s'arr[eê]te (?:pas|toujours pas)|continue (?:de|à|a) (?:couler|saigner)",
    r"(?:باقي|مازال|ما زال|لا يزال|لسه) (?:كي|ي)?\w*(?:سيل|نزف|نزيف)|لا يتوقف|لم يتوقف|ما ?حبسش",
    r"(?:mazal|ba9i) (?:kaysil|kay?nzef|dem)|ma ?7bess?ch",
)
_BLEEDING_STOPPED = _words(
    r"stopp?ed",
    r"(?:ne )?(?:coule|saigne) plus|s'est arr[eê]t[eé]|arr[eê]t[eé]",
    r"توقف|توقفت|حبس|وقف",
    r"7bes|wqef|w9ef",
)
_LIMB = _words(
    r"arms?|hands?|legs?|foot|feet|fingers?|thumb|toes?|knees?|elbows?|thighs?|wrists?|ankles?",
    r"bras|mains?|jambes?|pieds?|doigts?|pouce|orteils?|genoux?|coudes?|cuisses?|poignets?|chevilles?",
    _ar("ذراع", "يد", "يدي", "ساق", "قدم", "اصبع", "صباع", "ركبة", "ركبت", "فخذ"),
    r"yed(?:do|ha|i|dih|diha)?|iddo|dra3o?|rejlo?|rajlo|rejliha|sba3o?|rokbto",
)
_NOT_LIMB = _words(
    r"head|forehead|neck|chest|belly|stomach|back|shoulders?|t[eê]te|front|cou|torse|ventre|dos|[eé]paules?",
    _ar("راس", "عنق", "صدر", "بطن", "كرش", "ظهر", "كتف"),
    r"raso|rasso|rasha|kercho|3en9o",
)


def is_limb(text: str) -> bool | None:
    """Is the wound on an arm or a leg? ``None`` when the text does not say, or says both."""
    said = _NOT_ABOUT_THE_PERSON.sub(" ", normalize_for_matching(text))
    limb, other = bool(_LIMB.search(said)), bool(_NOT_LIMB.search(said))
    return None if limb == other else limb


def bleeding_controlled(text: str) -> bool | None:
    said = normalize_for_matching(text)
    if _UNFINISHED.search(text):
        return None
    if _STILL_BLEEDS.search(said):
        return False
    # "ne coule plus" holds no word of _NEGATION; "not stopped" does.
    return True if _BLEEDING_STOPPED.search(said) and not _NEGATION.search(said) else None


# "I think he is breathing": a good sign that the user is not sure of is not a good sign.
_HEDGED = _words(
    r"je crois|je pense|j'ai l'impression|on dirait|il (?:me )?semble|peut [eê]tre|pas s[uû]re?|s[uû]rement|(?:jsp|je sais pas)(?! (?:trop |plus )?(?:quoi|comment|que) f)",
    r"i think|maybe|perhaps|seems?|looks like|not sure|i guess|probably|might",
    r"ربما|اعتقد|اظن|يمكن|يبدو|كنظن|كيبان|yemken|yimken|kan?den|kayban|bant",
)
_WEAK = _words(
    r"un peu|un petit peu|faiblement|[aà] peine|doucement|a (?:bit|little)|slightly|weakly|قليلا|شوية|chwiya|chouia"
)


# Bad signs in plain words: a safety net under the LLM, which can miss the second half of
# "it's done but he doesn't answer any more". Only the cautious direction is read this way.
_UNRESPONSIVE = _words(
    r"(?:no longer|not|\w+n't|never|stopped) (?:respond\w*|answer\w*|react\w*|wak\w+)(?: up)?|unresponsive|unconscious|passed out|faint(?:ed|s)|won'?t wake up",
    r"r[eé]pon(?:d|ds|dent) (?:plus|pas|m[eê]me pas|toujours pas|pu)|r[eé]agi[ts]? (?:plus|pas)|(?:se )?r[eé]veille (?:plus|pas)|inconsciente?|[eé]vanouie?|perdu connaissance|tomb[eé]e? dans les pommes",
    r"(?:لا|لم|لم يعد) (?:ي|ت)(?:ستجيب|ستجب|جيب|جب|رد)|فقد(?:ت)? الوعي|فاقد(?:ة)? (?:ل)?(?:ل)?وعي|مغمى عليه|مغمى عليها",
    r"ما ?(?:بقاش |بقاتش )?(?:كي|كت|ت?ي|ت)(?:جاوب|رد)(?:ش|و?ش)?|سخف|سخفات|غاب",
    r"ma ?(?:b9ash |ba9ich |b9atch )?ka[yt]\w?ja[wo]?\w*b(?:ch|sh)?|skhef|skhaf|skhfat|m(?:a )?kay?fi9ch",
)
_NOT_BREATHING = _words(
    r"(?:no longer|not|\w+n't|stopped) breath\w*|can'?t breathe|barely breath\w*|gasping",
    r"respir(?:e|ent) (?:plus|pas|mal|bizarrement|difficilement|[aà] peine|pu)|arr[eê]t[eé] de respirer|du mal [aà] respirer",
    r"(?:لا|لم يعد) [يت]تنفس|توقف(?:ت)? عن التنفس|[يت]تنفس بصعوبة",
    r"ما ?(?:بقاش |بقاتش )?(?:كي|كت|ت?ي|ت)?تنفس(?:ش)?|حبس(?:ات)? (?:عليه |عليها )?النفس",
    r"ma ?(?:b9ash |ba9ich |b9atch )?ka[yt]\w?tn[ea]?f+[ei]?s(?:ch|sh)?",
)
_CHEST_STILL = _words(
    r"(?:chest|belly) (?:\w+ )?(?:not|\w+n't|no longer|stopped) (?:mov\w+|ris\w+)",
    r"(?:poitrine|ventre|torse) (?:ne )?(?:bouge|se soul[eè]ve|monte) (?:plus|pas)",
    r"صدر(?:ه|ها|و)? (?:لا|لم يعد) [يت]تحرك|(?:صدرو|صدرها|كرشو|كرشها) ما ?(?:بقاش )?(?:كي|كت)تحرك(?:ش)?",
    r"(?:sd[re]*r?[oa]?h?a?|kerch?[oa]|krch[oa]) ma ?(?:b9ash )?ka[yt]\w?t?7e?r+e?kch",
)
# "the ambulance doesn't answer", "if he stops breathing": not about the person now.
_NOT_NOW = _words(
    r"si|s'il|s'ils|s'elle|quand|if|when|in case|au cas o[uù]|اذا|الا|لو|ila|mli",
    r"samu|pompiers?|secours|ambulance|urgences?|num[eé]ro|t[eé]l[eé]phone|15|141|personne ne|phone|line|nobody|no one|الاسعاف|تيليفون|هاتف",
)
_NOT_LOST = _words(
    r"(?:pas|jamais|not|never|\w+n't|ليس|ليست|لم|ماشي) (?:\w+ )?(?:inconsciente?|perdu connaissance|[eé]vanouie?|unconscious|passed out|faint(?:ed)?|يفقد|تفقد|فاقد\w*|مغمى)",
)
_ABOUT_THE_USER = _words(
    r"je (?:ne |n')?(?:(?:peux|arrive) (?:plus|pas) (?:[aà] )?)?respire\w*|i (?:can'?t|cannot|can barely) breathe|i'?m (?:not|barely) breathing"
)
_BREATHES = _words(r"respire|breath(?:es|ing)|[يت]تنفس|كيتنفس|كتتنفس|ka[yt]tn[ea]?f+[ei]?s")


def bad_signs(text: str) -> dict[str, str]:
    """Vital distress stated in plain words: observation field -> value."""
    found: dict[str, str] = {}
    for clause in _CLAUSES.split(text):
        said = normalize_for_matching(clause)
        if _UNFINISHED.search(clause) or _NOT_NOW.search(said) or _ABOUT_THE_USER.search(said):
            continue
        if _UNRESPONSIVE.search(said) and not _NOT_LOST.search(said):
            found["consciousness"] = "unconscious"
        if _NOT_BREATHING.search(said) or _CHEST_STILL.search(said):
            found["breathing"] = "abnormal"
    return found


_BLEEDS = _words(
    r"saign\w*|h[eé]morragies?|(?:du |de |le |mon |son )?sang (?:partout|qui|coule|gicle|sort)|perd\w* (?:beaucoup de |du |trop de )?sang|pisse le sang",
    r"bleed\w*|bled|blood (?:everywhere|is|coming|gushing|pouring|won't)|(?:losing|lots of) blood",
    r"\S*(?:نزيف|ينزف|تنزف|انزف|كننزف)|\S*(?:سيل|خارج)\S* (?:مني |منو |منها |ليا )?(?:ال)?دم|(?:ال)?دم (?:\w+ )?\S*(?:سيل|خارج)\S*",
    r"(?:kay|kat|kan)?nzef|dem (?:\w+ )?(?:kaysil|khar[jg]\w*)|kaysil \w*d+em",
)
_NO_BLEEDING = _words(
    r"(?:saigne\w*|sang|h[eé]morragie) (?:pas|plus|jamais)|(?:pas|plus|aucun|sans) (?:de |d'|du )?(?:saignement|sang|h[eé]morragie)|(?:s'est|est) arr[eê]t[eé]\w*|arr[eê]t[eé]\w* de saigner|saignait",
    r"(?:not|n't|no|never|without|stopped) (?:\w+ )?(?:bleed\w*|blood)|bleeding (?:has |is )?(?:stopped|gone)|bled",
    r"(?:لا|لم|ليس|بلا|ما) (?:\S+ )?\S*(?:نزيف|ينزف|تنزف|دم)|توقف|حبس",
)


def says_bleeding(text: str) -> bool:
    """A bleeding stated in plain words: "I can't stop my bleeding"."""
    return any(
        _BLEEDS.search(said) and not _NO_BLEEDING.search(said) and not _UNFINISHED.search(clause)
        for clause in _CLAUSES.split(text)
        if (said := normalize_for_matching(clause))
    )


def unsure_signs(text: str) -> frozenset[str]:
    """Good signs that the user is not sure of: "I think he is breathing a little"."""
    found: set[str] = set()
    for clause in _CLAUSES.split(text):
        said = normalize_for_matching(clause)
        hedged = _HEDGED.search(said)
        if _NEGATION.search(said) and not hedged:
            continue
        if _BREATHES.search(said) and (hedged or _WEAK.search(said)) and not _NOT_BREATHING.search(said):
            found.add("breathing")
        if hedged and _TALKS.search(said) and not _UNRESPONSIVE.search(said):
            found.add("consciousness")
    return frozenset(found)


def split_clauses(text: str) -> list[str]:
    return _CLAUSES.split(text)


def is_doubtful(evidence: str, text: str, *, breathing: bool) -> bool:
    """Is this good sign asked, hedged or weak in ``text``? ``evidence``: exact words about it."""
    needle = normalize_for_matching(evidence)
    clauses = [c for c in _CLAUSES.split(text) if needle and needle in normalize_for_matching(c)] or [text]
    for clause in clauses:
        said = normalize_for_matching(clause)
        if _UNFINISHED.search(clause) or _HEDGED.search(said) or (breathing and _WEAK.search(said)):
            return True
    return False


def statements(text: str) -> str:
    """What ``text`` states: its questions and a bare "ok" are left out."""
    kept: list[str] = []
    for clause in _CLAUSES.split(text):
        said = normalize_for_matching(clause)
        if asks := ASKS_NEXT.search(said):
            clause = said = said[: asks.start()].strip()  # "c'est fait et maintenant ?"
        if said and not _UNFINISHED.search(clause) and not _AGREES.fullmatch(said):
            kept.append(clause.strip())
    return ", ".join(kept)


def find_answer(question: str, text: str) -> str | None:
    """The only answer to ``question`` that the words of ``text`` give, or ``None``."""
    patterns = KEYWORDS.get(question, {})
    found: set[str] = set()
    for clause in _CLAUSES.split(statements(text) if question == DONE else text):
        if _UNFINISHED.search(clause):
            continue
        said = _NOT_ABOUT_THE_PERSON.sub(" ", normalize_for_matching(clause))
        negated = question not in _NEGATION_IS_FINE and _NEGATION.search(said)
        unsure = _HEDGED.search(said) or (question != "consciousness" and _WEAK.search(said))
        if question in VITAL and (negated or unsure or _NOT_FINE.search(said)):
            if any(pattern.search(said) for pattern in patterns.values()):
                return None  # "he was talking", "she doesn't answer": no good sign elsewhere counts
            continue
        if negated:
            continue
        found |= {answer for answer, pattern in patterns.items() if pattern.search(said)}
    return found.pop() if len(found) == 1 else None


def says_something(text: str) -> bool:
    """Does the text give an answer to any question about the person or the place?"""
    return any(find_answer(question, text) for question in KEYWORDS if question != DONE)


def leading_yes_no(text: str) -> str | None:
    """ "yes he does", "non toujours pas": the first word answers a yes or no question.

    Only short replies: in a longer one, the rest may say something else.
    """
    first, _, rest = normalize_for_matching(text).partition(" ")
    if _UNFINISHED.search(text) or len(rest.split()) > _MAX_WORDS_AFTER or _DOUBT.search(rest):
        return None
    if _YES.fullmatch(first):
        return None if _NEGATION.search(rest) else YES
    return NO if _NO.fullmatch(first) else None


_HELP = _words(
    r"help (?:has |is )?(?:arrived|here)",
    r"(?:the )?(?:ambulance|paramedics?|firefighters?|emergency (?:team|services?)) (?:has |have |is |are )?(?:just )?(?:arrived|here)",
    r"(?:les )?(?:secours|pompiers|ambulanciers) (?:sont|viennent d')\s?(?:l[aà]|arriv[eé]s?|arriver)",
    r"(?:l'ambulance|le samu) (?:est|vient d')\s?(?:l[aà]|arriv[eé]e?|arriver)",
    r"وصل(?:ت|ات)? (?:الاسعاف|سيارة الاسعاف|الوقاية المدنية|لامبيلانس|لانبيلانس)",
    r"(?:الاسعاف|لامبيلانس) (?:وصل|وصلت|وصلات|جات)",
    r"(?:wslat|weslat|jat) (?:l|la)? ?(?:ambulance|lambulance|ambilans)|lambulance (?:wslat|weslat|jat)",
)
_NOT_YET = _words(r"when|if|until|quand|si|jusqu'\w*|avant|before|عندما|حتى|اذا|ملي|ila|mli|7ta|yet|encore")


def says_help_arrived(text: str) -> bool:
    said = normalize_for_matching(text)
    unsure = _UNFINISHED.search(text) or _NEGATION.search(said) or _NOT_YET.search(said)
    return bool(_HELP.search(said)) and not unsure


_CORRECTS = re.compile(
    r"^(?:no|non|لا|lla|actually|en fait|sorry|pardon|je me suis tromp\w+|i meant|machi|ماشي)(?!\w)"
)


def find_correction(question: str, text: str) -> str | None:
    """New answer in a message that corrects an earlier one: "no, it's his nose"."""
    said = normalize_for_matching(text)
    start = _CORRECTS.match(said)
    return find_answer(question, said[start.end() :]) if start else None
