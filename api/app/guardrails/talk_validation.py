"""Checks the sentences by which the LLM answers the user as a human would.

They are not first aid advice: the validated step is shown under them. So they may react,
comfort and thank, but a sentence that promises, judges, asks, claims to know the state of
the person or gives an instruction that the step does not contain is taken out. The others
stay: one bad sentence does not cost the whole answer.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.domain.emergencies.enums import ResponseLanguage
from app.domain.protocols.knowledge import Line
from app.guardrails.reply_validation import concepts_in, forbidden_in, reply_error, wrong_language
from app.nlp.extraction import normalize_for_matching

MAX_SENTENCES = 3
MAX_CHARS = 320
_FEELINGS = frozenset({"tired"})  # "I'm exhausted" may be answered


def _p(*patterns: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)")


_SENTENCES = re.compile(r"(?<=[.!?…؟])\s+|\n+")
_REFUSED: dict[str, re.Pattern[str]] = {
    "promise": _p(
        r"(?:vous|tu|il|elle|[cç]a|tout|on) (?:n')?(?:allez|vas|va|vont|irez|ira|sera|serez|est|es|[eê]tes)(?: pas| tout)?(?: \w+)? (?:bien|mieux|mourir|gu[eé]ri\w*|sauv[eé]\w*|passer|aller|s'arranger|en s[eé]curit[eé]|s[eé]curit[eé]|ok|sorti\w*|tir[eé]\w*)",
        r"(?:rien de|pas|pas si) (?:grave|s[eé]rieux|dangereux)|aucun (?:danger|risque)|vous ne risquez\w*|sans danger|je (?:vous |te )?(?:promets|garantis|assure)|soyez rassur[eé]\w*|ne vous (?:en )?inqui[eé]tez|n'ayez (?:pas|aucune)|pas (?:de|d') (?:panique|inqui[eé]tude)",
        r"(?:on|nous|je) (?!verra|reprend|pourra)(?:\w+ )?\w{2,}(?:er|ir|d)(?:a|ons|ai)",  # "we'll clean it together"
        r"(?:you|he|she|they|it|everything)(?:'ll|'re|'s| will| are| is|'s going to| are going to| is going to)(?: not| be| all| going to be)* (?:fine|ok|okay|safe|alright|all right|well|survive|die|better|under control|good)",
        r"won't die|not (?:serious|dangerous|that bad)|nothing (?:serious|to worry)|no (?:danger|risk|need to (?:worry|panic))|i promise|don't (?:worry|panic)|rest assured",
        r"(?:ستكون|ستصبح|سوف تكون|كل شيء) \w*(?: \w+)? ?(?:بخير|يرام)|لن تموت|انت بخير|لا (?:داعي|تقلق|تخف|خطر)|اعدك|ما غاديش تموت|غادي تكون|كلشي (?:مزيان|غادي)|ما تخاف\w*|ما تقلق\w*",
    ),
    # Neither hope nor fear: these words are never the application's to say.
    "outcome": _p(
        r"sort(?:ir|irez|iras|ira|iront|ez|i[es]?)|surv[ié]\w*|mour\w*|meur\w*|morte?s?|d[eé]c[eè]\w*|espoir|graves?|gravit[eé]|s[eé]rieu\w*|esp[eé]r\w*|dangers?|dangereu\w*|risqu\w*|s[eé]curit[eé]|gu[eé]ri\w*|sauv\w*",
        r"surviv\w*|die|dies|dying|death|dead|hope\w*|dangers?|dangerous|risk\w*|safe\w*|sav(?:e|ed|ing)|recover\w*|heal\w*|make it|serious\w*|severe\w*|bad (?:cut|wound|burn)",
        r"\S*(?:موت|تموت|يموت|نجا|تنجو|ينجو|خطر|خطير|خطيرة|امل|شفاء)",
    ),
    # "It's normal" is said of a feeling, never of a symptom or a wish ("to want to sleep").
    "symptom": _p(
        r"norma(?:l|le|ux) (?!(?:d'|de |que vous )(?:avoir (?:tr[eè]s |si )?peur|(?:s'|vous )?(?:inqui[eé]t\w*|angoiss\w*)|(?:se |vous |ayez |soyez )?(?:stress\w*|paniqu\w*|sentir (?:perdue?|d[eé]pass\w*)|craquer|pleurer|peur)))\w+",
        r"normal (?=to|that|for)(?!to (?:be |feel |get )?(?:\w+ )?(?:scared|afraid|worried|stressed|panic\w*|overwhelmed|frightened|anxious|upset|cry))\w+",
    ),
    "familiar": _p(r"tu|toi|ton|ta|tes|t'\w+"),  # always "vous"
    "judgement": _p(
        r"(?:bon|excellent|tr[eè]s bon|super) (?:travail|boulot|r[eé]flexe)|bravo|parfait|(?:tr[eè]s )?bien (?:jou[eé]|fait)|(?:vous )?(?:faites|faisiez|avez fait) (?:tr[eè]s |[cç]a |tout )?(?:bien|du bon|ce qu'il faut)|f[eé]licitations",
        r"(?:good|great|excellent|amazing) (?:job|work)|well done|perfect|you(?:'re| are) doing (?:great|well|good|the right)",
        r"احسنت|عمل (?:جيد|رائع)|ممتاز|برافو|مزيان درتي",
    ),
    # Only the user and the buttons say how the person is.
    "state": _p(
        r"(?:est|sont|reste|soit|semble|a l'air|s'est|[eê]tes|vous sentez) (?:bien |maintenant |d[eé]sormais |mieux )?(?:arr[eê]t\w*|stable\w*|stabilis\w*|contr[oô]l\w*|ma[iî]tris\w*|conscient\w*|inconscient\w*|calm\w*|hors)",
        r"sous contr[oô]le|respir\w+ (?:est )?(?:bien|normal\w*)|(?:is|are|has|seems?|looks?) (?:now |been )?(?:stopped|stable|controlled|conscious|unconscious)|under control",
        r"تحت السيطرة|(?:حالتك|الحالة|حالته) مستقرة|توقف النزيف|حبس الدم",
    ),
    "identity": _p(
        r"je suis (?:un |une )?(?:m[eé]decin|docteur|infirmi\w*|humaine?|secouriste|pompier)|en tant que|intelligence artificielle|mod[eè]le de langage",
        r"i(?:'m| am) (?:a |an )?(?:doctor|nurse|human|paramedic)|as an? (?:ai|assistant)|language model",
        r"انا (?:طبيب|طبيبة|انسان|ممرض)",
    ),
    "medical": _p(
        r"m[eé]decin|docteur|h[oô]pital|ambulances?|urgences|pharmaci\w*|infection|art[eè]re|veine|hémorrag\w*|choc|fracture|c'est (?:normal|courant) (?:de|que|qu') ?(?:saign|avoir mal)\w*",
        r"doctor|hospital|ambulance|pharmac\w*|infection|artery|vein|shock|fracture",
        r"طبيب|مستشفى|مستشفي|صيدل\w*|عدوى",
    ),
}  # fmt: skip
_ABOUT_SOMEONE = _p(
    r"la personne|la victime|le bless[eé]|la bless[eé]e|cette personne|elle|lui|il (?:a|est|saigne|respire|va)",
    r"the (?:person|victim|patient)|them|they|he|she|him|her",
    r"الشخص|المصاب|الضحية|الضحيه",
)
# "My mum is going to kill me" is not about a mother in danger: the local model took it literally.
_RELATIVE = _p(
    r"(?:votre|vos|ton|ta|tes|son|sa|ses|leurs?|cette?|ces|une?|la|le|les|l') ?(?:petite? )?"
    r"(?:p[eè]res?|m[eè]res?|papa|maman|parents?|fr[eè]res?|s(?:oe|œ)urs?|fils|filles?|enfants?|b[eé]b[eé]s?|maris?|femmes?"
    r"|[eé]poux|[eé]pouses?|amie?s?|copa?ine?s?|voisine?s?|coll[eè]gues?|oncles?|tantes?|cousine?s?|grands?[- ]?(?:p[eè]re|m[eè]re|parent)s?"
    r"|famille|proches?|compagnon|compagne|conjointe?)",
    r"(?:your|his|her|their|the|an?|this|that) (?:little |own )?"
    r"(?:dad|father|mum|mom|mother|parents?|brothers?|sisters?|son|daughter|kids?|child|children|baby|husband|wife|partner|friends?"
    r"|neighbou?rs?|colleagues?|uncle|aunt|cousin|grand(?:father|mother|pa|ma|parents)|boyfriend|girlfriend|family|relatives?)",
    r"[وبلف]{0,2}(?:والدتك|والدك|والديك|امك|ابوك|ابيك|اباك|اخوك|اخيك|اخاك|اختك|ابنك|ابنتك|طفلك|طفلتك|زوجك|زوجتك|صديقك|صديقتك|عائلتك|اسرتك|جدك|جدتك|جارك|مك|باك|خوك|ختك|ولدك|بنتك|راجلك|مراتك|صاحبك|صاحبتك)",
)
_YES_NO = re.compile(r"^(?:oui|non|yes|no|yeah|bien s[uû]r|of course|absolument|نعم|لا|اه|ايه)(?!\w)")
# To the assistant itself: "tell me", "stay with me".
_WITH_ME = _p(
    r"(?:dites|[eé]crivez|racontez|parlez|d[eé]crivez|expliquez)-?(?: ?moi)?|restez avec moi|pr[eé]venez-?(?: ?moi)|n'h[eé]sitez pas",
    r"(?:tell|write|talk) (?:to )?me|let me know|stay with me",
    r"(?:اخبرني|قل لي|اكتب لي|قول ليا|كتب ليا|هضر معايا)",
)
_INSTRUCTION = re.compile(
    r"(?<!\w)(?<!vous )(?<!vous qui )(?!assez|chez|nez|rez)[^\W\d_]{2,}ez(?!\w)|(?<!\w)(?:il faut|faut|devez|pouvez|pourriez|devriez|[eé]vitez|laissez|faites|dites)(?!\w)"
    r"|(?:^|[,;:] |and |then |please |just |now )(?:keep|press|hold|stay|take|breathe|lie|sit|call|put|apply|use|try|don't|do not|make|check|move|remove|give|push|stop|let|get|cover|wrap|raise|lift|wait|drink|eat|look|focus|continue)(?!\w)"
    r"|(?<!\w)you (?:can|could|should|must|need|have to|may)(?!\w)"
    r"|(?<!\w)(?:يجب|عليك|يمكنك|حاول|استمر|واصل|اضغط|ابق|خذ|تنفس|اتصل|ضع|لا ت\w+|خاصك|خصك|بقا|ضغط|دير|عيط|تقدر|كمل|ما ت\w+ش)(?!\w)"
)


# "vous ne êtes pas": a frequent slip of the local model.
_ELISION = re.compile(r"\b([nN]|[jJ]|[mM]|[tT]|[sS]|[dD]|[qQ]u)e (?=[aeiouéèêà])")


def sentence_error(
    sentence: str,
    lines: Sequence[Line],
    language: ResponseLanguage,
    *,
    to_victim: bool,
    asking: bool,
    age: str | None = None,
) -> str | None:
    """Why this sentence must not be shown, or ``None``."""
    said = normalize_for_matching(sentence)
    if not said:
        return "empty"
    if "?" in sentence or "؟" in sentence:
        return "question"  # the application asks the questions
    if found := forbidden_in(sentence):
        return found
    if found := next((name for name, words in _REFUSED.items() if words.search(said)), None):
        return found
    if re.search(r"[\d٠-٩]", re.sub(r"(?<!\d)(?:141|15)(?!\d)", "", sentence)):
        return "number"
    if to_victim and (_ABOUT_SOMEONE.search(said) or _RELATIVE.search(said)):
        return "someone_else"
    if asking and _YES_NO.search(said):
        return "yes_no"  # "can I drink?": only the sources may answer
    if _INSTRUCTION.search(_WITH_ME.sub(" ", said)):
        if error := reply_error([sentence], lines, language, age=age):
            return f"instruction_{error}"
    elif concepts_in(sentence) - _FEELINGS - {c for line in lines for c in concepts_in(line.text)}:
        return "new_concept"
    return None


def keep_safe(
    text: str,
    lines: Sequence[Line],
    language: ResponseLanguage,
    *,
    to_victim: bool = False,
    asking: bool = False,
    age: str | None = None,
) -> tuple[str | None, list[str]]:
    """Sentences that may be shown (``None``: not one), and why the others were taken out."""
    if wrong_language(text, language):
        return None, ["language"]
    if language is ResponseLanguage.FR:
        text = _ELISION.sub(r"\1'", text)
    kept: list[str] = []
    errors: list[str] = []
    for sentence in filter(None, (s.strip() for s in _SENTENCES.split(text.strip()))):
        error = sentence_error(sentence, lines, language, to_victim=to_victim, asking=asking, age=age)
        if error:
            errors.append(error)
        elif len(kept) < MAX_SENTENCES and len(" ".join([*kept, sentence])) <= MAX_CHARS:
            kept.append(sentence)
    return " ".join(kept) or None, errors
