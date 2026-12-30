"""Questions asked during a guidance: answered from validated texts, on the same step.

The LLM is a stand-in, so these tests check what the application does with a good
reply, a bad one, or none. ``scripts/evaluate_replies.py`` measures the real model.
"""

import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.core.config import Settings
from app.core.exceptions import VectorStoreError
from app.domain.protocols.knowledge import topics_for
from app.domain.protocols.library import get_library
from app.retrieval.retriever import Passage
from tests.conftest import FakeInferenceClient, FakeQdrant, model_output
from tests.integration.test_conversations import STRANGER, start_cpr_alert, tell
from tests.integration.test_guidance_api import BLEEDING, BLEEDING_TEXT, BURN, BURN_TEXT, Chat


class FakeRetriever:
    def __init__(self, *passages, error=None):
        self.passages, self.error, self.asked = list(passages), error, []

    async def retrieve(self, query, category=None):
        raise VectorStoreError("not needed here")

    async def side_passages(self, query, category, source_ids, limit=4):
        self.asked.append((query, category, tuple(source_ids)))
        if self.error:
            raise self.error
        return self.passages


def open_chat(settings, *, languages=(), retriever=None) -> Chat:
    settings = settings.model_copy(update={"ollama_reply_languages": list(languages)})
    app = create_app(
        settings, inference_client=FakeInferenceClient(), qdrant=FakeQdrant(), retriever=retriever
    )
    client = TestClient(app, raise_server_exceptions=False)
    client.fake = app.state.guidance_service._writer._inference
    return Chat(client)


@pytest.fixture
def exact(settings):
    """Rewording switched off: validated wording only."""
    return open_chat(settings)


@pytest.fixture
def worded(settings):
    return open_chat(settings, languages=["fr"], retriever=FakeRetriever())


def ask(chat, text, topic="none", lines=(), reply=None, intents=("ask_how",)):
    chat.client.fake.topic = (topic, list(lines))
    chat.client.fake.reply = reply
    return tell(chat, text, intents=intents)


def letter(step, title, lang="fr"):
    """Letter of a text among those open at a step, and the number of its first line."""
    category, _, name = step.partition("/")
    topics = topics_for(get_library(), category, name, lang)
    index = next(i for i, t in enumerate(topics) if title in t.title)
    return "ABCDEFGH"[index], 1 + sum(len(t.lines) for t in topics[:index]), topics[index]


GOOD_HANDS = [
    "Adulte : posez le talon d'une main au centre de la poitrine, puis l'autre main dessus.",
    "Enfant : au même endroit, avec le talon d'une seule main.",
    "Bébé : entourez sa poitrine de vos mains et posez vos deux pouces au centre.",
]


def test_without_rewording_a_question_gets_the_validated_lines(exact):
    start_cpr_alert(exact, STRANGER)
    code, first, topic = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    body = ask(exact, "comment je place mes mains", code, [first + 1])
    assert (exact.step, body["notice"]) == ("cardiac_arrest/alert_alone", "answer")
    # A gesture is shown whole, and for every age as long as the age is not known.
    assert body["reply"]["lines"] == [line.text for line in topic.lines]
    assert body["reply"]["reworded"] is False
    assert body["reply"]["sources"][0]["lines"] == list(topic.quotes)
    assert "141" in body["reply"]["reminder"]


def test_only_the_instructions_for_the_known_age_are_shown(exact):
    start_cpr_alert(exact, STRANGER)
    tell(exact, "il a 60 ans", facts=[("age_group", "adult")], intents=["answer"])
    code, _, _ = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    lines = ask(exact, "comment je place mes mains", code)["reply"]["lines"]
    assert len(lines) == 2
    assert lines[1].startswith("Posez le talon d'une main")  # nobody else left: no "Adulte :"


def test_a_checked_rewording_is_shown_with_its_sources(worded):
    start_cpr_alert(worded, STRANGER)
    code, _, topic = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    reply = {"covered": True, "lines": [2, 3, 4], "sentences": GOOD_HANDS}
    body = ask(worded, "comment je place mes mains", code, reply=reply)
    assert worded.step == "cardiac_arrest/alert_alone"
    assert (body["reply"]["lines"], body["reply"]["reworded"]) == (GOOD_HANDS, True)
    assert body["reply"]["sources"][0]["lines"] == list(topic.quotes)


