"""Predefined labels of the first aid report, in the four interface languages.

NOTE: wording to be reviewed by the team / a qualified referent.
"""

from __future__ import annotations

from app.domain.emergencies.enums import ReportedSign
from app.domain.protocols.questions import Texts


def _t(fr: str, en: str, ar: str, darija: str) -> Texts:
    return {"fr": fr, "en": en, "ar": ar, "darija": darija}


FIELD_LABELS: dict[str, Texts] = {
    "consciousness": _t("Conscience", "Consciousness", "الوعي", "الوعي"),
    "breathing": _t("Respiration", "Breathing", "التنفس", "التنفس"),
    "external_bleeding": _t("Saignement", "Bleeding", "النزيف", "الدم"),
}

NOT_KNOWN = _t("Non renseigné", "Not known", "غير معروف", "ما معروفش")

VALUE_LABELS: dict[tuple[str, str], Texts] = {
    ("consciousness", "conscious"): _t("Répond", "Responds", "يستجيب", "كيجاوب"),
    ("consciousness", "unconscious"): _t("Ne répond pas", "Does not respond", "لا يستجيب", "ما كيجاوبش"),
    ("breathing", "normal"): _t("Normale", "Normal", "طبيعي", "مزيان"),
    ("breathing", "abnormal"): _t("Anormale", "Abnormal", "غير طبيعي", "ماشي مزيان"),
    ("breathing", "absent"): _t("Absente", "Absent", "منعدم", "ما كيتنفسش"),
    ("external_bleeding", "present"): _t("Présent", "Present", "موجود", "كاين"),
    ("external_bleeding", "absent"): _t("Aucun signalé", "None reported", "لم يُبلَّغ عن نزيف", "ما كاينش"),
}

# "Is the person breathing normally? No" does not say whether they breathe at all.
NOT_NORMAL = _t(
    "Absente ou anormale", "Absent or abnormal", "منعدم أو غير طبيعي", "ما كيتنفسش ولا ماشي مزيان"
)

SIGN_LABELS: dict[ReportedSign, Texts] = {
    ReportedSign.FALL: _t("Chute", "Fall", "سقوط", "طيحة"),
    ReportedSign.CHEST_PAIN: _t("Douleur dans la poitrine", "Chest pain", "ألم في الصدر", "الحريق فالصدر"),
    ReportedSign.UNABLE_TO_SPEAK_OR_COUGH: _t(
        "Ne peut ni parler ni tousser",
        "Unable to speak or cough",
        "لا يستطيع الكلام أو السعال",
        "ما قادرش يهضر ولا يكحّ",
    ),
    ReportedSign.OBJECT_IN_AIRWAY: _t(
        "Corps étranger avalé ou coincé",
        "Object swallowed or stuck",
        "جسم غريب مبتلع أو عالق",
        "شي حاجة بلعها ولا حصلات",
    ),
    ReportedSign.FACIAL_DROOP: _t(
        "Visage ou bouche de travers",
        "Drooping face or mouth",
        "ميلان في الوجه أو الفم",
        "الوجه ولا الفم مايل",
    ),
    ReportedSign.SPEECH_DIFFICULTY: _t(
        "Difficulté à parler", "Difficulty speaking", "صعوبة في الكلام", "الهضرة صعيبة عليه"
    ),
    ReportedSign.LIMB_WEAKNESS: _t(
        "Faiblesse d'un bras ou d'une jambe",
        "Weakness of an arm or a leg",
        "ضعف في ذراع أو ساق",
        "اليد ولا الرجل ضعيفة",
    ),
    ReportedSign.BURN_INJURY: _t("Brûlure", "Burn", "حرق", "حرقة"),
    ReportedSign.WOUND: _t("Plaie", "Wound", "جرح", "جرحة"),
    ReportedSign.SEIZURE: _t("Convulsions", "Seizure", "تشنجات", "كيترعد (تشنجات)"),
    ReportedSign.CYANOSIS: _t(
        "Peau ou lèvres bleues", "Blue skin or lips", "زرقة الجلد أو الشفتين", "الجلد ولا الشفايف زرقين"
    ),
    ReportedSign.PAIN: _t("Douleur", "Pain", "ألم", "الحريق"),
    ReportedSign.OTHER: _t("Autre signe", "Other sign", "علامة أخرى", "علامة أخرى"),
}


def value_label(field: str, value: str, *, from_message: bool) -> Texts:
    if value == "unknown":
        return NOT_KNOWN
    if (field, value) == ("breathing", "abnormal") and not from_message:
        return NOT_NORMAL
    return VALUE_LABELS[(field, value)]
