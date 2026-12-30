"""The user is the hurt person: every text and button must be about them."""

import re

import pytest

from app.core.exceptions import InferenceTimeoutError
from tests.conftest import finding, model_output
from tests.integration.test_guidance_api import Chat

CUT_TEXT = "Aide moi je me suis fait coupé et j'arrive pas a arrêter mon saignement !"
CUT = model_output(emergency_type="external_bleeding", external_bleeding=finding("present", "saignement"))
VAGUE_TEXT = "aidez moi ça saigne beaucoup"
VAGUE = model_output(emergency_type="external_bleeding", external_bleeding=finding("present", "saigne"))
NOTHING = model_output()
SOMEONE_ELSE = re.compile(r"\b(la personne|la victime|elle|parlez-lui)\b", re.IGNORECASE)


@pytest.fixture
def chat(make_client) -> Chat:
    return Chat(make_client(CUT))


def shown(body) -> str:
    """Everything on screen, quotes and full sheet excepted."""
    step, prompt, reply = body["step"] or {}, body["prompt"] or {}, body["reply"] or {}
    return " | ".join(
        [
            body["lead"] or "",
            body["user_message"],
            *step.get("instructions", []),
            *(line for t in step.get("techniques", []) for line in t["instructions"]),
            prompt.get("question") or "",
            *(c["label"] for c in prompt.get("choices", [])),
            *(e["label"] for e in body["events"]),
            *reply.get("lines", []),
        ]
    )


def test_the_conversation_that_failed(chat):
    """Screenshot of 30 December: "it's me!" was said three times and never heard."""
    body = chat.say(CUT_TEXT, CUT)
    assert chat.step == "external_bleeding/compress"  # neither "does the person respond?" nor "where?"
    assert not SOMEONE_ELSE.search(shown(body)), shown(body)
    for choice, step in (("yes", "pressure_dressing"), ("done", "watch")):
        body = chat.answer(choice)
        assert chat.step == f"external_bleeding/{step}"
        assert not SOMEONE_ELSE.search(shown(body)), shown(body)
    assert [e["id"] for e in body["events"]] == ["bleeding_again", "feels_worse", "help_arrived"]

    chat.client.fake.talk = "C'est normal d'avoir peur dans un moment pareil. Je ne vous lâche pas."
    body = chat.say("jsp je stresse j'ai peur que je vais mourir", NOTHING)
    assert body["lead"] == chat.client.fake.talk
    assert body["step"]["show"] is False  # not recited again
    assert not SOMEONE_ELSE.search(shown(body)), shown(body)


@pytest.mark.parametrize("text", ["ET BEIN C MOII LA PERSONNE", "Oui c'est moi pas une autre personne!!!"])
def test_it_is_me_answers_the_question_about_the_person(chat, text):
    body = chat.say(VAGUE_TEXT, VAGUE)
    assert body["prompt"]["id"] == "clarification:consciousness"
    body = chat.say(text, VAGUE)
    assert body["phase"] == "guidance"
    assert body["lead"].startswith("Pardon, j'avais mal compris")
    assert not SOMEONE_ELSE.search(shown(body)), shown(body)


def test_it_is_me_said_again_is_acknowledged(chat):
    chat.say(CUT_TEXT, CUT)
    body = chat.say("ET BEIN C MOII LA PERSONNE", NOTHING)
    assert body["lead"].startswith("Oui, c'est bien vous")
    assert chat.client.fake.talk_calls == []


def test_it_is_me_is_also_a_button(chat):
    body = chat.say(VAGUE_TEXT, VAGUE)
    calls = chat.llm_calls
    assert "self" in [c["id"] for c in body["prompt"]["choices"]]
    body = chat.answer("self")
    assert (body["phase"], chat.llm_calls) == ("guidance", calls)
    assert body["facts"]["victim"]["value"] == "self"
    assert body["observations"]["consciousness"] == "conscious"


