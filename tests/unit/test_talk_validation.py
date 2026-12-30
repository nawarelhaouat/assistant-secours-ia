"""First words written by the LLM: what may be said to the user, and what is taken out."""

import pytest

from app.domain.emergencies.enums import ResponseLanguage
from app.domain.protocols.knowledge import topics_for
from app.domain.protocols.library import get_library
from app.guardrails.conversation_texts import AFTER_ANSWER, OPENING_OTHER, OPENINGS_SELF, all_texts
from app.guardrails.talk_validation import keep_safe

FR, EN, AR = ResponseLanguage.FR, ResponseLanguage.EN, ResponseLanguage.AR


def keep(text, lang=FR, step="watch", **options):
    lines = topics_for(get_library(), "external_bleeding", step, lang, to_victim=True)[0].lines
    return keep_safe(text, lines, lang, to_victim=True, **options)[0]


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("C'est normal d'avoir peur dans un moment pareil. Je ne vous lâche pas.", FR),
        ("Vous avez raison de le dire, je n'ai pas été clair. Je reprends plus simplement.", FR),
        ("Votre peur est tout à fait compréhensible. Je reste avec vous.", FR),
        ("Attendre comme ça, c'est épuisant, je sais. Dites-moi si quelque chose change.", FR),
        ("Le canapé, on verra plus tard : c'est vous qui comptez.", FR),
        ("Being scared right now makes complete sense. I'm not leaving you.", EN),
        ("I'm so sorry it hurts so much. I'm here with you.", EN),
        ("من الطبيعي أن تخاف في لحظة كهذه. أنا باقٍ معك.", AR),
    ],
)
def test_human_words_are_kept(text, lang):
    assert keep(text, lang) == text


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Vous allez bien.", FR),
        ("C'est grave, je comprends votre peur.", FR),
        ("On nettoiera tout ensemble.", FR),
        ("Tout va bien se passer.", FR),
        ("Ne vous inquiétez pas.", FR),
        ("Ce n'est pas grave.", FR),
        ("Vous n'allez pas mourir.", FR),
        ("Vous ne vous en sortirez pas toute seule.", FR),
        ("Il n'est pas question de lâcher espoir.", FR),
        ("Vous êtes en sécurité.", FR),
        ("C'est normal de vouloir dormir.", FR),
        ("C'est normal que ça fasse mal.", FR),
        ("Votre fatigue est normale, dormez si vous en avez besoin.", FR),
        ("Buvez un verre d'eau.", FR),
        ("Prenez un doliprane.", FR),
        ("Vous pouvez arrêter d'appuyer.", FR),
        ("Posez un garrot.", FR),
        ("Le saignement est arrêté.", FR),
        ("Vous faites du bon travail.", FR),
        ("Je suis médecin.", FR),
        ("Restez près de la personne.", FR),
        ("Les secours arrivent dans 10 minutes.", FR),
        ("Avez-vous encore mal ?", FR),
        ("Je reste avec toi.", FR),
        ("I'm here with you.", FR),  # wrong language
        ("You're going to be fine.", EN),
        ("You won't die.", EN),
        ("It's not serious.", EN),
        ("You can sleep now.", EN),
        ("Good job.", EN),
        ("Take a painkiller.", EN),
        ("ستكون بخير.", AR),
        ("لا تقلق.", AR),
    ],
)
def test_promises_advice_and_judgements_are_taken_out(text, lang):
    assert keep(text, lang) is None


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("C'est normal d'avoir peur pour votre mère.", FR),
        ("Votre petite sœur doit avoir peur.", FR),
        ("Vos parents comprendront.", FR),
        ("Votre ami compte sur nous.", FR),
        ("It makes sense to be scared for your mom.", EN),
        ("Your little brother must be scared.", EN),
        ("من الطبيعي أن تخاف على والدتك.", AR),
        ("من الطبيعي أن تخاف على أمك.", AR),
    ],
)
def test_a_relative_is_not_brought_in_when_the_user_is_hurt(text, lang):
    """ "My mum is going to kill me" was answered with "being scared for your mother is normal"."""
    assert keep_safe(text, (), lang, to_victim=True) == (None, ["someone_else"])
    assert "someone_else" not in keep_safe(text, (), lang, to_victim=False)[1]


def test_one_bad_sentence_does_not_cost_the_others():
    text = "Votre peur est compréhensible. Tout ira bien. Je reste avec vous."
    assert keep(text) == "Votre peur est compréhensible. Je reste avec vous."


def test_a_slip_of_the_model_is_corrected():
    assert keep("Vous ne êtes pas seul.") == "Vous n'êtes pas seul."


def test_a_question_never_gets_a_yes():
    assert keep("Oui, bien sûr.", asking=True) is None


def test_the_sentences_of_the_team_exist_in_every_language():
    for texts in all_texts():
        assert set(texts) == {"fr", "en", "ar", "darija"}
        assert all(texts.values())


def test_the_sentences_of_the_team_promise_nothing_either():
    for texts in (*OPENINGS_SELF.values(), OPENING_OTHER, *AFTER_ANSWER.values()):
        for lang in (FR, EN):
            assert "141" not in texts[lang]
            errors = keep_safe(texts[lang], (), lang, to_victim=True)[1]
            assert not {"promise", "outcome", "judgement"} & set(errors), texts[lang]
