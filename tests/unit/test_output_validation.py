import json

import pytest

from app.core.exceptions import InvalidModelOutputError
from app.domain.emergencies.enums import EmergencyType
from app.guardrails.output_validation import parse_model_output
from tests.conftest import finding, model_output

LIMIT = 8000


def _raw(**kw):
    return json.dumps(model_output(**kw), ensure_ascii=False)


def test_valid_output_parsed():
    out = parse_model_output(_raw(emergency_type="burn"), LIMIT)
    assert out.emergency_type is EmergencyType.BURN


def test_surrounding_whitespace_tolerated():
    assert parse_model_output("\n  " + _raw() + "  \n", LIMIT)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not json",
        "Voici le résultat: " + json.dumps(model_output()),
        "```json\n" + json.dumps(model_output()) + "\n```",
        "[]",
        "{",
        json.dumps(model_output())[:-1],
    ],
)
def test_non_object_or_prose_rejected(raw):
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(raw, LIMIT)


def test_unknown_category_rejected():
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(_raw(emergency_type="heart_attack"), LIMIT)


def test_unknown_observation_value_rejected():
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(_raw(breathing=finding("probably_fine")), LIMIT)


@pytest.mark.parametrize("extra", ["advice", "treatment_plan", "confidence", "instructions"])
def test_extra_field_rejected(extra):
    payload = model_output()
    payload[extra] = "Faites un massage cardiaque" if extra != "confidence" else 0.99
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(json.dumps(payload), LIMIT)


def test_extra_field_in_nested_finding_rejected():
    payload = model_output(consciousness={"value": "unconscious", "evidence": "x", "advice": "PLS"})
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(json.dumps(payload), LIMIT)


def test_missing_field_rejected():
    payload = model_output()
    del payload["breathing"]
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(json.dumps(payload), LIMIT)


def test_strict_types_no_coercion():
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(_raw(victim_count="2"), LIMIT)


def test_oversized_output_rejected():
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(_raw(), max_chars=50)


def test_too_many_candidates_rejected():
    with pytest.raises(InvalidModelOutputError):
        parse_model_output(
            _raw(candidate_types=["burn", "choking", "cardiac_arrest", "suspected_stroke"]), LIMIT
        )


def test_error_message_does_not_contain_raw_content():
    secret = "SECRET-RAW-CONTENT"
    with pytest.raises(InvalidModelOutputError) as info:
        parse_model_output(_raw(emergency_type=secret), LIMIT)
    assert secret not in str(info.value)
