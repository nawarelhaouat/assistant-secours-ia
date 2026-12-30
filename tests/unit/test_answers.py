"""Reading of typed answers: plain keywords, and consistency of the LLM's catalogue."""

import csv
from pathlib import Path

import pytest

from app.domain.protocols.models import DONE
from app.domain.protocols.questions import QUESTIONS
from app.nlp.answers import READABLE
from app.nlp.keywords import (
    KEYWORDS,
    bleeding_controlled,
    find_answer,
    find_correction,
    is_limb,
    leading_yes_no,
    says_help_arrived,
)

DATASET = Path(__file__).parents[2] / "data" / "evaluation" / "answers.src.tsv"
CASES = list(csv.DictReader(DATASET.open(encoding="utf-8", newline=""), delimiter="\t"))


def test_every_question_can_be_answered_in_words():
    for name, question in QUESTIONS.items():
        assert set(READABLE[name].answers) == set(question.choices), name
        assert question.simpler and set(question.simpler) == set(question.text), name
    for name, answers in KEYWORDS.items():
        assert name == DONE or set(answers) <= set(READABLE[name].answers)


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c['question']}-{c['message']}")
def test_keywords_never_give_a_wrong_answer(case):
    assert find_answer(case["question"], case["message"]) in {case["expected"], None}


@pytest.mark.parametrize(
    ("question", "text", "expected"),
    [
        ("bleeding_site", "it's not the nose, it's his arm", "wound"),
        ("bleeding_site", "blood from his nose and his mouth", None),
        ("bleeding_site", "I press with my hand", None),
        ("bleeding_site", "is it his arm?", None),
        ("burn_cause", "what do I do", None),
        ("trauma_or_unknown_cause", "il est tombé dans les pommes", None),
        ("trauma_or_unknown_cause", "il est tombé d'un coup", None),
        ("helper_present", "I'm pressing with my hand", None),
        ("compression_type", "my wife", None),
        ("done", "I put it on", "done"),
        ("done", "je n'ai pas fini", None),
        ("done", "ok I did it, what now?", "done"),
        ("done", "c'est fait et maintenant ?", "done"),
        ("done", "c'est bon ?", None),
        ("done", "et maintenant", None),
        ("consciousness", "نعم هي تتكلم", "yes"),
        ("consciousness", "على وجهها", None),
        ("consciousness", "كينزف من يديه بزاف وكيهضر معايا", "yes"),
        ("consciousness", "he was talking to me, now nothing", None),
        ("consciousness", "she cries but she doesn't answer", None),
        ("consciousness", "she doesn't answer", None),
        ("consciousness", "she doesnt answer", None),
        ("consciousness", "he cant talk", None),
        ("consciousness", "ما كيجاوب والو", None),
        ("consciousness", "elle ne répond plus", None),
        ("consciousness", "il parle plus", None),
        ("breathing", "he breathes but not well", None),
        ("breathing", "كيتنفس مزيان", "yes"),
    ],
)
def test_keywords(question, text, expected):
    assert find_answer(question, text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("yes he does", "yes"),
        ("oui oui", "yes"),
        ("non toujours pas", "no"),
        ("no idea", None),
        ("non je sais pas", None),
        ("yes but not well", None),
        ("la jambe", None),
        ("no he is awake and talking to me", None),
    ],
)
def test_leading_yes_no(text, expected):
    assert leading_yes_no(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("yes it stoped", True),
        ("oui ça ne coule plus", True),
        ("it won't stop", False),
        ("it wont stop", False),
        ("he is bleeding from his arm", None),
        ("ça coule toujours", False),
        ("it hasn't stopped", False),
        ("باقي كيسيل", False),
        ("j'appuie", None),
    ],
)
def test_bleeding_controlled(text, expected):
    assert bleeding_controlled(text) is expected


def test_limb_correction_and_help():
    assert is_limb("c'est sa cuisse") is True
    assert is_limb("he was stabbed in the belly") is False
    assert is_limb("his arm and his head") is None
    assert find_correction("bleeding_site", "no, it's his nose") == "nose"
    assert find_correction("bleeding_site", "it's his nose") is None
    assert says_help_arrived("the ambulance has arrived")
    assert not says_help_arrived("when the ambulance is here")


def test_yes_always_means_that_the_bleeding_stops():
    """The reworded question once asked "is it still bleeding?" above a "Yes" that meant "it stopped"."""
    question = QUESTIONS["bleeding_controlled"]
    stops = {"fr": "s'arrête", "en": "stop", "ar": "يتوقف", "darija": "كيحبس"}
    for lang, word in stops.items():
        for text in (question.text[lang], question.simpler[lang], question.choices["yes"][lang]):
            assert word in text.split("?")[0].split("؟")[0], text
