"""Is the hurt person the one who writes? Read by plain keywords, without the LLM.

"C'est moi la personne": every text must then say "you", and nobody asks whether "the
person" responds. "C'est moi qui appuie" is a helper: only words about being hurt count.
"""

from __future__ import annotations

import re

from app.nlp.extraction import normalize_for_matching
from app.nlp.keywords import split_clauses

SELF, OTHER = "self", "other"


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)")


_HURT = (
    r"(?:(?:re)?coup|br[uû]l|bless|entaill|[eé]bouillant|[eé]corch|cogn|piqu|tap|poignard|plant|[eé]lectrocut"
    r"|cass|tranch|rat|ouvert|mordu|fait (?:tr[eè]s |super )?mal|pris|tomb)\w*"
)
_BODY = (
    r"(?:mains?|doigts?|pouces?|bras|poignets?|coudes?|[eé]paules?|jambes?|genoux?|cuisses?|pieds?|chevilles?|orteils?"
    r"|t[eê]te|front|nez|visage|joue|l[eè]vres?|bouche|cou|ventre|dos|peau|oeil|yeux)"
)
_RELATION = (
    r"(?:p[eè]re|m[eè]re|papa|maman|fr[eè]re|s(?:oe|œ)ur|fils|fille|enfant|b[eé]b[eé]|mari|femme|[eé]poux|[eé]pouse"
    r"|amie?|pote|copa?ine?|voisine?|coll[eè]gue|oncle|tante|cousine?|neveu|ni[eè]ce|grand[- ]?(?:p[eè]re|m[eè]re)|papi|mamie"
    r"|homme|dame|monsieur|gar[cç]on|petite?)"
)
_EN_BODY = (
    r"(?:hands?|fingers?|thumbs?|wrists?|arms?|forearms?|elbows?|shoulders?|legs?|knees?|thighs?|foot|feet|ankles?|toes?"
    r"|head|forehead|face|nose|lips?|neck|belly|palms?|skin)"
)
_EN_RELATION = (
    r"(?:dad|father|mum|mom|mother|brother|sister|son|daughter|kid|child|baby|husband|wife|friend|neighbou?r|colleague"
    r"|uncle|aunt|cousin|grand(?:father|mother|pa|ma)|boyfriend|girlfriend)"
)

