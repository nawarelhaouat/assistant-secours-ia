"""Which validated text answers a question, and which of its lines."""

import pytest

from app.domain.conversation import Intent
from app.domain.emergencies.enums import ResponseLanguage
from app.domain.protocols.knowledge import answer_lines, topics_for
from app.domain.protocols.library import get_library
from app.nlp.topics import choose_topic, lines_for
from app.nlp.victim import SELF, who_is_hurt
from app.retrieval.retriever import Passage
from app.retrieval.side_topics import side_topics

FR = ResponseLanguage.FR
HOW = [Intent.ASK_HOW.value]


def texts(step):
    return topics_for(get_library(), *step.split("/"), FR)


def chosen(step, question, index, intents=HOW):
    topics = texts(step)
    found, lines = choose_topic(question, topics, index, (), intents)
    return None if found is None else (topics[found].title, lines)


def test_only_texts_opened_by_the_step_can_answer():
    everywhere = {
        s.id: {t.title for t in topics_for(get_library(), p.category.value, s.id, FR)}
        for p in get_library()
        for s in p.steps
    }
    assert "Poser le garrot" not in everywhere["compress"]
    assert "Poser le garrot" in everywhere["tourniquet"]
    assert "Faire les compressions" not in everywhere["check_breathing"]


@pytest.mark.parametrize(
    ("question", "by_llm", "title"),
    [
        ("comment je penche sa tete", 1, "Ouvrir les voies aériennes"),
        ("a quel rythme", 1, "Réanimation cardio-pulmonaire"),
        ("je peux pas faire le bouche a bouche", 1, "Réanimation cardio-pulmonaire"),
        ("quand est ce que je m'arrete", None, "Réanimation cardio-pulmonaire"),
        ("comment je fais", 1, "Faire les compressions"),  # no clue: the LLM decides
    ],
)
def test_the_words_of_the_question_correct_the_llm(question, by_llm, title):
    assert chosen("cardiac_arrest/cpr", question, by_llm)[0] == title


def test_an_uncovered_question_stays_uncovered():
    other = [Intent.ASK_OTHER.value]
    for step, question in [
        ("external_bleeding/compress", "je peux lui donner a boire"),
        ("burn/cool", "je lui donne de l'eau ?"),
        ("burn/simple", "je mets du dentifrice ?"),
        ("cardiac_arrest/cpr", "c'est quoi votre nom"),
    ]:
        assert chosen(step, question, None, other) is None, question


def test_what_to_do_without_mouth_to_mouth():
    topic = texts("cardiac_arrest/cpr")[0]
    lines = lines_for("je peux pas faire le bouche a bouche", topic, topic, (), HOW, None)
    assert [line.text.startswith("Si vous ne pouvez pas") for line in lines] == [True]


@pytest.mark.parametrize("lang", list(ResponseLanguage))
def test_a_missing_object_is_not_answered_by_how_to_use_it(lang):
    missing = [Intent.MISSING_RESOURCE.value]

    def answers(step, question, index):
        shown = topics_for(get_library(), "external_bleeding", step, lang)[index]
        return lines_for(question, shown, texts(f"external_bleeding/{step}")[index], (), missing, None)

    assert answers("tourniquet", "j'ai pas de garrot", 0) == ()
    assert answers("tourniquet", "j'ai pas de garrot", 1) == ()
    assert len(answers("compress", "j'ai pas de gants", 0)) == 1
    assert len(answers("compress", "ليس عندي ضمادة", 1)) == 1


def test_a_gesture_is_always_whole_and_an_age_never_alone():
    recovery = next(t for t in texts("unconsciousness/recovery_position") if t.title == "Tourner la personne")
    assert answer_lines(recovery, [3], None) == recovery.lines
    cpr = texts("cardiac_arrest/cpr")[0]
    adult = next(i for i, line in enumerate(cpr.lines) if line.ages == {"adult"})
    ages = {a for line in answer_lines(cpr, [adult], None) for a in line.ages}
    assert ages == {"adult", "child", "infant"}


def passage(text):
    return Passage("psc-rtn-2026", "PSC", "02PR01", "Hémorragies", "external_bleeding", 1, 1, 0.9, text)


def test_side_passages_lose_what_a_bystander_must_not_read():
    kept = "Une hémorragie est une perte de sang qui provient d'une plaie1."
    found = side_topics(
        [
            passage(
                "En-tête de page\n"
                f"• {kept}\n"
                "• Poser un garrot en amont de la plaie du membre.\n"
                "• Débuter les compressions thoraciques sur la poitrine.\n"
                "• Appeler immédiatement le 112 ou le 15 pour alerter.\n"
                "• Administrer un médicament contre la douleur à la victime.\n"
                "• Le risque est la mort de la victime en quelques minutes."
            )
        ],
        texts("burn/cool"),
    )
    assert [line.text for t in found for line in t.lines] == [kept.replace("1", "")]


def test_who_is_hurt():
    for text in ("je me suis coupé le doigt", "I burned my left hand", "حرقت يدي"):
        assert who_is_hurt(text) == SELF, text
    for text in ("il s'est coupé", "I burned my son's hand", "تحرقت", "elle saigne"):
        assert who_is_hurt(text) != SELF, text
