"""The age is asked before the first gesture, and only the lines for that age are shown."""

import pytest

from app.domain.protocols.knowledge import for_age
from app.nlp.facts import facts_in
from tests.conftest import model_output
from tests.integration.test_conversations import ARREST, STRANGER, start_cpr_alert, tell
from tests.integration.test_replies import open_chat

TOY = "Mon fils a avalé un petit jouet et maintenant n'arrive plus a réspirer aide moi je fais quoi"
ADULT_LABELS = {"fr": "Adulte", "en": "Adult", "ar": "البالغ", "darija": "الكبير"}


@pytest.fixture
def chat(settings):
    return open_chat(settings)


def choke(chat, text=TOY, **options):
    signs = [{"sign": "unable_to_speak_or_cough", "evidence": "n'arrive plus a réspirer"}]
    output = model_output(emergency_type="choking", reported_signs=signs)
    return chat.say(text, output, **options)


def shown(chat):
    step = chat.body["step"]
    return step["instructions"] + [line for t in step["techniques"] for line in t["instructions"]]


def test_the_conversation_that_failed(chat):
    choke(chat, response_language="fr")
    chat.answer("yes")  # awake
    asked = []
    while chat.step != "choking/age":
        asked.append(chat.step)
        assert len(asked) < 3, asked
        chat.answer("no")
    assert chat.body["prompt"]["question"] == "C'est un bébé, un enfant ou un adulte ?"
    chat.answer("infant")
    assert chat.step == "choking/back_slaps"
    text = " ".join(shown(chat))
    assert "avant-bras" in text
    assert not any(word in text for word in ("Adulte", "Petit enfant", "Bébé :", "cuisse", "debout"))
    chat.answer("no")
    assert chat.step == "choking/infant_compressions"  # not asked again who is choking


def test_the_opening_sentence_is_said_once(chat):
    leads = [choke(chat, response_language="fr").get("lead")]
    for answer in ("yes", "infant", "no"):
        if answer in {c["id"] for c in chat.body["prompt"]["choices"]}:
            leads.append(chat.answer(answer).get("lead"))
    said = [lead for lead in leads if lead]
    assert len(said) == len(set(said))


@pytest.mark.parametrize(
    ("age", "kept", "left_out"),
    [
        ("infant", "avant-bras", ("cuisse", "debout")),
        ("child", "cuisse", ("avant-bras", "Adulte")),
        ("adult", "debout", ("avant-bras", "cuisse")),
    ],
)
def test_only_the_gesture_for_that_age(chat, age, kept, left_out):
    choke(chat, response_language="fr")
    chat.answer("yes")
    assert chat.step == "choking/age"
    chat.answer(age)
    text = " ".join(shown(chat))
    assert kept in text
    assert not any(word in text for word in left_out)


def test_the_source_stays_complete(chat):
    choke(chat, response_language="fr")
    chat.answer("yes")
    chat.answer("infant")
    quotes = " ".join(line for quote in chat.body["step"]["quotes"] for line in quote["lines"]).lower()
    assert "adulte" in quotes
    assert "avant-bras" in quotes


@pytest.mark.parametrize("text", ["Mon père s'étouffe, n'arrive plus a réspirer"])
def test_an_obvious_adult_is_not_asked(chat, text):
    choke(chat, text, response_language="fr")
    chat.answer("yes")
    assert chat.step == "choking/back_slaps"
    assert "avant-bras" not in " ".join(shown(chat))


def test_a_typed_age_answers_the_question(chat):
    choke(chat, response_language="fr")
    chat.answer("yes")
    tell(chat, "il a 3 ans", facts=[("age_group", "child")], intents=["answer"])
    assert chat.step == "choking/back_slaps"
    assert "cuisse" in " ".join(shown(chat))


def test_a_child_does_not_get_the_question_about_the_belly(chat):
    choke(chat, response_language="fr")
    chat.answer("yes")
    chat.answer("child")
    chat.answer("no")
    assert chat.step == "choking/abdominal_compressions"


