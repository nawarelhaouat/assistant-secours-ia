"""Whole conversations with panic, questions, missing equipment, corrections and sudden changes.

The LLM is a stand-in: each turn says what it would report, so these tests check
the rules. ``scripts/evaluate_understanding.py`` measures the real model.
"""

import json

import pytest

from app.core.exceptions import InferenceUnavailableError
from tests.conftest import finding, model_output
from tests.integration.test_guidance_api import (
    BLEEDING,
    BLEEDING_TEXT,
    BURN,
    BURN_TEXT,
    FAINTED,
    FAINTED_TEXT,
    Chat,
)

NOTHING = model_output()
ARREST_TEXT = "Mon père ne répond plus et ne respire pas"
ARREST = model_output(
    emergency_type="cardiac_arrest",
    consciousness=finding("unconscious", "ne répond plus"),
    breathing=finding("absent", "ne respire pas"),
)
CHOKING_TEXT = "Mon fils s'étouffe, il ne peut plus parler, il est conscient"
CHOKING = model_output(
    emergency_type="choking",
    consciousness=finding("conscious", "il est conscient"),
    reported_signs=[{"sign": "unable_to_speak_or_cough", "evidence": "ne peut plus parler"}],
)


@pytest.fixture
def chat(make_client) -> Chat:
    return Chat(make_client(NOTHING))


def tell(chat, text, *, intents=(), facts=(), answers=None, **output):
    """A typed message, and what the LLM reports about it."""
    fake = chat.client.fake
    fake.intents = [(i, text) for i in intents]
    fake.facts = [(name, value, text) for name, value in facts]
    fake.answers = answers or {}
    return chat.say(text, model_output(**output))


STRANGER = "Quelqu'un ne répond plus et ne respire pas"  # of unknown age


def start_cpr_alert(chat, text=ARREST_TEXT):
    chat.say(text, ARREST)
    chat.answer("no")  # alone
    assert chat.step == "cardiac_arrest/alert_alone"


def test_panic_insults_and_questions_never_move_the_guidance(chat):
    start_cpr_alert(chat)
    for text, intents, notice in [
        ("mais non je vais avoir un DAE d ou tes con ?", ["distress"], "reassure"),
        ("jsp quoi faire je stress", ["ask_next", "distress"], "reassure"),
        ("comment faire la massage cardiaque dont tu parles", ["ask_how"], "answer"),
        ("je comprends rien", ["confused"], "how"),
        ("il va mourir ???", ["ask_other"], "no_answer"),
        ("je fais quoi alors ?", ["ask_next"], "now"),
    ]:
        # Even a model that wrongly reads "done" does not make the step advance.
        body = tell(chat, text, intents=intents, answers={"done": ("done", text)})
        assert (chat.step, body["notice"]) == ("cardiac_arrest/alert_alone", notice), text
        assert body["step"]["instructions"], "the step stays readable"
    body = tell(chat, "voilà c'est fait", intents=["action_done"])
    assert chat.step == "cardiac_arrest/cpr"


def test_the_llm_alone_says_done_only_with_a_matching_intent(chat):
    start_cpr_alert(chat)
    text = "le 15 est au bout du fil"
    tell(chat, text, intents=["answer"], answers={"done": ("done", text)})
    assert chat.step == "cardiac_arrest/alert_alone"
    tell(chat, text, intents=["action_done"], answers={"done": ("done", text)})
    assert chat.step == "cardiac_arrest/cpr"


def test_in_darija_the_llm_alone_never_says_done(chat):
    """Seen with the local model: "I am terrified" was read as "done"."""
    start_cpr_alert(chat)
    text = "راني مخلوع بزاف"
    body = tell(chat, text, intents=["action_done"], answers={"done": ("done", text)})
    assert (chat.step, body["notice"]) == ("cardiac_arrest/alert_alone", "reassure")
    tell(chat, "درتها")
    assert chat.step == "cardiac_arrest/cpr"


