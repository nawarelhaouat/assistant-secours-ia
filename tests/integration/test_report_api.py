"""/api/guide/report: the first aid report tells what happened, and nothing more."""

import json
from datetime import datetime

import pytest

from app.core.exceptions import InferenceTimeoutError
from app.domain.emergencies.enums import ReportedSign
from app.guardrails.report import FIELD_LABELS, NOT_KNOWN, NOT_NORMAL, SIGN_LABELS, VALUE_LABELS
from app.schemas.report import ReportResponse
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

URL = "/api/guide/report"


class Clock:
    """One minute passes at each reading."""

    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        self.now += 60
        return self.now


@pytest.fixture
def chat(make_client) -> Chat:
    client = make_client(BLEEDING)
    client.app.state.guidance_service._clock = Clock()
    return Chat(client)


def report(chat, expected=200, **payload) -> dict:
    r = chat.client.post(URL, json={"session_id": chat.body["session_id"], **payload})
    assert r.status_code == expected, r.text
    if expected == 200:
        ReportResponse.model_validate(r.json())
    return r.json()


def values(body, key="observations") -> list[tuple[str, str, str | None]]:
    return [(o["field"], o["value"], o["origin"]) for o in body[key]]


def test_report_of_a_complete_guidance(chat):
    chat.say(BLEEDING_TEXT)
    chat.answer("wound")
    chat.answer("no_limb")
    chat.answer("done")  # tourniquet
    chat.post(event="help_arrived")
    calls = chat.llm_calls
    body = report(chat)

    assert chat.llm_calls == calls  # built without the LLM
    assert [m["text"] for m in body["messages"]] == [BLEEDING_TEXT]
    assert [p["emergency_type"] for p in body["protocols"]] == ["external_bleeding"]
    assert values(body) == [
        ("consciousness", "conscious", "message"),
        ("breathing", "unknown", None),
        ("external_bleeding", "present", "message"),
    ]
    assert [(a["question"], a["answer"]) for a in body["answers"]] == [
        ("D'où vient le saignement ?", "D'une plaie")
    ]
    assert [s["title"] for s in body["steps"]][:2] == ["Comprimer l'endroit qui saigne", "Garrot"]
    assert body["help_arrived_at"] is not None


def test_a_displayed_step_is_not_reported_as_done(chat):
    chat.say(BLEEDING_TEXT)
    chat.answer("wound")
    chat.answer("no_limb")
    compress, tourniquet = report(chat)["steps"]
    assert compress["done_at"] is None
    assert compress["answer"]["answer"] == "Non, c'est un bras ou une jambe"
    assert (tourniquet["done_at"], tourniquet["answer"]) == (None, None)

    chat.answer("done")
    tourniquet = report(chat)["steps"][1]
    # The time of the tourniquet must be given to the emergency services (PSC 02FT02).
    assert datetime.fromisoformat(tourniquet["done_at"]) > datetime.fromisoformat(tourniquet["at"])


def test_every_change_of_the_person_is_kept_with_its_origin(chat):
    chat.say(FAINTED_TEXT, FAINTED)
    chat.answer("yes")
    chat.post(event="breathing_problem")
    body = report(chat)
    assert values(body, "history") == [
        ("consciousness", "unconscious", "message"),
        ("breathing", "normal", "answer"),
        ("breathing", "abnormal", "event"),
    ]
    assert [p["emergency_type"] for p in body["protocols"]] == ["unconsciousness", "cardiac_arrest"]
    times = [o["at"] for o in body["history"]]
    assert times == sorted(times)


def test_not_breathing_normally_is_never_called_abnormal_only(chat):
    """The question does not tell a gasping person from one who does not breathe."""
    chat.say(FAINTED_TEXT, FAINTED)
    chat.answer("no")
    assert report(chat)["observations"][1]["value_label"] == "Absente ou anormale"


def test_outdated_breathing_becomes_unknown_again(chat):
    text = "Elle est consciente et respire bien mais elle s'est brûlée"
    output = BURN | {
        "consciousness": finding("conscious", "Elle est consciente"),
        "breathing": finding("normal", "respire bien"),
    }
    chat.say(text, output)
    chat.post(event="unresponsive")
    observations = values(report(chat))
    assert observations[:2] == [
        ("consciousness", "unconscious", "event"),
        ("breathing", "unknown", "event"),
    ]


