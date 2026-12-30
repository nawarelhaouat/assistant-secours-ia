"""/api/guide: complete guidance sessions with mocked inference and retriever."""

import json
import random

import pytest

from app.core.exceptions import InferenceTimeoutError, VectorStoreError
from app.domain.protocols.library import get_library
from app.retrieval.retriever import RetrievalResult
from app.schemas.guidance import GuidanceResponse
from tests.conftest import finding, model_output
from tests.integration.test_assist_api import FICHE, PASSAGE, FakeRetriever

URL = "/api/guide"
BLEEDING_TEXT = "Il saigne beaucoup, il est conscient et me parle."
BLEEDING = model_output(
    emergency_type="external_bleeding",
    consciousness=finding("conscious", "il est conscient"),
    external_bleeding=finding("present", "Il saigne beaucoup"),
)
BURN_TEXT = "Elle est consciente mais elle s'est brûlée"
BURN = model_output(emergency_type="burn", consciousness=finding("conscious", "Elle est consciente"))
FAINTED_TEXT = "Mon père ne répond plus"
FAINTED = model_output(
    emergency_type="unconsciousness", consciousness=finding("unconscious", "ne répond plus")
)


class Chat:
    """A user of the guided mode."""

    def __init__(self, client) -> None:
        self.client = client
        self.body: dict = {}

    def post(self, expected=200, **payload) -> dict:
        if self.body and "session_id" not in payload:
            payload["session_id"] = self.body["session_id"]
        r = self.client.post(URL, json=payload)
        assert r.status_code == expected, r.text
        if "phase" in r.json():
            self.body = r.json()
            GuidanceResponse.model_validate(self.body)
        return r.json()

    def say(self, text, output=None, **kwargs) -> dict:
        if output is not None:
            self.client.fake.content = json.dumps(output, ensure_ascii=False)
        return self.post(message=text, **kwargs)

    def answer(self, choice, **kwargs) -> dict:
        return self.post(answer={"prompt_id": self.body["prompt"]["id"], "choice": choice}, **kwargs)

    @property
    def llm_calls(self) -> int:
        return len(self.client.fake.calls)

    @property
    def step(self) -> str:
        return self.body["step"]["id"]


@pytest.fixture
def chat(make_client) -> Chat:
    return Chat(make_client(BLEEDING))


def test_buttons_never_call_the_llm(chat):
    body = chat.say(BLEEDING_TEXT)
    used = chat.llm_calls
    assert (body["phase"], body["notice"]) == ("guidance", "started")
    assert chat.step == "external_bleeding/site"
    chat.answer("wound")
    assert chat.step == "external_bleeding/compress"
    assert "appuyer fort sur l'endroit qui saigne" in chat.body["step"]["instructions"][0]
    quoted = chat.body["step"]["quotes"][0]["lines"]
    assert "maintenir la compression (par la victime ou le secouriste) ;" in quoted
    assert chat.body["step"]["source"]["section_code"] == "02PR01"
    chat.answer("no_limb")
    assert chat.step == "external_bleeding/tourniquet"
    assert chat.body["step"]["quotes"][1]["source"]["section_code"] == "02FT02"
    chat.answer("done")
    assert (chat.step, chat.body["step"]["is_final"], chat.body["prompt"]) == (
        "external_bleeding/watch",
        True,
        None,
    )
    body = chat.post(event="help_arrived")
    assert (body["phase"], body["step"], body["events"]) == ("completed", None, [])
    assert chat.llm_calls == used


def test_missing_information_is_asked_then_applied_without_the_llm(chat):
    body = chat.say("Il s'est évanoui je crois, venez vite", model_output())
    assert (body["phase"], body["step"]) == ("clarification", None)
    assert body["prompt"]["question"] == "La personne répond-elle quand on lui parle ?"
    chat.answer("no")
    assert chat.step == "unconsciousness/check_breathing"
    chat.answer("no")
    assert chat.step == "cardiac_arrest/helper"
    assert (chat.body["notice"], chat.body["changed_from"]) == ("adapted", "unconsciousness")
    chat.answer("yes")
    chat.answer("done")
    assert chat.step == "cardiac_arrest/age"  # after the call, before the first gesture
    chat.answer("adult")
    assert chat.step == "cardiac_arrest/cpr"
    assert chat.llm_calls == 1


