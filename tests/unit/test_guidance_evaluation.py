"""Simulated user and metrics of the guided mode evaluation (NOT model performance)."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    Breathing,
    Consciousness,
    EmergencyType,
    ExternalBleeding,
)
from app.domain.protocols.clarification import protocol_for
from app.domain.protocols.library import get_library
from app.domain.protocols.questions import QUESTIONS
from app.schemas.observations import Observations
from tests.conftest import finding, model_output

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("evaluate_guidance", ROOT / "scripts" / "evaluate_guidance.py")
evaluate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evaluate)

CASES = json.loads((ROOT / "data" / "evaluation" / "guidance_cases.json").read_text(encoding="utf-8"))[
    "cases"
]
FAINTED = model_output(
    emergency_type="unconsciousness", consciousness=finding("unconscious", "ne répond plus")
)


def _case(expected, breathing="absent", consciousness="unconscious", tags=("fr",), details=None):
    return {
        "id": f"{expected}-{breathing}",
        "message": "Mon père ne répond plus",
        "tags": list(tags),
        "facts": {"consciousness": consciousness, "breathing": breathing, "external_bleeding": "absent"},
        "details": details,
        "expected": expected,
    }


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_expected_protocol_agrees_with_the_rules_of_the_application(case):
    facts = case["facts"]
    obs = Observations(
        consciousness=Consciousness(facts["consciousness"]),
        breathing=Breathing(facts["breathing"]),
        external_bleeding=ExternalBleeding(facts["external_bleeding"]),
    )
    assert set(case["tags"]) & set(evaluate.LANGUAGES)
    if case["expected"] == "stopped":
        return
    category = EmergencyType(case["expected"])
    assert category in SUPPORTED_EMERGENCIES
    assert protocol_for(category, obs) is category
    assert ("vital" in case["tags"] or "vague" in case["tags"]) or case["expected"] != "cardiac_arrest"


def test_the_simulated_user_knows_every_step_question_about_the_person():
    about_the_person = {
        f"{p.category.value}/{s.id}"
        for p in get_library()
        for s in p.steps
        if s.question and QUESTIONS[s.question].field
    }
    assert set(evaluate._STEP_FIELDS) == about_the_person


@pytest.mark.parametrize(
    ("breathing", "reached"), [("absent", "cardiac_arrest"), ("normal", "unconsciousness")]
)
def test_a_scenario_is_played_until_the_protocol_is_settled(make_client, breathing, reached):
    client = make_client(FAINTED)
    record = evaluate.play(client, "", _case(reached, breathing))
    assert (record["reached"], record["first_label"]) == (reached, "unconsciousness")
    assert (record["questions"], record["messages"], len(client.fake.calls)) == (1, 1, 1)


def test_a_user_with_nothing_to_add_ends_the_scenario(make_client):
    record = evaluate.play(make_client(model_output()), "", _case("stopped", "normal", "conscious"))
    assert record["reached"] == "unfinished"
    assert record["questions"] == 3


def test_metrics_and_report():
    cases = [_case("cardiac_arrest"), _case("cardiac_arrest", tags=("ar",)), _case("stopped")]
    reached = ["cardiac_arrest", "unconsciousness", "stopped"]
    records = [
        {"reached": r, "first_label": r, "questions": q, "latency_s": 2.0}
        for r, q in zip(reached, (0, 1, 0), strict=True)
    ]
    metrics = evaluate.compute_metrics(cases, records)
    assert metrics["overall"] == {"ok": 2, "n": 3}
    assert metrics["vital"] == {"ok": 1, "n": 2}
    assert metrics["missed_vital"] == ["cardiac_arrest-absent"]
    assert metrics["per_language"] == {"fr": {"ok": 2, "n": 2}, "ar": {"ok": 0, "n": 1}}
    assert metrics["first_label"] == {"ok": 1, "n": 2}
    meta = {"executed_at": "now", "model": "m", "dataset": "d", "dataset_version": "1"}
    text = evaluate.render_report(metrics, meta)
    assert "| Arrêts cardiaques menés au bon protocole | 1 / 2 (50 %) |" in text
    assert "non validés médicalement" in text