def test_signs_are_listed_once(chat):
    fall = {"reported_signs": [{"sign": "fall", "evidence": "est tombé"}]}
    chat.say("Mon père est tombé et ne répond plus", FAINTED | fall)
    chat.say("je répète qu'il est tombé", model_output(**fall))
    body = report(chat)
    assert [s["label"] for s in body["signs"]] == ["Chute"]
    assert len(body["messages"]) == 2


def test_a_new_situation_does_not_erase_the_previous_report(chat):
    chat.say(BLEEDING_TEXT)
    chat.post(event="help_arrived")
    first = chat.body["case"]
    chat.say("j'ai un examen demain", model_output(emergency_type="out_of_scope"))
    assert chat.body["case"] == first + 1
    assert [m["text"] for m in report(chat)["messages"]] == ["j'ai un examen demain"]
    old = report(chat, case=first)
    assert [m["text"] for m in old["messages"]] == [BLEEDING_TEXT]
    assert old["observations"][2]["value"] == "present"
    assert report(chat, expected=422, case=9)["error"]["code"] == "unknown_case"


def test_what_was_understood_is_kept_when_the_guidance_stops(chat):
    text = "Il est conscient, il a mal aux dents"
    chat.say(
        text,
        model_output(emergency_type="out_of_scope", consciousness=finding("conscious", "Il est conscient")),
    )
    assert chat.body["phase"] == "stopped"
    body = report(chat)
    assert body["observations"][0]["value"] == "conscious"
    assert (body["steps"], body["protocols"], body["help_arrived_at"]) == ([], [], None)


def test_message_is_kept_when_the_analysis_fails(chat):
    chat.say(BURN_TEXT, BURN)
    chat.client.fake.error = InferenceTimeoutError("slow")
    chat.say("elle a très mal")
    assert [m["text"] for m in report(chat)["messages"]] == [BURN_TEXT, "elle a très mal"]


def test_late_click_is_not_reported(chat):
    chat.say(BLEEDING_TEXT)
    old = chat.body["prompt"]["id"]
    chat.answer("wound")
    before = report(chat)
    chat.post(answer={"prompt_id": old, "choice": "nose"})
    after = report(chat)
    assert (after["answers"], after["steps"]) == (before["answers"], before["steps"])


def test_language_changes_the_labels_but_not_the_words_of_the_user(chat):
    chat.say(BLEEDING_TEXT)
    chat.answer("wound")
    reports = [report(chat, response_language=lang) for lang in ("fr", "en", "ar", "darija")]
    assert len({r["steps"][0]["title"] for r in reports}) == 4
    assert {r["messages"][0]["text"] for r in reports} == {BLEEDING_TEXT}


def test_text_written_by_the_model_is_never_reported(chat):
    invented = BLEEDING | {"incident_description": "Il saigne beaucoup", "location": "bras"}
    chat.say(BLEEDING_TEXT, invented)
    body = report(chat)
    body.pop("messages")
    assert "Il saigne beaucoup" not in json.dumps(body, ensure_ascii=False)


def test_unknown_session(make_client):
    r = make_client(BLEEDING).post(URL, json={"session_id": "missing"})
    assert (r.status_code, r.json()["error"]["code"]) == (404, "session_not_found")


def test_report_does_not_reach_the_logs(chat, caplog):
    with caplog.at_level("DEBUG"):
        chat.say(BLEEDING_TEXT)
        report(chat)
    assert BLEEDING_TEXT not in caplog.text


def test_every_label_exists_in_every_language():
    assert set(SIGN_LABELS) == set(ReportedSign)
    for texts in (
        NOT_KNOWN,
        NOT_NORMAL,
        *FIELD_LABELS.values(),
        *VALUE_LABELS.values(),
        *SIGN_LABELS.values(),
    ):
        assert set(texts) == {"fr", "en", "ar", "darija"}