_SELF = _any(
    # "Je me suis (fait) coupé", "jme suis brulé", "j'me suis blessée"
    rf"j(?:e|')? ?(?:me|m'?) ?(?:suis|sui|es|ai) (?:bien |vraiment |juste |encore |fait |faite |fais |gravement )*{_HURT}",
    r"je saigne\w*|j'ai (?:une |plusieurs )?(?:grosse |petite |grande )?(?:plaie|coupure|br[uû]lure|blessure|entaille|h[eé]morragie)s?",
    r"j'ai (?:tr[eè]s |trop |super |vraiment )?mal (?:au|aux|[aà] la|[aà] l'|[aà] mon|[aà] ma|partout)",
    r"mon saignement|mon sang|ma (?:plaie|blessure|br[uû]lure|coupure)|mes (?:plaies|blessures|br[uû]lures|coupures)",
    rf"(?:mon|ma|mes|le|la) {_BODY} (?:(?:me )?saigne\w*|(?:est|sont) (?:tout |toute )?{_HURT}|pisse le sang)",
    r"je (?:suis en train de )?(?:m'|me |m)[eé]touffer?|je suis (?:gravement |bien )?(?:bless|br[uû]l|coup)\w*",
    r"je suis (?:la |le |l')?(?:victime|bless[eé]e?|personne (?:qui (?:saigne|est|s'est)|bless\w*|concern\w*)|celui qui saigne|celle qui saigne)",
    r"(?:la |le )?(?:personne|victime|bless[eé]e?|patiente?)(?: bless[eé]e?)? (?:c'est|c'|c|cest|est|bah c'est) moi+",
    r"(?:c'est|c'|c|cest|sait|s'est) (?:bien |juste |que )?(?:de )?moi+(?: m[eê]me)? (?:la |le |l')?(?:personne|victime|bless\w*|patiente?|concern\w*)",
    rf"(?:c'est|c'|c|cest) (?:bien |juste )?moi+(?: m[eê]me)? qui (?:saigne|(?:me |m')?(?:suis|sui|ai) (?:me |fait |[eé]t[eé] )*(?:{_HURT}|mal|la victime))",
    r"(?:c'est|c'|c|cest) (?:bien )?moi+ (?:et )?pas (?:une? |quelqu'un |l'|la )?(?:autre|personne)\w*",
    r"(?:il s'agit|je (?:te |vous )?parle) de moi+",
    r"i(?:'ve| have| just|'ve just| have just| accidentally)? (?:cut|burn(?:ed|t)|hurt|injured|stabbed|scalded|sliced|gashed)"
    rf" (?:myself|my (?:left |right |own )?{_EN_BODY})",
    r"i(?:'m| am| m) (?:\w+ )?(?:bleeding|hurt|injured|wounded|burn(?:ed|t)|choking|the (?:victim|patient|injured|hurt)\w*"
    r"|the (?:person|one)(?: who(?:'s| is)? (?:hurt|bleeding|injured|burn\w+))?)",
    r"i(?:'ve)? (?:got|have) (?:been )?(?:a |an )?(?:deep |bad |big )?(?:cut|burn(?:ed|t)?|stabbed|wound|bitten)",
    r"my (?:wound|cut|bleeding|burn|blood|injury)",
    rf"my (?:left |right )?{_EN_BODY} (?:is|are|won't stop|keeps?) (?:bleeding|cut|burn(?:ed|t))",
    r"it(?:'s| is|s) (?:actually )?me+(?: who(?:'s| is|'m| am)? (?:hurt|bleeding|injured|cut|burn\w*))|it(?:'s| is|s) me+(?: and)? not (?:an?other|someone|some)\w*",
    r"(?:the )?(?:person|victim|patient) is me|i(?:'m| am) (?:talking|speaking) about (?:me|myself)",
    # Arabic, then Darija in both scripts
    r"(?:حرقت|احرقت|جرحت|قطعت) (?:يدي|اصبعي|ذراعي|رجلي|ساقي|راسي|نفسي|وجهي|صبعي|قدمي)",
    r"انا (?:هو |هي )?(?:المصاب|المصابة|المصابه|الضحية|الضحيه|الشخص|المجروح|المجروحة|المجروحه|مصاب|مصابة|مصابه|مجروح|مجروحة|مجروحه|انزف|اختنق)",
    r"(?:الشخص|المصاب|الضحية|الضحيه) (?:هو |هي )?انا|(?:نزيفي|جرحي|حرقي)|لقد (?:جرحت|احترقت)|(?:يدي|رجلي|راسي|اصبعي) (?:تنزف|ينزف)",
    r"(?:تجرحت|تحرقت|تقصت|تكويت) (?:ف|ل|من )?(?:يدي|صبعي|رجلي|راسي|ذراعي|وجهي)|(?:كنزف|كننزف|كنتخنق)|(?:كيسيل|كايسيل) (?:مني|ليا|لي) الدم|الدم (?:كيسيل|كايسيل) (?:مني|ليا|لي)"
    r"|(?:جرحت|حرقت|قطعت) (?:يدي|صبعي|رجلي|راسي)|انا (?:هو |هي )?(?:اللي|لي) (?:مجروح|مجروحة|مجروحه|تجرحت|تحرقت|كنزف|كيسيل)",
    r"(?:t|te|tt)?jre[7h]t (?:yed+i|sba3i|seb3i|rejli|rassi|rasi|rassi|ras[iy])|(?:te?jre[7h]t|te?[7h]re[9q]t) (?:f |mn |men )?(?:yed+i|sba3i|seb3i|rejli|ras+i|draa?3i|wejhi)"
    r"|(?:7re9t|9te3t|9ta3t) (?:yed+i|sba3i|seb3i|rejli|rassi|rasi)|(?:kaysil|kisil|kaysel) (?:meni|liya|lia) d+em|d+em (?:kaysil|kisil|kaysel) (?:meni|liya|lia)"
    r"|ana (?:howa |houwa |hiya )?(?:li |lli )?(?:mejrou[7h]\w*|mjrou[7h]\w*|te?jre[7h]t|te?[7h]re[9q]t)",
)  # fmt: skip
# "It's me": enough on its own, not in "it's me who is pressing".
_ONLY_ME = re.compile(
    r"^(?:\w+ ){0,5}?(?:c'est|c'|c|cest|it's|it is|its|هذا|هادا|راه|hada|rah) (?:bien |juste |de )?(?:moi+|me+|انا|ana)(?: m[eê]me)?$"
    r"|^(?:moi+(?: m[eê]me)?|me+|myself|انا|انا نفسي|ana)$"
)
_NOT_ME = _any(
    r"(?:c'est |c'|c |ce n'est |cest |est )?pas (?:de |pour )?moi+(?: qui \w+| la \w+)?",
    r"(?:it's |its |it is )?not me|(?:it's |it is )?not for me",
    r"(?:ليس|ليست|مش|ماشي|مشي) انا|machi ana|mashi ana",
)
_OTHER = _any(
    rf"c(?:'est|est|') (?:pour )?(?:mon|ma|mes|un|une|notre) (?:petite? )?{_RELATION}(?! (?:qui (?:m'|appu|aide|vient|est l[aà])))",
    rf"(?:mon|ma|notre|un|une|la|le) (?:petite? )?{_RELATION} (?:(?:s'est|est|a [eé]t[eé]|s'est fait|s') ?(?:bien |vraiment )?{_HURT}|saigne|s'[eé]touffe|ne r[eé]pond|r[eé]pond pas)",
    rf"(?:it's|it is|its) (?:for )?(?:my|a|an) (?:little )?{_EN_RELATION}",
    rf"my (?:little )?{_EN_RELATION} (?:is|has|was|got|just|cut|burn\w*|hurt)(?: \w+)? ?(?:bleeding|cut|burn\w*|hurt|injured|choking|stabbed|himself|herself)",
    r"(?:c'est|il s'agit d'|c'est pour) ?quelqu'un d'autre|(?:it's|it is) someone else",
)  # fmt: skip
_UNSURE = re.compile(r"(?<!\w)(?:si|if|quand|when|j'ai peur (?:de|que)|afraid)(?!\w)")
_DENIED = re.compile(r"(?<!\w)(?:je (?:ne )?(?:saigne|suis) pas|j'ai pas|i'm not|i am not)(?!\w)")
# "He", "she", "someone": the message is about another person.
_THIRD = _any(
    r"il|elle|ils|elles|lui|quelqu'un|un (?:homme|monsieur|gar[cç]on|passant)|une (?:femme|dame|personne|fille)|la personne|la victime"
    rf"|(?:mon|ma|mes|notre|nos) (?:petite? )?{_RELATION}s?",
    rf"he|she|him|her|they|them|someone|somebody|my (?:little )?{_EN_RELATION}|(?:a|the) (?:man|woman|guy|person|victim)",
    r"هو|هي|شخص|الشخص|احد|شي واحد|واحد|رجل|امراة|امراه|\S*(?:امي|ابي|ولدي|بنتي|خويا|ختي|جدي|جدتي|صديقي|ابني|ابنتي)",
    r"howa|houwa|hiya|chi wa7ed|wa7ed|khouya|khti|weldi|bnti|mama|baba",
)  # fmt: skip