@pytest.mark.parametrize(
    "sentences",
    [
        ["Adulte : enfoncez la poitrine de 9 cm.", *GOOD_HANDS[1:]],  # invented number
        [*GOOD_HANDS, "Posez un garrot."],  # gesture that the rules did not choose
        [*GOOD_HANDS, "Vous pouvez arrêter quand vous êtes fatigué."],
        ["Tout ira bien.", *GOOD_HANDS],
    ],
)
def test_a_refused_rewording_never_reaches_the_user(worded, sentences):
    start_cpr_alert(worded, STRANGER)
    code, _, topic = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    reply = {"covered": True, "lines": [2, 3, 4], "sentences": sentences}
    body = ask(worded, "comment je place mes mains", code, reply=reply)
    assert body["reply"]["reworded"] is False
    assert body["reply"]["lines"] == [line.text for line in topic.lines]


def test_the_validated_lines_are_shown_when_the_rewording_engine_fails(worded):
    start_cpr_alert(worded, STRANGER)
    code, _, _ = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    body = ask(worded, "comment je place mes mains", code, reply=None)
    assert body["reply"]["lines"] and body["reply"]["reworded"] is False


def test_a_frightened_question_gets_a_kind_word_and_an_answer(exact):
    start_cpr_alert(exact, STRANGER)
    code, _, _ = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    body = ask(exact, "je panique, je mets mes mains où ??", code, intents=("ask_how", "distress"))
    assert body["notice"] == "answer_calm"
    assert body["reply"]["lines"]


def test_the_reminder_to_call_stops_once_they_have_called(exact):
    start_cpr_alert(exact, STRANGER)
    exact.answer("done")
    code, _, _ = letter("cardiac_arrest/cpr", "Faire les compressions")
    assert exact.body["facts"]["emergency_call"]["value"] == "called"
    assert ask(exact, "comment je place mes mains", code)["reply"]["reminder"] is None


def test_an_uncovered_question_is_not_answered_from_memory(exact, worded):
    for chat in (exact, worded):
        start_cpr_alert(chat, STRANGER)
        body = ask(chat, "je lui donne un doliprane ?", intents=("ask_other",))
        assert (body["notice"], body["reply"]) == ("no_answer", None)


PASSAGE = Passage(
    source_id="psc-rtn-2026",
    source_title="PSC",
    section_code="02PR07",
    section_title="Brûlures",
    category="burn",
    page_start=40,
    page_end=40,
    score=0.6,
    text=(
        "02PR07 Brûlures\n"
        "• La brûlure peut être provoquée par la chaleur, l'électricité ou le frottement.\n"
        "• Donner un comprimé d'aspirine à la victime si elle a mal.\n"
        "• Poser un garrot au-dessus de la plaie si le saignement continue."
    ),
)


def test_a_side_question_uses_only_the_safe_lines_of_the_documents(settings):
    retriever = FakeRetriever(PASSAGE)
    chat = open_chat(settings, languages=["fr"], retriever=retriever)
    chat.say(BURN_TEXT, BURN)
    step = chat.step
    sentence = "Une brûlure peut être provoquée par la chaleur, l'électricité ou le frottement."
    reply = {"covered": True, "lines": [1], "sentences": [sentence]}
    body = ask(chat, "ça vient de quoi une brûlure ?", reply=reply, intents=("ask_other",))
    assert (chat.step, body["reply"]["lines"]) == (step, [sentence])
    assert body["reply"]["sources"][0]["source"]["section_code"] == "02PR07"
    assert retriever.asked[0][1:] == ("burn", ("psc-rtn-2026",))
    prompt = chat.client.fake.calls[-1][1].content
    assert "frottement" in prompt
    assert "aspirine" not in prompt and "garrot" not in prompt


def test_a_document_search_that_fails_gives_an_honest_reply(settings):
    chat = open_chat(settings, languages=["fr"], retriever=FakeRetriever(error=VectorStoreError("down")))
    chat.say(BURN_TEXT, BURN)
    body = ask(chat, "ça vient de quoi une brûlure ?", intents=("ask_other",))
    assert (body["notice"], body["reply"]) == ("no_answer", None)


