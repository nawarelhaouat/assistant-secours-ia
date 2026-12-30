"""Typed answers and information already given, with a scripted LLM."""

import pytest

from app.core.exceptions import InferenceTimeoutError
from tests.conftest import finding, model_output
from tests.integration.test_guidance_api import BLEEDING, BURN, BURN_TEXT, FAINTED, FAINTED_TEXT, Chat

ARM = model_output(
    emergency_type="external_bleeding",
    consciousness=finding("conscious", "he is conscious"),
    external_bleeding=finding("present", "bleeding"),
)
NOTHING = model_output()


@pytest.fixture
def chat(make_client) -> Chat:
    return Chat(make_client(NOTHING))


def reads(chat, **answers) -> None:
    """What the LLM finds when it looks for the answer to a question."""
    chat.client.fake.answers = answers


# ---------------------------------------------------------- the conversation reported by a user


def test_what_was_already_said_is_not_asked(chat):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM, response_language="en")
    assert chat.step == "external_bleeding/compress"


def test_repeating_it_is_an_answer(chat):
    chat.say("My friend is bleeding a lot, he is conscious", ARM, response_language="en")
    assert chat.step == "external_bleeding/site"
    chat.say("I already told you that he is bleeding from hir arm", ARM, response_language="en")
    assert chat.step == "external_bleeding/compress"


def test_then_still_bleeding_goes_to_the_tourniquet(chat):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    chat.say("it won't stop", ARM)
    assert chat.step == "external_bleeding/tourniquet"


# ---------------------------------------------------------- information given earlier


def test_two_answers_in_the_first_message(chat):
    text = "Ma fille s'est brûlé la main avec de l'eau bouillante, elle est consciente"
    output = model_output(emergency_type="burn", consciousness=finding("conscious", "elle est consciente"))
    chat.say(text, output)
    assert chat.step == "burn/cool"
    chat.answer("done")
    assert chat.step == "burn/severe"


def test_a_hurt_person_who_talks_responds(chat):
    chat.say("Ma fille s'est brûlée avec du thé, elle pleure", model_output(emergency_type="burn"))
    assert chat.step == "burn/cool"


def test_someone_crying_says_nothing_of_an_unknown_situation(chat):
    chat.say("Mon père est par terre, ma mère pleure", NOTHING)
    assert chat.body["prompt"]["id"] == "clarification:consciousness"


def test_a_burn_is_never_presumed_mild(chat):
    chat.say("Elle est consciente, elle s'est brûlée avec du thé, sans cloques au visage", BURN)
    assert chat.step == "burn/cool"
    chat.answer("done")
    assert chat.step == "burn/severity"


def test_the_llm_never_guesses_an_answer_before_the_question(chat):
    reads(chat, burn_cause=("heat", "brûlée"), bleeding_site=("wound", "brûlée"))
    chat.say(BURN_TEXT, BURN)
    assert chat.step == "burn/cause"


def test_the_llm_reads_the_answers_that_keywords_do_not_know(chat):
    chat.say(BURN_TEXT, BURN)
    reads(chat, burn_cause=("electricity", "la prise"))
    chat.say("elle a pris le gratin sur elle", NOTHING)  # the quoted words are not in the message
    assert chat.step == "burn/cause"
    reads(chat, burn_cause=("heat", "le gratin"))
    chat.say("elle a pris le gratin sur elle", NOTHING)
    assert chat.step == "burn/cool"


def test_alone_with_the_victim(chat):
    chat.say("Mon père ne répond plus, je suis tout seul avec lui", FAINTED)
    chat.answer("no")
    assert chat.step == "cardiac_arrest/alert_alone"


def test_a_new_bleeding_is_not_located_by_an_older_message(chat):
    chat.say("Elle est consciente, elle s'est brûlé la main avec de l'huile", BURN)
    chat.post(event="bleeding")
    assert chat.step == "external_bleeding/site"


# ---------------------------------------------------------- typed answers


@pytest.mark.parametrize(
    ("said", "step"),
    [
        ("oui il respire", "unconsciousness/cause"),
        ("yes he does", "unconsciousness/cause"),
        ("non toujours pas", "cardiac_arrest/helper"),
    ],
)
def test_yes_or_no_with_a_few_words(chat, said, step):
    chat.say(FAINTED_TEXT, FAINTED)
    chat.say(said, NOTHING)
    assert chat.step == step