def test_it_is_me_said_during_the_guidance(chat):
    chat.say("ma mère saigne beaucoup du bras, elle me parle", VAGUE)
    step = chat.step
    assert "la personne" in shown(chat.body).lower()
    body = chat.say("non c'est moi qui suis blessée", NOTHING)
    assert (chat.step, body["step"]["show"]) == (step, True)
    assert not SOMEONE_ELSE.search(shown(body)), shown(body)


def test_a_correction_asks_again_whether_the_other_person_responds(chat):
    chat.say(CUT_TEXT, CUT)
    body = chat.say("non c'est pas moi, c'est ma mère", NOTHING)
    assert body["prompt"]["id"].startswith("recheck:consciousness")
    assert "personne" in body["prompt"]["question"]


@pytest.mark.parametrize("text", ["je me sens partir", "je vais m'évanouir", "je tombe dans les pommes"])
def test_a_user_who_feels_faint_is_not_treated_as_unconscious(chat, text):
    chat.say(CUT_TEXT, CUT)
    body = chat.say(text, model_output(consciousness=finding("unconscious", text)))
    assert (chat.step, body["notice"]) == ("external_bleeding/compress", "worsened")


def test_somebody_else_may_take_the_phone(chat):
    chat.say(CUT_TEXT, CUT)
    chat.say("elle ne répond plus", model_output(consciousness=finding("unconscious", "ne répond plus")))
    assert chat.step.startswith("unconsciousness/")
    assert "vous vous sentez" not in shown(chat.body)


def test_it_is_me_never_interrupts_cpr(chat):
    arrest = model_output(
        emergency_type="cardiac_arrest",
        consciousness=finding("unconscious", "ne répond plus"),
        breathing=finding("absent", "ne respire pas"),
    )
    chat.say("Mon père ne répond plus et ne respire pas", arrest)
    before = chat.step
    body = chat.say("c'est moi", NOTHING)
    assert chat.step == before
    assert body["facts"]["victim"]["value"] == "other"


def test_buttons_of_an_injured_user(chat):
    chat.say(CUT_TEXT, CUT)
    chat.answer("yes")
    body = chat.post(event="bleeding_again")
    assert chat.step == "external_bleeding/keep_pressing"
    assert "saigne de nouveau" in body["lead"]
    body = chat.post(event="feels_worse")
    assert (chat.step, body["notice"]) == ("external_bleeding/keep_pressing", "worsened")
    assert chat.llm_calls == 1


@pytest.mark.parametrize("answer", ["Vous allez bien, ne vous inquiétez pas.", None])
def test_without_acceptable_words_the_message_of_the_team_is_shown(chat, answer):
    chat.say(CUT_TEXT, CUT)
    chat.client.fake.talk = answer
    body = chat.say("j'ai trop peur", NOTHING)
    assert (body["lead"], body["notice"]) == (None, "reassure")


def test_a_question_is_not_commented_by_the_small_model(chat):
    chat.say(CUT_TEXT, CUT)
    chat.client.fake.talk = "Oui, dormez."
    body = chat.say("je peux dormir ?", NOTHING)
    assert (body["lead"], body["notice"]) == (None, "no_answer")
    assert chat.client.fake.talk_calls == []


def test_hello_and_thanks_are_answered_at_once(chat):
    body = chat.say("bonjour")
    assert (body["notice"], chat.llm_calls) == ("hello", 0)
    chat.say(CUT_TEXT, CUT)
    body = chat.say("ok merci")
    assert (body["notice"], body["step"]["show"], chat.llm_calls) == ("thanks", False, 1)


def test_the_first_words_follow_the_language_of_the_interface(make_client):
    """A tap has no text of its own: a French chat once got an Arabic sentence."""
    chat = Chat(make_client(VAGUE))
    wrong = {**VAGUE, "language": "ar"}
    body = chat.say("ma mère s'est coupée, elle saigne", wrong, response_language="fr")
    assert body["lead"] == "Je suis avec vous, on va s'en occuper ensemble."
    chat.answer("yes", response_language="fr")
    chat.say("non en fait c'est moi", NOTHING, response_language="en")
    assert chat.body["lead"].startswith("Sorry")
    for turn in ({"event": "bleeding_again"}, {"event": "feels_worse"}):
        body = chat.post(**turn, response_language="fr")
        assert not re.search(r"[؀-ۿ]", shown(body))