def test_short_typed_replies_do_not_call_the_llm(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    chat.say("Oui")
    assert chat.step == "unconsciousness/cause"
    chat.say("لا")
    assert chat.step == "unconsciousness/recovery_position"
    assert chat.llm_calls == 1


def test_reported_fall_answers_the_question_about_the_cause(chat):
    fall = {"reported_signs": [{"sign": "fall", "evidence": "est tombé"}]}
    chat.say("Mon père est tombé et ne répond plus", FAINTED | fall)
    chat.answer("yes")
    assert chat.step == "unconsciousness/keep_on_back"


def test_choking_loop_asks_who_the_victim_is_only_once(chat):
    output = model_output(
        emergency_type="choking",
        consciousness=finding("conscious", "il est conscient"),
        reported_signs=[{"sign": "unable_to_speak_or_cough", "evidence": "ne peut plus parler"}],
    )
    chat.say("Mon fils s'étouffe, il ne peut plus parler, il est conscient", output)
    assert chat.step == "choking/age"
    chat.answer("infant")
    assert chat.step == "choking/back_slaps"
    first_prompt = chat.body["prompt"]["id"]
    chat.answer("no")
    assert chat.step == "choking/infant_compressions"
    chat.answer("no")
    assert chat.step == "choking/back_slaps"
    assert chat.body["prompt"]["id"] != first_prompt
    chat.answer("no")
    assert chat.step == "choking/infant_compressions"
    chat.post(event="unresponsive")
    assert chat.step == "choking/lost_consciousness"
    chat.answer("done")
    assert chat.step == "cardiac_arrest/helper"


def test_event_changes_the_protocol(chat):
    chat.say(BURN_TEXT, BURN)
    assert "unresponsive" in {e["id"] for e in chat.body["events"]}
    body = chat.post(event="unresponsive")
    assert chat.step == "unconsciousness/check_breathing"
    assert (body["notice"], body["changed_from"]) == ("adapted", "burn")
    assert body["observations"]["consciousness"] == "unconscious"


def test_breathing_problem_is_confirmed_before_changing(chat):
    chat.say(BURN_TEXT, BURN)
    body = chat.post(event="breathing_problem")
    assert (body["notice"], chat.step) == ("recheck", "burn/cause")
    body = chat.answer("yes")
    assert (body["notice"], chat.step) == ("worsened", "burn/cause")
    assert "141" in body["user_message"]
    chat.post(event="breathing_problem")
    chat.answer("no")
    assert chat.step == "cardiac_arrest/helper"


def test_new_message_changes_the_protocol(chat):
    chat.say(BURN_TEXT, BURN)
    body = chat.say("Maintenant elle ne répond plus", FAINTED)
    assert (chat.step, body["notice"]) == ("unconsciousness/check_breathing", "adapted")


def test_message_can_answer_the_question_on_screen(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    chat.say("je vois qu'il respire bien", model_output(breathing=finding("normal", "il respire bien")))
    assert chat.step == "unconsciousness/cause"


def test_message_without_news_keeps_the_step(chat):
    chat.say(BURN_TEXT, BURN)
    body = chat.say("j'ai peur", model_output())
    assert (chat.step, body["notice"]) == ("burn/cause", "reassure")
    assert body["observations"]["consciousness"] == "conscious"


def test_answer_of_the_user_is_kept_unless_a_new_message_contradicts_it(chat):
    chat.say("Il ne va pas bien", model_output())
    chat.answer("yes")  # responds
    # The model misreads the older text: not in this message, so the answer stays.
    wrong = model_output(consciousness=finding("unconscious", "Il ne va pas bien"))
    body = chat.say("il a chaud", wrong)
    assert body["observations"]["consciousness"] == "conscious"
    body = chat.say("il ne répond plus", FAINTED)
    assert chat.step == "unconsciousness/check_breathing"


def test_contradiction_is_confirmed_first(chat):
    text = "Il est conscient mais il ne respire plus"
    output = model_output(
        emergency_type="cardiac_arrest",
        consciousness=finding("conscious", "Il est conscient"),
        breathing=finding("absent", "il ne respire plus"),
    )
    body = chat.say(text, output)
    assert (body["notice"], body["prompt"]["id"]) == ("contradiction", "clarification:consciousness")
    chat.answer("no")
    chat.answer("no")
    assert chat.step == "cardiac_arrest/helper"


# --------------------------------------------------------------- secure fallback


def test_out_of_scope_stops_then_a_new_description_restarts(chat):
    body = chat.say("J'ai mal aux dents", model_output(emergency_type="out_of_scope"))
    assert (body["phase"], body["notice"]) == ("stopped", "stopped_unsupported")
    assert (body["step"], body["prompt"], body["events"]) == (None, None, [])
    assert "141" in body["user_message"]
    chat.say(BLEEDING_TEXT, BLEEDING)
    assert chat.step == "external_bleeding/site"


def test_unclear_situation_stops_after_the_predefined_questions(chat):
    chat.say("Aidez-moi", model_output())
    for expected in ("consciousness", "breathing", "external_bleeding"):
        assert chat.body["prompt"]["id"] == f"clarification:{expected}"
        chat.answer("unknown")
    assert chat.body["prompt"] == {
        "id": "clarification:general",
        "question": "Pouvez-vous décrire ce qui arrive à la personne ?",
        "choices": [],
    }
    body = chat.say("je ne comprends rien", model_output())
    assert (body["phase"], body["fallback_reason"]) == ("stopped", "insufficient_information")


def test_first_message_failure_is_a_safe_503(make_client):
    chat = Chat(make_client(error=InferenceTimeoutError("slow")))
    body = chat.post(expected=503, message=BLEEDING_TEXT)
    assert (body["phase"], body["notice"]) == ("stopped", "stopped_failure")
    chat.client.fake.error = None
    chat.say(BLEEDING_TEXT, BLEEDING)
    assert chat.body["phase"] == "guidance"


def test_llm_failure_never_removes_the_current_step(chat):
    chat.say(BLEEDING_TEXT)
    chat.answer("wound")
    chat.client.fake.error = InferenceTimeoutError("slow")
    body = chat.say("ça continue de couler")
    assert (chat.step, body["notice"]) == ("external_bleeding/compress", "analysis_failed")
    chat.answer("yes")
    assert chat.step == "external_bleeding/pressure_dressing"


def test_llm_failure_keeps_the_pending_question(chat):
    chat.say("Aidez-moi", model_output())
    chat.client.fake.error = InferenceTimeoutError("slow")
    body = chat.post(expected=503, message="il est tout pâle")
    assert (body["phase"], body["prompt"]["id"]) == ("clarification", "clarification:consciousness")
    chat.answer("no")
    assert chat.step == "unconsciousness/check_breathing"


# --------------------------------------------------------------- session and contract


def test_late_click_changes_nothing(chat):
    chat.say(BLEEDING_TEXT)
    old = chat.body["prompt"]["id"]
    after = chat.answer("wound")
    repeated = chat.post(answer={"prompt_id": old, "choice": "nose"})
    assert repeated["step"] == after["step"]


def test_sessions_do_not_share_anything(make_client):
    client = make_client(BLEEDING)
    first, second = Chat(client), Chat(client)
    first.say(BLEEDING_TEXT)
    second.say(BURN_TEXT, BURN)
    first.answer("wound")
    assert (first.step, second.step) == ("external_bleeding/compress", "burn/cause")


@pytest.mark.parametrize(
    ("payload", "status", "code"),
    [
        ({"session_id": "missing", "message": "x"}, 404, "session_not_found"),
        ({"message": "x", "event": "unresponsive"}, 422, "invalid_request"),
        ({"event": "unresponsive"}, 422, "invalid_request"),
        ({}, 422, "invalid_request"),
        ({"message": "   "}, 422, "empty_message"),
    ],
)
def test_invalid_requests(make_client, payload, status, code):
    r = make_client(BLEEDING).post(URL, json=payload)
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)


def test_unknown_choice_is_refused(chat):
    chat.say(BLEEDING_TEXT)
    prompt_id = chat.body["prompt"]["id"]
    body = chat.post(expected=422, answer={"prompt_id": prompt_id, "choice": "hack"})
    assert body["error"]["code"] == "invalid_choice"


def test_full_fiche_is_sent_once_and_is_optional(make_client):
    found = FakeRetriever(RetrievalResult("q", "external_bleeding", (PASSAGE,), FICHE))
    chat = Chat(make_client(BLEEDING, retriever=found))
    body = chat.say(BLEEDING_TEXT)
    assert (body["protocol_status"], body["protocol"]["text"]) == ("found", FICHE.text)
    assert body["sources"][0]["page_start"] == 15
    assert chat.answer("wound")["protocol"] is None
    assert len(found.calls) == 1

    broken = Chat(make_client(BLEEDING, retriever=FakeRetriever(error=VectorStoreError("down"))))
    body = broken.say(BLEEDING_TEXT)
    assert (body["protocol_status"], broken.step) == ("unavailable", "external_bleeding/site")


def test_the_step_is_in_the_language_of_the_user_and_its_quotes_never_change(chat):
    chat.say(BLEEDING_TEXT)
    prompt_id = chat.body["prompt"]["id"]
    steps = [
        chat.post(answer={"prompt_id": prompt_id, "choice": "wound"}, response_language=lang)["step"]
        for lang in ("fr", "en", "ar", "darija")
    ]
    assert len({s["title"] for s in steps}) == 4
    assert len({tuple(s["instructions"]) for s in steps}) == 4
    assert len({json.dumps(s["quotes"]) for s in steps}) == 1


def test_nothing_written_by_the_model_reaches_the_user(chat):
    """Every displayed sentence comes from the library or the predefined texts."""
    injected = BLEEDING | {"incident_description": "Il saigne beaucoup du bras"}
    body = chat.say(BLEEDING_TEXT, injected)
    assert "Il saigne beaucoup du bras" not in json.dumps(body, ensure_ascii=False)
    written = {line for p in get_library() for s in p.steps for line in s.text.get("fr", ())}
    chat.answer("wound")
    assert set(chat.body["step"]["instructions"]) <= written


def test_random_walk_never_reaches_a_dead_end(chat):
    """Any sequence of offered clicks gives a valid answer, whatever the protocol."""
    rng = random.Random(7)  # noqa: S311
    openings = [(BLEEDING_TEXT, BLEEDING), (BURN_TEXT, BURN), (FAINTED_TEXT, FAINTED)]
    seen = set()
    for turn in range(400):
        body = chat.body
        actions = [("event", e["id"]) for e in body.get("events", []) if e["id"] != "help_arrived"]
        if body.get("prompt"):
            actions += [("answer", c["id"]) for c in body["prompt"]["choices"]] * 2
        if not actions or turn % 25 == 0:
            chat.body = {}
            chat.say(*rng.choice(openings))
        else:
            kind, value = rng.choice(actions)
            if kind == "event":
                chat.post(event=value)
            else:
                chat.answer(value)
        assert chat.body["user_message"]
        if chat.body["step"]:
            seen.add(chat.step)
        if turn % 10 == 9:  # whatever the path, the report can be built
            report = chat.client.post(f"{URL}/report", json={"session_id": chat.body["session_id"]})
            assert report.status_code == 200
    assert len(seen) > 20
