"""Lightweight deterministic language heuristic.

Used as a fallback (technical failures, missing model detection) and as a sanity
signal. It deliberately does not rely on script alone: Arabic script can be
Modern Standard Arabic or Darija, and Darija can be written in Latin script.
"""

from __future__ import annotations

import re

from app.domain.emergencies.enums import DetectedLanguage, RequestLanguage

_ARABIC_LETTER = re.compile(r"[؀-ۿ]")
_LATIN_LETTER = re.compile(r"[a-zA-ZÀ-ÿ]")
_WORD = re.compile(r"[\w']+", re.UNICODE)

_DARIJA_AR = {
    "واش",
    "ديال",
    "دابا",
    "دابة",
    "بزاف",
    "شي",
    "ماشي",
    "طاح",
    "طيح",
    "هاد",
    "راه",
    "راها",
    "فين",
    "شنو",
    "علاش",
    "مزيان",
    "دغيا",
    "عافاك",
    "خويا",
    "ختي",
    "ولدي",
    "بنتي",
    "ماعرفتش",
    "ماكيجاوبش",
    "كيتنفس",
    "كيجاوب",
    "ماكيتنفسش",
    "بغيت",
    "كاين",
    "كاينة",
    "ليه",
    "ليها",
    "حتى",
    "واحد",
    "غير",
    "تقدر",
    "عيط",
    "ماقادرش",
    "مابقاش",
    "كيهضر",
    "تحرق",
    "تجرح",
}
_MSA = {
    "هل",
    "إنه",
    "انه",
    "لقد",
    "سقط",
    "يستجيب",
    "الذي",
    "التي",
    "ليس",
    "لا",
    "لم",
    "يتنفس",
    "فقد",
    "الوعي",
    "شخص",
    "أمامي",
    "يعاني",
    "رجل",
    "امرأة",
    "طفل",
    "ماذا",
    "أفعل",
    "يوجد",
}
_FRENCH = {
    "le",
    "la",
    "les",
    "il",
    "elle",
    "est",
    "ne",
    "pas",
    "je",
    "un",
    "une",
    "des",
    "et",
    "mais",
    "respire",
    "personne",
    "tombé",
    "tombe",
    "répond",
    "repond",
    "sang",
    "saigne",
    "plus",
    "mon",
    "ma",
    "sais",
    "qui",
    "avec",
    "dans",
    "sur",
    "au",
    "du",
    "de",
    "brûlé",
    "brule",
}
_ENGLISH = {
    "the",
    "is",
    "isn't",
    "are",
    "was",
    "he",
    "she",
    "my",
    "his",
    "her",
    "i",
    "it",
    "and",
    "not",
    "can't",
    "cannot",
    "doesn't",
    "has",
    "with",
    "from",
    "someone",
    "breathing",
    "bleeding",
    "fell",
    "unconscious",
    "help",
}
_ARABIZI = {
    "wach",
    "wech",
    "ma",
    "dyal",
    "diyal",
    "daba",
    "bzaf",
    "bzzaf",
    "chi",
    "rah",
    "raha",
    "tah",
    "ta7",
    "khouya",
    "khoya",
    "kaytnfes",
    "kaytnafes",
    "kayjaweb",
    "kayjawebch",
    "makayjawebch",
    "ma3reftch",
    "m3reftch",
    "3afak",
    "fin",
    "chno",
    "3lach",
    "mzyan",
    "mezyan",
    "dghya",
    "hna",
    "had",
    "wlidi",
    "bnti",
    "mabghach",
    "kayn",
    "kayna",
    "tjre7",
    "t7req",
    "dem",
    "ghir",
}
# Darija verb aspect prefixes (ka-/ta-) and negation circumfix ma...ch in Latin script.
_ARABIZI_PATTERN = re.compile(r"\b(ka|ta)[a-z0-9]{3,}\b|\bma[a-z0-9]{2,}(ch|sh)\b|[a-z][3792][a-z]")
_DARIJA_AR_PATTERN = re.compile(r"(^|\s)(ك|ت)[يت][؀-ۿ]{2,}|(^|\s)ما[؀-ۿ]{2,}ش(\s|$)")


def _tokens(text: str) -> list[str]:
    return [t.casefold() for t in _WORD.findall(text.replace("’", "'"))]


def detect_language(text: str) -> DetectedLanguage:
    tokens = _tokens(text)
    if not tokens:
        return DetectedLanguage.UNKNOWN
    arabic_letters = len(_ARABIC_LETTER.findall(text))
    latin_letters = len(_LATIN_LETTER.findall(text))
    total = arabic_letters + latin_letters
    if total == 0:
        return DetectedLanguage.UNKNOWN

    lowered = text.casefold()
    darija_ar = sum(t in _DARIJA_AR for t in tokens) + len(_DARIJA_AR_PATTERN.findall(text))
    msa = sum(t in _MSA for t in tokens)
    french = sum(t in _FRENCH for t in tokens)
    english = sum(t in _ENGLISH for t in tokens)
    arabizi = sum(t in _ARABIZI for t in tokens) + len(_ARABIZI_PATTERN.findall(lowered))

    has_arabic = arabic_letters / total >= 0.15
    has_latin = latin_letters / total >= 0.15
    if has_arabic and has_latin:
        return DetectedLanguage.MIXED
    if has_arabic:
        return DetectedLanguage.DARIJA if darija_ar > 0 and darija_ar >= msa / 2 else DetectedLanguage.AR
    # Latin script: English, French, Darija in Latin script (Arabizi), or a mix.
    if english > max(french, arabizi):
        return DetectedLanguage.EN
    if french >= 2 and arabizi >= 2:
        return DetectedLanguage.MIXED
    if arabizi > french:
        return DetectedLanguage.DARIJA
    if french > 0:
        return DetectedLanguage.FR
    return DetectedLanguage.UNKNOWN


def resolve_language(
    requested: RequestLanguage,
    model_detected: DetectedLanguage | None,
    heuristic: DetectedLanguage,
) -> DetectedLanguage:
    """Explicit client choice wins; otherwise model detection, then the heuristic.

    English is the exception: the prompt does not list it as a possible value, so
    the heuristic is trusted over the model.
    """
    if requested is not RequestLanguage.AUTO:
        return DetectedLanguage(requested.value)
    if heuristic is DetectedLanguage.EN:
        return heuristic
    if model_detected is not None and model_detected is not DetectedLanguage.UNKNOWN:
        return model_detected
    return heuristic


def script_conflicts(requested: RequestLanguage, heuristic: DetectedLanguage) -> bool:
    """True when the declared language is clearly incompatible with the message script."""
    if requested in {RequestLanguage.FR, RequestLanguage.EN}:
        return heuristic in {DetectedLanguage.AR}
    if requested is RequestLanguage.AR:
        return heuristic in {DetectedLanguage.FR, DetectedLanguage.EN}
    return False
