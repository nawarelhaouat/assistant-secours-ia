"""Plain-word reading of facts, intents, vital signs and doubts (no LLM)."""

import pytest

from app.domain.conversation import FactName, FactSource, FactStatus, fact, merge_facts, settled
from app.domain.protocols.library import get_library
from app.nlp.answers import READABLE
from app.nlp.facts import asks_help_for_someone, facts_in, intents_in
from app.nlp.keywords import bad_signs, unsure_signs
from app.nlp.understanding import reading_schema
from app.orchestration.policy import CALL_STEPS, answer_from_facts


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("il repond plus", {"consciousness": "unconscious"}),
        ("he's not responding", {"consciousness": "unconscious"}),
        ("ما كيجاوبش", {"consciousness": "unconscious"}),
        ("لا يستجيب", {"consciousness": "unconscious"}),
        ("elle respire mal", {"breathing": "abnormal"}),
        ("he isn't breathing", {"breathing": "abnormal"}),
        ("ما كيتنفسش", {"breathing": "abnormal"}),
        ("je crois qu'il respire plus", {"breathing": "abnormal"}),
        ("sa poitrine bouge pas du tout", {"breathing": "abnormal"}),
        ("صدرو ما كيتحركش", {"breathing": "abnormal"}),
        ("sdro ma kayt7erekch", {"breathing": "abnormal"}),
        ("يدو ما كتتحركش", {}),  # an arm: maybe a stroke, not a loss of consciousness
        # Nothing about the person now
        ("le samu répond pas", {}),
        ("il respire pas ?", {}),
        ("s'il ne respire plus je fais quoi", {}),
        ("il ne peut plus parler", {}),
        ("il n'a pas perdu connaissance", {}),
        ("he is not unconscious", {}),
        ("je panique je respire mal", {}),
        ("il respire normalement", {}),
    ],
)
def test_bad_signs(text, expected):
    assert bad_signs(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("je crois qu'il respire un peu", {"breathing"}),
        ("i think he is breathing", {"breathing"}),
        ("il me semble conscient", {"consciousness"}),
        ("il respire normalement", set()),
        ("je crois qu'il respire plus", set()),
    ],
)
def test_unsure_signs(text, expected):
    assert unsure_signs(text) == expected


@pytest.mark.parametrize(
    ("text", "name", "value"),
    [
        ("c'est un bébé de 8 mois", "age_group", "infant"),
        ("mon fils de 6 ans", "age_group", "child"),
        ("she is 70 years old", "age_group", "adult"),
        ("il ne respire plus depuis 2 ans", "age_group", None),
        ("ma femme enceinte s'étouffe", "pregnant", "yes"),
        ("elle n'est pas enceinte", "pregnant", None),
        ("j'ai pas de réseau", "phone", "unavailable"),
        ("ما عنديش تيليفون", "phone", "unavailable"),
        ("on a un défibrillateur", "defibrillator", "available"),
        ("quelqu'un vient d'arriver", "helper", "available"),
        ("mon fils est arrivé à respirer", "helper", None),
        ("une ambulance est arrivée", "helper", None),
        ("je suis tout seul", "helper", "unavailable"),
        ("j'ai appelé le samu", "emergency_call", "called"),
        ("j'ai pas appelé", "emergency_call", None),
        ("j'ai appelé ?", "emergency_call", None),
        ("quand ils ont appelé", "emergency_call", None),
    ],
)
def test_facts(text, name, value):
    found = facts_in(text).get(name)
    assert (found and found["value"]) == value


def test_intents():
    assert intents_in("comment on appuie") == {"ask_how"}
    assert intents_in("j'ai peur") == {"distress"}
    assert intents_in("il saigne du bras") == set()


def test_help_requests():
    assert asks_help_for_someone("J'ai besoin d'aide pour ma mère.")
    assert not asks_help_for_someone("Can you help me with my maths homework?")


def test_an_assumption_or_the_llm_never_weakens_a_statement():
    said = {"age_group": fact("adult", FactStatus.REPORTED, FactSource.WORDS)}
    assert merge_facts(said, {"age_group": fact("child", FactStatus.ASSUMED, FactSource.WORDS)}) == said
    assert merge_facts(said, {"age_group": fact("adult", FactStatus.REPORTED, FactSource.LLM)}) == said


def test_only_sure_facts_answer_a_question():
    llm = {"helper": fact("available", FactStatus.REPORTED, FactSource.LLM)}
    assert settled(llm, FactName.HELPER) is None
    assert answer_from_facts("helper_present", llm) is None
    adult = {"age_group": fact("adult", FactStatus.CONFIRMED, FactSource.TAP)}
    assert answer_from_facts("compression_type", adult) is None


def test_call_steps_do_ask_to_call():
    for target in CALL_STEPS:
        protocol, _, step = target.partition("/")
        assert "141" in " ".join(get_library().step(protocol, step).text["fr"])


@pytest.mark.parametrize("question", sorted(READABLE))
def test_the_schema_has_no_free_text_answer(question):
    schema = reading_schema(question)
    assert schema["additionalProperties"] is False
    assert schema["properties"]["answer"]["properties"]["answer"]["enum"][-1] == "not_said"
