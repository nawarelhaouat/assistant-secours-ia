"""Fixed sentences that make the exchange a conversation, in the four interface languages.

Written by the team. They open an answer when the LLM is not asked (a tap, an urgent step)
or when its own sentence was refused, and they speak to the hurt person when it is the user.

NOTE: wording to be reviewed by the team / a qualified referent.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.domain.protocols.adaptation import SituationEvent
from app.domain.protocols.models import DONE
from app.domain.protocols.questions import NO, YES, Texts, asked


def _t(fr: str, en: str, ar: str, darija: str) -> Texts:
    return {"fr": fr, "en": en, "ar": ar, "darija": darija}


# First answer to somebody who is hurt.
OPENINGS_SELF: Mapping[str, Texts] = {
    "external_bleeding": _t(
        "Je suis là avec vous. On s'occupe de ce saignement tout de suite.",
        "I'm here with you. Let's deal with that bleeding right now.",
        "أنا هنا معك. لنهتم بهذا النزيف فوراً.",
        "أنا هنا معاك. يلاه نتكلّفو بهاد الدم دابا.",
    ),
    "burn": _t(
        "Aïe, ça doit faire mal. Je suis là, on s'occupe de cette brûlure tout de suite.",
        "Ouch, that must hurt. I'm here, let's deal with that burn right now.",
        "لا بد أن هذا مؤلم. أنا هنا، لنهتم بهذا الحرق فوراً.",
        "أكيد كتضرّك. أنا هنا، يلاه نتكلّفو بهاد الحرقة دابا.",
    ),
    "choking": _t("Je suis là. On agit tout de suite.", "I'm here. Let's act right now.", "أنا هنا. لنتصرف فوراً.", "أنا هنا. يلاه دابا."),
    "suspected_stroke": _t(
        "Je suis là avec vous. On prend les choses une par une.",
        "I'm here with you. Let's take this one step at a time.",
        "أنا هنا معك. لنأخذ الأمور خطوة بخطوة.",
        "أنا هنا معاك. غادي نمشيو حاجة بحاجة.",
    ),
}  # fmt: skip
OPENING_OTHER = _t(
    "Je suis avec vous, on va s'en occuper ensemble.",
    "I'm with you, we'll handle this together.",
    "أنا معك، سنتعامل مع هذا معاً.",
    "أنا معاك، غادي نتكلّفو بهادشي بجوج.",
)
# "It's me!", after questions about "the person".
VICTIM_IS_USER = _t(
    "Pardon, j'avais mal compris : c'est vous qui avez besoin d'aide. Je suis avec vous.",
    "Sorry, I misunderstood: you're the one who needs help. I'm with you.",
    "عذراً، أسأت الفهم: أنت من يحتاج إلى المساعدة. أنا معك.",
    "سمح ليا، ما فهمتش مزيان: نتا اللي محتاج المساعدة. أنا معاك.",
)
# Said again: it was already understood, and must be shown.
VICTIM_CONFIRMED = _t(
    "Oui, c'est bien vous, j'ai compris. Tout ce que je vous dis est pour vous.",
    "Yes, it's you, I understood. Everything I tell you is for you.",
    "نعم، الأمر يخصك أنت، لقد فهمت. كل ما أقوله موجّه إليك.",
    "آه، نتا هو، فهمت. كلشي اللي كنقول ليك راه ليك نتا.",
)
VICTIM_IS_OTHER = _t(
    "D'accord, il s'agit de quelqu'un d'autre.",
    "OK, it's about someone else.",
    "حسناً، الأمر يتعلق بشخص آخر.",
    "واخا، الأمر كيتعلق بشي واحد آخر.",
)
SELF_CHOICE = _t("C'est moi", "It's me", "أنا المصاب", "أنا هو")

# After a tap: (question of the step, answer).
AFTER_ANSWER: Mapping[tuple[str, str], Texts] = {
    ("bleeding_controlled", YES): _t(
        "D'accord, appuyer suffit. On passe au bandage.",
        "OK, pressing is enough. Now the bandage.",
        "حسناً، الضغط يكفي. ننتقل إلى الضمادة.",
        "واخا، الضغط كافي. دابا ندوزو للفاصمة.",
    ),
    ("bleeding_controlled", "no_limb"): _t(
        "D'accord, appuyer ne suffit pas. On passe à autre chose, tout de suite.",
        "OK, pressing isn't enough. Let's switch to something else, right now.",
        "حسناً، الضغط لا يكفي. ننتقل إلى حل آخر فوراً.",
        "واخا، الضغط ما كافيش. ندوزو لحاجة أخرى دابا.",
    ),
    ("bleeding_controlled", "no_other"): _t(
        "D'accord. À cet endroit, le plus important est de ne pas relâcher.",
        "OK. In that place, what matters most is not letting go.",
        "حسناً. في هذا المكان، الأهم هو ألا ترفع يدك.",
        "واخا. فهاد البلاصة، الأهم هو ما تطلقش.",
    ),
    ("airway_cleared", YES): _t(
        "L'air passe de nouveau. On reste attentif.",
        "Air is getting through again. Let's stay alert.",
        "الهواء يمر من جديد. لنبقَ منتبهين.",
        "الهوا رجع كيدوز. نبقاو حاضيين.",
    ),
    ("airway_cleared", NO): _t("D'accord, on continue.", "OK, we keep going.", "حسناً، نواصل.", "واخا، نكمّلو."),
    ("", DONE): _t("Merci, on continue.", "Thanks, let's go on.", "شكراً، نواصل.", "شكراً، نكمّلو."),
}  # fmt: skip
AFTER_EVENT: Mapping[SituationEvent, Texts] = {
    SituationEvent.BLEEDING_AGAIN: _t(
        "D'accord, ça saigne de nouveau. On reprend la pression tout de suite.",
        "OK, it's bleeding again. Back to pressing right away.",
        "حسناً، عاد النزيف. نعود إلى الضغط فوراً.",
        "واخا، رجع الدم كيسيل. نعاودو الضغط دابا.",
    ),
}

# The questions asked before a protocol starts, to the hurt person.
SELF_CLARIFICATIONS: Mapping[str, Texts] = {
    "breathing": asked("breathing_normally", to_victim=True)[0],
    "external_bleeding": _t("Est-ce que vous saignez ?", "Are you bleeding?", "هل تنزف؟", "واش كيسيل منك الدم؟"),
    "general": _t(
        "Racontez-moi ce qui vous arrive : où avez-vous mal, et depuis quand ?",
        "Tell me what's happening to you: where does it hurt, and since when?",
        "أخبرني بما يحدث لك: أين تشعر بالألم، ومنذ متى؟",
        "عاود ليا شنو واقع ليك: فين كيضرّك، ومن إمتى؟",
    ),
}  # fmt: skip
# Labels of the buttons, said by the hurt person.
SELF_EVENT_LABELS: Mapping[SituationEvent, Texts] = {
    SituationEvent.HELP_ARRIVED: _t("Les secours sont là", "Help is here", "وصل الإسعاف", "وصل الإسعاف"),
}


def all_texts() -> list[Texts]:
    """For the medical review and the tests."""
    return [
        *OPENINGS_SELF.values(),
        OPENING_OTHER,
        VICTIM_IS_USER,
        VICTIM_CONFIRMED,
        VICTIM_IS_OTHER,
        SELF_CHOICE,
        *AFTER_ANSWER.values(),
        *AFTER_EVENT.values(),
        *SELF_CLARIFICATIONS.values(),
        *SELF_EVENT_LABELS.values(),
    ]