def test_no_phone_no_defibrillator_then_someone_arrives(chat):
    start_cpr_alert(chat)
    body = tell(chat, "j'ai pas de téléphone", intents=["missing_resource"])
    assert (chat.step, body["notice"]) == ("cardiac_arrest/alert_alone", "no_phone")
    assert body["facts"]["phone"] == {"value": "unavailable", "status": "reported"}
    body = tell(chat, "y a pas de défibrillateur ici", intents=["missing_resource"])
    assert body["notice"] == "no_defibrillator"
    body = tell(chat, "ma voisine vient d'arriver", intents=["change"])
    assert (chat.step, body["notice"]) == ("cardiac_arrest/alert_with_helper", "fact_noted")
    assert body["facts"]["phone"]["value"] == "unavailable"  # still remembered


def test_a_missing_object_gets_the_validated_alternative_or_an_honest_reply(chat):
    chat.say(BLEEDING_TEXT, BLEEDING)
    chat.answer("wound")
    body = tell(chat, "j'ai pas de compresses", intents=["missing_resource"])
    assert (chat.step, body["notice"]) == ("external_bleeding/compress", "answer")
    assert "mouchoir, torchon, vêtement" in body["reply"]["lines"][0]
    body = tell(chat, "j'ai pas de brancard", intents=["missing_resource"])
    assert (body["notice"], body["reply"]) == ("no_answer", None)


def test_the_victim_turns_out_to_be_a_baby(chat):
    chat.say(CHOKING_TEXT, CHOKING)
    chat.answer("child")
    chat.answer("no")
    assert chat.step == "choking/abdominal_compressions"
    body = tell(chat, "c'est un bébé de 8 mois en fait", intents=["correction"])
    assert (chat.step, body["notice"]) == ("choking/infant_compressions", "fact_noted")
    chat.answer("no")
    chat.answer("no")
    assert chat.step == "choking/infant_compressions"  # not asked again


def test_a_corrected_baby_is_no_longer_a_baby(chat):
    chat.say(CHOKING_TEXT.replace("fils", "bébé"), CHOKING)
    chat.answer("no")
    assert chat.step == "choking/infant_compressions"
    body = tell(chat, "non pardon il a 40 ans", intents=["correction"])
    assert chat.step == "choking/choose_compressions"  # an adult may be obese: asked
    assert body["prompt"]["question"]


def test_my_son_is_only_an_assumption(chat):
    body = chat.say(CHOKING_TEXT, CHOKING)
    assert body["facts"]["age_group"] == {"value": "child", "status": "assumed"}
    assert chat.step == "choking/age"


def test_what_the_user_said_about_help_is_not_asked_again(chat):
    chat.say("Mon père ne répond plus, je suis seul", FAINTED)
    chat.answer("no")  # not breathing normally
    assert chat.step == "cardiac_arrest/alert_alone"


def test_services_already_called_are_not_called_again(chat):
    body = chat.say(BLEEDING_TEXT + " J'ai déjà appelé le 15.", BLEEDING)
    assert body["notice"] == "started_called"
    assert body["facts"]["emergency_call"]["value"] == "called"


def test_done_with_a_sudden_change_follows_the_change(chat):
    """Seen with the local model: it read "done" and missed the second half."""
    chat.say(BLEEDING_TEXT, BLEEDING)
    chat.answer("wound")
    chat.answer("no_limb")
    text = "c'est fait mais il est tout pale et il repond plus"
    body = tell(chat, text, intents=["action_done"], answers={"done": ("done", "c'est fait")})
    assert body["observations"]["consciousness"] == "unconscious"
    assert chat.step == "unconsciousness/check_breathing"


@pytest.mark.parametrize(
    "text",
    ["je crois qu'il respire un peu", "il respire normalement ?", "peut etre qu'il respire normalement"],
)
def test_a_doubt_never_stops_cpr(chat, text):
    start_cpr_alert(chat)
    chat.answer("done")
    body = tell(chat, text, intents=["change"], breathing=finding("normal", text))
    assert chat.step == "cardiac_arrest/cpr"
    assert body["observations"]["breathing"] == "absent"
    assert body["notice"] == "unsure"