def test_a_reply_does_not_stay_on_the_next_turn(exact):
    start_cpr_alert(exact, STRANGER)
    code, _, _ = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    assert ask(exact, "comment je place mes mains", code)["reply"]
    assert exact.answer("done")["reply"] is None


def test_the_answer_follows_the_language_of_the_interface(exact):
    start_cpr_alert(exact, STRANGER)
    code, _, _ = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    exact.client.fake.topic = (code, [])
    exact.client.fake.intents = [("ask_how", "comment")]
    body = exact.say("comment je place mes mains", response_language="ar")
    validated = letter("cardiac_arrest/alert_alone", "", "ar")[2]
    assert "الشخص" in body["reply"]["lines"][0] and body["reply"]["lines"][0] != validated.lines[0].text


def test_a_confirmed_guess_is_acknowledged(exact):
    """Seen in a replay: "il a 70 ans" got the generic "I am here"."""
    start_cpr_alert(exact, STRANGER)  # "mon père": an adult, by assumption
    assert tell(exact, "il a 70 ans", intents=("answer",))["notice"] == "fact_noted"


def test_somebody_who_hurt_themselves_is_not_asked_whether_they_respond(settings):
    chat = open_chat(settings)
    text = "je me suis brulé la main avec de l'eau bouillante"
    chat.say(text, model_output(emergency_type="burn"))
    assert chat.step.startswith("burn/")


def test_no_bandage_in_arabic_gets_the_cloth(exact):
    exact.say(BLEEDING_TEXT, BLEEDING)
    exact.answer("wound")
    exact.client.fake.intents = [("missing_resource", "ليس عندي")]
    body = exact.say("ليس عندي ضمادة", response_language="ar")
    assert body["notice"] == "answer"
    assert "قماش" in body["reply"]["lines"][0]


def test_a_question_of_the_user_does_not_reword_ours(exact):
    exact.say(BLEEDING_TEXT, BLEEDING)
    exact.answer("wound")
    before = exact.body["prompt"]["question"]
    body = ask(exact, "j'ai pas de compresses", intents=("missing_resource",))
    assert body["prompt"]["question"] == before
    body = ask(exact, "je comprends rien", intents=("confused",))
    assert body["prompt"]["question"] != before  # said more simply


def test_the_off_switch_is_per_engine_and_per_language():
    """Darija and the local model only reword once they are listed, after an evaluation."""
    local = Settings(_env_file=None, llm_provider="ollama")
    online = Settings(_env_file=None, llm_provider="groq", groq_api_key="test")
    assert local.reply_languages == []
    assert "darija" not in online.reply_languages
    off = Settings(_env_file=None, llm_provider="groq", groq_api_key="test", groq_reply_languages=[])
    assert off.reply_languages == []


@pytest.mark.parametrize(("lang", "reworded"), [("fr", True), ("en", False), ("darija", False)])
def test_a_language_that_is_switched_off_gets_the_validated_words(settings, lang, reworded):
    chat = open_chat(settings, languages=["fr"], retriever=FakeRetriever())
    start_cpr_alert(chat, STRANGER)
    code, _, _ = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    chat.client.fake.topic = (code, [])
    chat.client.fake.reply = {"covered": True, "lines": [2, 3, 4], "sentences": GOOD_HANDS}
    chat.client.fake.intents = [("ask_how", "comment je place mes mains")]
    before = chat.llm_calls
    body = chat.say("comment je place mes mains", model_output(), response_language=lang)
    assert body["reply"]["reworded"] is reworded
    assert chat.llm_calls - before == (2 if reworded else 1)  # switched off: not even asked


def test_a_model_that_contradicts_itself_gets_the_validated_lines(worded):
    """It says that the text does not answer, and answers: the text is shown, not "no answer"."""
    start_cpr_alert(worded, STRANGER)
    code, _, topic = letter("cardiac_arrest/alert_alone", "Faire les compressions")
    reply = {"covered": False, "lines": [2], "sentences": GOOD_HANDS}
    body = ask(worded, "comment je place mes mains", code, reply=reply)
    assert body["reply"]["lines"] == [line.text for line in topic.lines]
    assert body["reply"]["reworded"] is False