@pytest.mark.parametrize(
    ("text", "read"),
    [
        ("je suis tout seul chez moi", "missing_resource"),
        ("mes parents sont en voyage", "missing_resource"),
        ("my parents are travelling", "missing_resource"),
        ("والداي في سفر", "missing_resource"),
        ("ça fait vraiment mal", "ask_next"),
        ("this really hurts", "ask_next"),
        ("mon anniversaire est gâché", "ask_other"),
    ],
)
def test_a_statement_is_not_answered_like_a_question(chat, text, read):
    chat.say(CUT_TEXT, CUT)
    chat.client.fake.talk = None
    chat.client.fake.intents = [(read, text)]
    body = chat.say(text, NOTHING)
    assert body["notice"] in {"fact_noted", "not_understood", "noted"}
    assert body["step"]["show"] is False


@pytest.mark.parametrize(
    "text",
    ["j'ai rien pour faire un pansement", "je trouve aucun tissu", "I don't have any cloth", "ما عندي والو"],
)
def test_a_missing_object_is_still_understood(chat, text):
    chat.say(CUT_TEXT, CUT)
    chat.client.fake.intents = [("missing_resource", text)]
    body = chat.say(text, NOTHING)
    assert body["notice"] in {"no_answer", "answer"}


def test_not_knowing_what_to_do_is_no_doubt_about_the_victim(chat):
    chat.say("ma mère saigne beaucoup du bras, elle me parle", VAGUE)
    chat.answer("wound") if chat.step.endswith("/site") else None
    body = chat.say("elle pleure et je sais pas quoi faire", NOTHING)
    assert body["notice"] != "unsure"


def test_how_do_i_know_if_it_bleeds_again(chat):
    chat.say(CUT_TEXT, CUT)
    chat.answer("yes")
    chat.answer("done")
    text = "comment je sais si ça ressaigne ?"
    chat.client.fake.intents, chat.client.fake.topic = [("ask_other", text)], ("A", [1, 2])
    body = chat.say(text, NOTHING)
    assert body["reply"]["lines"] == ["Regardez régulièrement si le saignement reste arrêté."]


@pytest.mark.parametrize(
    "text", ["i feel dizzy", "j'ai la tête qui tourne", "je vois flou", "j'ai trop froid", "راني دايخ"]
)
@pytest.mark.parametrize("llm_works", [True, False])
def test_feeling_faint_means_call_again_not_comfort(chat, text, llm_works):
    chat.say(CUT_TEXT, CUT)
    chat.client.fake.talk = "Je reste avec vous."
    if not llm_works:
        chat.client.fake.error = InferenceTimeoutError("slow")
    body = chat.say(text, NOTHING)
    assert (body["lead"], body["notice"]) == (None, "worsened")


@pytest.mark.parametrize("intent", ["distress", "ask_other"])
def test_toothpaste_on_a_burn(chat, intent):
    burned = model_output(emergency_type="burn")
    chat.say("je me suis brûlé la main avec de l'huile", burned)
    text = "je mets du dentifrice ?"
    chat.client.fake.intents = [(intent, text)]
    body = chat.say(text, NOTHING)
    assert body["reply"]["lines"] == ["Ne mettez aucun produit dessus sans avis médical."]


def test_a_question_without_an_answer_is_told_so(chat):
    chat.say(CUT_TEXT, CUT)
    text = "je peux fumer ?"
    chat.client.fake.intents = [("distress", text)]
    assert chat.say(text, NOTHING)["notice"] == "no_answer"


@pytest.mark.parametrize("category", ["external_bleeding", "undetermined"])
def test_nobody_is_asked_whether_they_bleed_after_saying_so(chat, category):
    """Seen in the real app: the model found the bleeding but misquoted the words."""
    body = chat.say(
        CUT_TEXT,
        model_output(emergency_type=category, external_bleeding=finding("present", "je saigne sans arrêt")),
    )
    assert (body["phase"], chat.step) == ("guidance", "external_bleeding/compress")
