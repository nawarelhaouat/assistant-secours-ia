"""End-to-end pipeline scenarios with controlled (mocked) model outputs.

These tests verify that the *application* preserves negations, unknowns and
ambiguity given a model output. They do not measure the live model's accuracy
(see tests/scenarios/test_live_e2e.py and scripts/evaluate_classification.py).
"""

import pytest

from tests.conftest import finding, model_output

URL = "/api/classify"


def _post(make_client, message, output, language="auto"):
    r = make_client(output).post(URL, json={"message": message, "language": language})
    assert r.status_code == 200, r.text
    return r.json()


def test_unconscious_and_unsure_about_breathing(make_client):
    msg = "Il est inconscient, mais je ne sais pas s'il respire."
    body = _post(
        make_client,
        msg,
        model_output(
            emergency_type="unconsciousness", consciousness=finding("unconscious", "Il est inconscient")
        ),
    )
    assert body["observations"]["breathing"] == "unknown"
    assert "breathing" in body["missing_information"]
    assert body["status"] == "clarification_required"


def test_model_turning_uncertainty_into_absence_is_corrected(make_client):
    msg = "Il est inconscient, mais je ne sais pas s'il respire."
    body = _post(
        make_client,
        msg,
        model_output(
            emergency_type="cardiac_arrest",
            consciousness=finding("unconscious", "Il est inconscient"),
            breathing=finding("absent", "il ne respire pas"),  # not in the message
        ),
    )
    assert body["observations"]["breathing"] == "unknown"
    assert "unsupported_evidence_discarded" in body["warnings"]
    assert body["requires_clarification"] is True


def test_negated_bleeding_preserved(make_client):
    body = _post(
        make_client,
        "Il ne saigne pas.",
        model_output(external_bleeding=finding("absent", "Il ne saigne pas")),
    )
    assert body["observations"]["external_bleeding"] == "absent"
    assert body["emergency_type"] == "undetermined"
    assert "external_bleeding" not in body["missing_information"]


def test_no_idea_what_happens(make_client):
    body = _post(make_client, "Je ne sais pas ce qui lui arrive.", model_output())
    assert body["emergency_type"] == "undetermined"
    assert body["fallback_reason"] == "insufficient_information"
    assert body["clarification_questions"][0].startswith("Pouvez-vous décrire")


def test_breathing_but_not_responding(make_client):
    msg = "Il respire, mais il ne répond pas."
    body = _post(
        make_client,
        msg,
        model_output(
            emergency_type="unconsciousness",
            consciousness=finding("unconscious", "il ne répond pas"),
            breathing=finding("normal", "Il respire"),
        ),
    )
    assert body["status"] == "classified"
    assert body["observations"]["breathing"] == "normal"


def test_darija_unsure_breathing(make_client):
    msg = "ما عرفتش واش كيتنفس."
    body = _post(make_client, msg, model_output(language="darija"))
    assert body["language"] == "darija"
    assert body["observations"]["breathing"] == "unknown"
    assert body["clarification_questions"][0] == "واش تقدر توصف لينا شنو واقع للشخص؟"


def test_darija_fell_and_not_answering(make_client):
    msg = "طيح وما كيجاوبش."
    body = _post(
        make_client,
        msg,
        model_output(
            language="darija",
            emergency_type="unconsciousness",
            consciousness=finding("unconscious", "ما كيجاوبش"),
            reported_signs=[{"sign": "fall", "evidence": "طيح"}],
        ),
    )
    assert body["emergency_type"] == "unconsciousness"
    assert body["missing_information"] == ["breathing"]
    assert body["clarification_questions"] == ["واش الشخص كيتنفس مزيان؟"]


def test_fell_but_talks_normally_is_not_unconsciousness(make_client):
    msg = "Il est tombé mais il parle normalement."
    body = _post(
        make_client,
        msg,
        model_output(
            emergency_type="unconsciousness",  # wrong category from the model
            consciousness=finding("conscious", "il parle normalement"),
        ),
    )
    assert body["emergency_type"] == "undetermined"
    assert body["fallback_reason"] == "contradictory_information"
    assert body["observations"]["consciousness"] == "conscious"


@pytest.mark.parametrize("candidates", [["external_bleeding"], ["choking", "suspected_stroke"]])
def test_multiple_plausible_categories_not_forced(make_client, candidates):
    body = _post(
        make_client,
        "Il s'est brûlé et il y a du sang partout",
        model_output(emergency_type="burn", candidate_types=candidates),
    )
    assert body["emergency_type"] == "undetermined"
    assert body["candidate_types"][0] == "burn"
    assert body["fallback_reason"] == "ambiguous_situation"


def test_rejected_evidence_does_not_leave_an_unsupported_category(make_client):
    msg = "سقط على الأرض لكنه واعٍ ولا ينزف."
    body = _post(
        make_client,
        msg,
        model_output(
            language="ar",
            emergency_type="unconsciousness",
            consciousness=finding("unconscious", "فاقد للوعي"),  # not in the message
            external_bleeding=finding("absent", "لا ينزف"),
        ),
    )
    assert body["emergency_type"] == "undetermined"
    assert body["observations"]["consciousness"] == "unknown"
    assert body["observations"]["external_bleeding"] == "absent"
    assert {"unsupported_evidence_discarded", "category_unsupported_by_observations"} <= set(body["warnings"])