def test_a_clear_recovery_stops_cpr(chat):
    start_cpr_alert(chat)
    chat.answer("done")
    text = "il respire normalement maintenant"
    tell(chat, text, intents=["change"], breathing=finding("normal", text))
    assert chat.step == "unconsciousness/check_breathing"


def test_contradiction_the_last_clear_statement_wins(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    chat.answer("yes")
    assert chat.step == "unconsciousness/cause"
    tell(chat, "non en fait il ne respire plus", intents=["correction"])
    assert chat.step == "cardiac_arrest/helper"


def test_darija_vital_signs_do_not_depend_on_the_llm(chat):
    chat.say("khouya ma kayjawbch", model_output(consciousness=finding("unconscious", "ma kayjawbch")))
    tell(chat, "la makaytnffsch")
    assert chat.step == "cardiac_arrest/helper"


@pytest.mark.parametrize(
    "text", ["J'ai besoin d'aide pour ma mère.", "help my friend please", "عاونوني على امي"]
)
def test_a_vague_call_for_help_is_never_out_of_scope(chat, text):
    body = chat.say(text, model_output(emergency_type="out_of_scope"))
    assert body["phase"] == "clarification"
    assert body["prompt"]["question"]


def test_unrelated_requests_are_still_refused(chat):
    body = chat.say("Quel est le meilleur restaurant ?", model_output(emergency_type="out_of_scope"))
    assert body["notice"] == "stopped_unsupported"


def test_fear_while_a_question_is_asked(chat):
    chat.say("J'ai besoin d'aide pour ma mère.", NOTHING)
    body = chat.say("j'ai peur", NOTHING)
    assert (body["phase"], body["notice"]) == ("clarification", "reassure")
    assert body["prompt"]["question"]


def test_without_the_llm_a_vital_change_is_still_followed(chat):
    chat.say(BURN_TEXT, BURN)
    chat.answer("heat")
    chat.client.fake.error = InferenceUnavailableError("quota")
    body = chat.say("c'est fait, et je suis seul")
    assert (chat.step, body["notice"]) == ("burn/cool", "analysis_failed")
    assert body["facts"]["helper"]["value"] == "unavailable"
    chat.say("elle répond plus")
    assert chat.step == "unconsciousness/check_breathing"


def test_the_model_sees_both_sides_of_the_conversation(chat):
    start_cpr_alert(chat)
    tell(chat, "j'ai peur", intents=["distress"])
    tell(chat, "et là je fais quoi", intents=["ask_next"])
    prompt = chat.client.fake.calls[-1][-1].content
    assert f"user: {ARREST_TEXT}" in prompt
    assert "user answered helper_present: no" in prompt
    assert "assistant showed: Call alone, without delaying CPR" in prompt
    assert "user: j'ai peur" in prompt


def test_one_llm_call_per_typed_message(chat):
    start_cpr_alert(chat)
    used = chat.llm_calls
    tell(chat, "et là je fais quoi", intents=["ask_next"])
    assert chat.llm_calls == used + 1


def test_invented_quotes_are_ignored(chat):
    start_cpr_alert(chat)
    fake = chat.client.fake
    fake.intents, fake.facts = [("action_done", "c'est fini")], [("helper", "available", "ma soeur est là")]
    fake.answers = {"done": ("done", "c'est fini")}
    body = chat.say("hmm", model_output(breathing=finding("normal", "il respire bien")))
    assert (chat.step, body["notice"]) == ("cardiac_arrest/alert_alone", "keep_going")
    assert body["facts"]["helper"]["value"] == "unavailable"


def test_nothing_from_the_model_is_shown(chat):
    start_cpr_alert(chat)
    fake = chat.client.fake
    fake.content = json.dumps(model_output() | {"advice": "donnez-lui de l'eau"})
    body = chat.say("je fais quoi")
    assert "eau" not in json.dumps(body, ensure_ascii=False).split('"step"')[0]
    assert body["fallback_reason"] == "invalid_model_output"
    assert chat.step == "cardiac_arrest/alert_alone"