def test_the_observation_wins_over_the_first_word(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    chat.say("oui mais très mal", model_output(breathing=finding("abnormal", "très mal")))
    assert chat.step == "cardiac_arrest/helper"


def test_done_in_words(chat):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    chat.answer("yes")
    assert chat.step == "external_bleeding/pressure_dressing"
    body = chat.say("I'm scared", NOTHING)
    assert (chat.step, body["notice"]) == ("external_bleeding/pressure_dressing", "reassure")
    chat.say("ok I did it, what now?", NOTHING)
    assert chat.step == "external_bleeding/watch"
    assert chat.say("thank you", NOTHING)["notice"] == "thanks"


ARREST_TEXT = "Mon père ne répond plus et ne respire pas"
ARREST = model_output(
    emergency_type="cardiac_arrest",
    consciousness=finding("unconscious", "ne répond plus"),
    breathing=finding("absent", "ne respire pas"),
)


@pytest.mark.parametrize(
    ("said", "notice"),
    [
        ("et maintenant ?", "now"),
        ("je fais quoi alors ?", "now"),
        ("QUELLE ETAPE", "how"),
        ("jsp quoi faire je stress", "reassure"),
        ("ok", "keep_going"),
        ("d'accord", "keep_going"),
        ("شنو ندير دابا", "now"),
    ],
)
def test_a_question_or_an_ok_is_not_a_completed_gesture(chat, said, notice):
    """The report for the emergency services must not say that it was done."""
    chat.say(ARREST_TEXT, ARREST)
    chat.answer("no")
    reads(chat, done=("done", said))  # even if the LLM thinks so
    body = chat.say(said, NOTHING)
    assert (chat.step, body["notice"]) == ("cardiac_arrest/alert_alone", notice)
    report = chat.client.post("/api/guide/report", json={"session_id": body["session_id"]}).json()
    assert [s["done_at"] for s in report["steps"]] == [None] * len(report["steps"])


def test_done_followed_by_a_question_is_done(chat):
    chat.say(ARREST_TEXT, ARREST)
    chat.answer("no")
    chat.say("c'est fait et maintenant ?", NOTHING)
    assert chat.step == "cardiac_arrest/cpr"


def test_reported_conversation_of_the_choking_child(chat):
    sign = [{"sign": "unable_to_speak_or_cough", "evidence": "il ne peut plus parler ni tousser"}]
    text = "Mon fils a avalé quelque chose, il ne peut plus parler ni tousser."
    output = model_output(emergency_type="choking", reported_signs=sign)
    first = chat.say(text, output, response_language="fr")["prompt"]
    assert first["question"] == "La personne est-elle éveillée (yeux ouverts, elle bouge) ?"
    again = chat.say("vite", output, response_language="fr")["prompt"]
    assert again["question"] == "Touchez son épaule : est-ce qu'elle bouge ou vous regarde ?"
    chat.answer("yes")
    assert chat.step == "choking/age"


def test_going_on_to_cpr_is_not_a_change_of_the_person(chat):
    sign = [{"sign": "unable_to_speak_or_cough", "evidence": "il ne peut plus parler"}]
    chat.say(
        "Il s'étouffe, il ne peut plus parler", model_output(emergency_type="choking", reported_signs=sign)
    )
    chat.answer("no")
    assert chat.step == "choking/lost_consciousness"
    body = chat.answer("done")
    assert (chat.step, body["notice"]) == ("cardiac_arrest/helper", "next_step")


def test_typed_answer_to_a_clarification(chat):
    chat.say("Aidez-moi", NOTHING)
    chat.say("mais il me parle", NOTHING)
    assert chat.body["prompt"]["id"] == "clarification:breathing"
    assert chat.body["observations"]["consciousness"] == "conscious"


def test_a_correction_goes_to_the_right_branch(chat):
    chat.say("Il saigne beaucoup de la tête, il est conscient", BLEEDING)
    assert chat.step == "external_bleeding/compress"
    chat.say("non, c'est son nez", NOTHING)
    assert chat.step == "external_bleeding/nosebleed"


@pytest.mark.parametrize("text", ["The ambulance is here", "les secours sont arrivés", "وصل الإسعاف"])
def test_help_has_arrived(chat, text):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    assert chat.say(text, NOTHING)["phase"] == "completed"


@pytest.mark.parametrize("text", ["the ambulance is not here yet", "what do I do until help has arrived?"])
def test_help_has_not_arrived(chat, text):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    assert chat.say(text, NOTHING)["phase"] == "guidance"


# ---------------------------------------------------------- safety, and when nothing is understood


def test_a_worse_situation_comes_before_the_question(chat):
    chat.say("My friend is bleeding a lot, he is conscious", ARM)
    chat.say(
        "it's his arm but now he is not responding",
        model_output(consciousness=finding("unconscious", "he is not responding")),
    )
    assert chat.step == "unconsciousness/check_breathing"


def test_the_llm_alone_never_says_that_the_person_is_fine(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    reads(chat, breathing_normally=("yes", "tout rouge"))
    body = chat.say("il est tout rouge", NOTHING)
    assert (chat.step, body["notice"]) == ("unconsciousness/check_breathing", "not_understood")
    reads(chat, breathing_normally=("no", "bizarre"))
    chat.say("c'est bizarre", NOTHING)
    assert chat.step == "cardiac_arrest/helper"


def test_unable_to_speak_is_not_unresponsive(chat):
    chat.say("Ma mère s'étouffe", model_output(emergency_type="choking"))
    assert chat.body["prompt"]["id"] == "clarification:consciousness"
    reads(chat, consciousness=("no", "elle arrive pas à parler"))
    sign = [{"sign": "unable_to_speak_or_cough", "evidence": "elle arrive pas à parler"}]
    body = chat.say("elle arrive pas à parler", model_output(emergency_type="choking", reported_signs=sign))
    assert (body["notice"], body["observations"]["consciousness"]) == ("noted", "unknown")
    chat.answer("yes")
    assert chat.step == "choking/back_slaps"


def test_a_choking_person_who_cries_is_not_slapped_without_asking(chat):
    sign = [{"sign": "unable_to_speak_or_cough", "evidence": "choking"}]
    chat.say("my baby is choking, she is crying", model_output(emergency_type="choking", reported_signs=sign))
    assert chat.step == "choking/assess_cough"


def test_repeating_something_during_the_clarification_is_acknowledged(chat):
    chat.say("he is bleeding a lot", ARM | {"consciousness": {"value": "unknown", "evidence": None}})
    body = chat.say("I already told you that he is bleeding from hir arm", NOTHING)
    assert (body["notice"], body["prompt"]["id"]) == ("noted", "clarification:consciousness")


def test_the_llm_does_not_guess_who_is_there(chat):
    reads(chat, helper_present=("no", "ne respire pas"))
    chat.say(
        "Mon père ne répond plus et ne respire pas",
        model_output(
            emergency_type="cardiac_arrest",
            consciousness=finding("unconscious", "ne répond plus"),
            breathing=finding("absent", "ne respire pas"),
        ),
    )
    assert chat.step == "cardiac_arrest/helper"


def test_vague_text_is_not_a_vital_answer(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    body = chat.say("je sais pas trop, vite", NOTHING)
    assert chat.step == "unconsciousness/check_breathing"
    assert body["notice"] == "not_understood"


def test_the_question_is_asked_again_in_plainer_words(chat):
    body = chat.say(FAINTED_TEXT, FAINTED)
    first = body["prompt"]
    body = chat.say("vite vite", NOTHING)
    assert body["prompt"]["id"] == first["id"]
    assert body["prompt"]["question"] != first["question"]
    assert body["prompt"]["choices"] == first["choices"]


def test_clarification_is_repeated_once_then_goes_on(chat):
    first = chat.say("Aidez-moi", NOTHING)["prompt"]
    body = chat.say("vite", NOTHING)
    assert (body["notice"], body["prompt"]["id"]) == ("not_understood", first["id"])
    assert body["prompt"]["question"] != first["question"]
    assert chat.say("vite", NOTHING)["prompt"]["id"] == "clarification:breathing"


def test_new_information_that_does_not_answer(chat):
    chat.say(BURN_TEXT, BURN)
    body = chat.say("elle respire bien", model_output(breathing=finding("normal", "elle respire bien")))
    assert (chat.step, body["notice"]) == ("burn/cause", "noted")


def test_repeating_where_it_bleeds_is_not_a_reason_for_a_tourniquet(chat):
    """Seen with the real model."""
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    reads(chat, bleeding_controlled=("no_limb", "he is bleeding from hir arm"))
    body = chat.say("I already told you that he is bleeding from hir arm", ARM)
    assert (chat.step, body["notice"]) == ("external_bleeding/compress", "noted")


def test_still_bleeding_after_the_gesture(chat):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    chat.say("it wont stop", NOTHING)
    assert chat.step == "external_bleeding/tourniquet"
    body = chat.say("it wont stop", NOTHING)
    assert (chat.step, body["notice"]) == ("external_bleeding/tourniquet", "worsened")


def test_still_bleeding_through_the_bandage(chat):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    chat.answer("yes")
    chat.say("it is still bleeding", NOTHING)
    assert chat.step == "external_bleeding/keep_pressing"


def test_a_tourniquet_needs_a_known_limb(chat):
    chat.say("My friend is bleeding a lot, he is conscious", ARM)
    chat.answer("wound")
    reads(chat, bleeding_controlled=("no_limb", "soaked"))
    chat.say("everything is soaked", NOTHING)
    assert chat.step == "external_bleeding/compress"
    chat.say("it won't stop, it's his leg", NOTHING)
    assert chat.step == "external_bleeding/tourniquet"


def test_keywords_still_work_without_the_llm(chat):
    chat.say("My friend is bleeding a lot from his arm, he is conscious", ARM)
    chat.client.fake.error = InferenceTimeoutError("slow")
    body = chat.say("what is that thing?")
    assert (chat.step, body["notice"]) == ("external_bleeding/compress", "analysis_failed")