def who_is_hurt(text: str) -> str | None:
    """``"self"``, ``"other"``, or ``None`` when the words do not say. The last statement wins."""
    found: str | None = None
    for clause in split_clauses(text):
        said = normalize_for_matching(clause)
        if not said:
            continue
        if (_NOT_ME.search(said) and not re.search(r"pas moi+ (?:qui|la|le) \w+ ?\?", said)) or (
            _OTHER.search(said) and not _SELF.search(said)
        ):
            found = OTHER
        elif _DENIED.search(said):
            continue
        elif (_SELF.search(said) and not _UNSURE.search(said)) or _ONLY_ME.search(said):
            found = SELF
    return found


def speaks_of_someone_else(text: str) -> bool:
    return bool(_THIRD.search(normalize_for_matching(text)))


def insists_it_is_me(text: str) -> bool:
    """The whole message is only about who is hurt: "et ben c'est moi la personne !"."""
    said = normalize_for_matching(text)
    return (
        len(said.split()) <= 10
        and who_is_hurt(text) == SELF
        and bool(re.search(r"moi|(?<!\w)me(?!\w)|victim|انا|ana", said))
    )


_FEELS_FAINT = _any(
    r"(?:la )?t[eê]te (?:qui |me )?tourn\w*|vertiges?|[eé]tourdie?s?|je (?:me sens|suis) (?:tr[eè]s )?(?:faible|bizarre|partir|mal)|(?:je )?(?:vais|va) (?:m'[eé]vanouir|tomber|partir)|tomb\w* dans les pommes|vois (?:flou|trouble|noir|plus rien|des [eé]toiles)|(?:trop |tr[eè]s |si )froid|je tremble|je transpire|sueurs?(?: froides?)?",
    r"dizzy|light ?headed|woozy|(?:feel|feeling) (?:faint|weak|cold|sick)|(?:going to|gonna|about to) (?:faint|pass out|collapse)|vision (?:is )?(?:blurry|blurred)|(?:so|very|really) cold|i(?:'m| am) (?:shaking|sweating)",
    r"دايخ|دايخة|دوخة|بالدوخة|بالدوار|دوار|غادي نطيح|غادي نسخف|ساغمى علي|سيغمى علي|بارد عليا بزاف|البرد بزاف|كنترعد|كنعرق",
    r"dayekh|daykh|daykha|dokha|ghadi nti7|ghadi nskhef|kantr3ed|kan3re9",
)  # fmt: skip


def feels_faint(text: str) -> bool:
    """Signs that the sheets answer with "call again", said by the hurt user about themselves."""
    return any(
        _FEELS_FAINT.search(said)
        and not re.search(r"(?<!\w)(?:pas|plus de|not|no longer|n't|ما)(?!\w)", said)
        for said in map(normalize_for_matching, split_clauses(text))
    )