def test_an_adult_is_asked_about_the_belly_and_never_offered_baby(chat):
    choke(chat, response_language="fr")
    chat.answer("yes")
    chat.answer("adult")
    chat.answer("no")
    assert chat.step == "choking/choose_compressions"
    assert [c["id"] for c in chat.body["prompt"]["choices"]] == ["adult_or_child", "cannot_encircle"]
    chat.say("non", model_output())
    assert chat.step == "choking/chest_compressions"


def test_the_call_never_waits_for_the_age(chat):
    start_cpr_alert(chat, STRANGER)
    assert "141" in " ".join(chat.body["step"]["instructions"])
    chat.answer("done")
    assert chat.step == "cardiac_arrest/age"
    chat.answer("infant")
    assert chat.step == "cardiac_arrest/cpr"


@pytest.mark.parametrize("lang", ["fr", "en", "ar", "darija"])
def test_cpr_for_a_baby_only_in_every_language(chat, lang):
    chat.say(STRANGER, ARREST, response_language=lang)
    chat.answer("no")
    chat.answer("done")
    chat.answer("infant")
    assert chat.step == "cardiac_arrest/cpr"
    assert not any(line.startswith(ADULT_LABELS[lang]) for line in shown(chat))
    assert any(t["open"] for t in chat.body["step"]["techniques"])


def test_every_line_is_kept_while_the_age_is_unknown():
    lines = ["Appelez le 141.", "Adulte ou enfant : basculez la tête.", "Bébé : gardez la tête droite."]
    assert for_age(lines, None) == (lines, False)
    assert for_age(lines, "infant") == (["Appelez le 141.", "Gardez la tête droite."], True)
    assert for_age(lines, "adult") == (["Appelez le 141.", "Basculez la tête."], True)


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("il a 8 mois", "avant-bras"),
        ("un bébé", "avant-bras"),
        ("il a 1 an", "cuisse"),
        ("3 ans", "cuisse"),
        ("un enfant", "cuisse"),
        ("il a 40 ans", "debout"),
        ("he is 7 years old", "cuisse"),
        ("رضيع", "avant-bras"),
        ("دري", "cuisse"),
    ],
)
def test_typed_answers_without_the_llm(chat, typed, kept):
    choke(chat, response_language="fr")
    chat.answer("yes")
    chat.say(typed, model_output(), response_language="fr")
    assert chat.step == "choking/back_slaps"
    assert kept in " ".join(shown(chat))


def test_an_adult_who_arrives_is_not_the_answer(chat):
    choke(chat, response_language="fr")
    chat.answer("yes")
    for text in ("ma mère arrive", "ma femme est avec moi"):
        chat.say(text, model_output())
        assert chat.step == "choking/age", text


@pytest.mark.parametrize(
    ("text", "age"),
    [
        ("Mon père s'étouffe", "adult"),
        ("My dad collapsed and isn't breathing", "adult"),
        ("زوجي يختنق", "adult"),
        ("Mon fils de 25 ans s'étouffe", "adult"),
        ("Ma mère panique, mon fils s'étouffe", "child"),  # only assumed: still asked
        ("Ma femme dit que le petit s'étouffe", None),
        ("My mum is here. The little one is choking", None),
        ("امي كتبكي، خويا الصغير مخنوق", None),
        ("J'ai 30 ans et mon fils s'étouffe", None),
        ("Je suis avec ma mère, quelqu'un s'étouffe", None),
        ("Mon frère s'étouffe", None),
    ],
)
def test_an_adult_is_only_assumed_when_they_are_the_hurt_person(text, age):
    found = facts_in(text).get("age_group")
    assert (found and found["value"]) == age


def test_the_age_comes_first_whatever_the_model_understood(chat):
    """The local model does not always report that the person can no longer breathe."""
    chat.say(TOY, model_output(emergency_type="choking"), response_language="fr")
    chat.answer("yes")
    assert chat.step == "choking/age"
    chat.answer("infant")
    assert chat.step == "choking/assess_cough"
    chat.answer("no")
    assert chat.step == "choking/back_slaps"
    assert "avant-bras" in " ".join(shown(chat))
