"""API integration tests with a mocked inference engine (no LLM, no Docker required)."""

import pytest

from app.core.exceptions import InferenceResponseError, InferenceTimeoutError, InferenceUnavailableError
from app.inference.base import InferenceHealth
from app.schemas.responses import ClassificationResponse
from tests.conftest import finding, model_output

URL = "/api/classify"


def test_health(make_client):
    r = make_client().get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "ollama" not in str(body).lower()
    assert r.headers["X-Request-ID"]


def test_ready_when_inference_available_even_if_qdrant_down(make_client):
    r = make_client(qdrant_ready=False).get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["checks"]["vector_store"] == {"status": "down", "required": False, "model_available": None}


@pytest.mark.parametrize(
    "health",
    [
        InferenceHealth(reachable=False, model_available=False),
        InferenceHealth(reachable=True, model_available=False),
    ],
)
def test_not_ready_without_inference_or_model(make_client, health):
    r = make_client(health=health).get("/ready")
    assert r.status_code == 503
    assert r.json()["status"] == "not_ready"


def test_openapi_and_swagger_available(make_client):
    client = make_client()
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert "/api/classify" in spec["paths"]


def test_spec_example_clarification_required(make_client):
    message = "Une personne est tombée et ne répond plus."
    client = make_client(
        model_output(
            emergency_type="unconsciousness",
            consciousness=finding("unconscious", "ne répond plus"),
            reported_signs=[{"sign": "fall", "evidence": "est tombée"}],
            incident_description="Une personne est tombée",
        )
    )
    r = client.post(URL, json={"message": message, "language": "fr"})
    assert r.status_code == 200
    body = r.json()
    ClassificationResponse.model_validate(body)
    assert body["status"] == "clarification_required"
    assert body["language"] == "fr"
    assert body["emergency_type"] == "unconsciousness"
    assert body["observations"]["consciousness"] == "unconscious"
    assert body["observations"]["breathing"] == "unknown"
    assert body["observations"]["external_bleeding"] == "unknown"
    assert body["missing_information"] == ["breathing"]
    assert body["requires_clarification"] is True
    assert body["fallback_reason"] is None
    assert body["clarification_questions"] == ["La personne respire-t-elle normalement ?"]


def test_classified_response(make_client):
    message = "Il saigne beaucoup du bras, il est conscient et me parle."
    client = make_client(
        model_output(
            emergency_type="external_bleeding",
            consciousness=finding("conscious", "il est conscient"),
            external_bleeding=finding("present", "Il saigne beaucoup du bras"),
        )
    )
    body = client.post(URL, json={"message": message}).json()
    assert body["status"] == "classified"
    assert body["requires_clarification"] is False
    assert body["missing_information"] == []
    assert body["clarification_questions"] == []


def test_out_of_scope(make_client):
    client = make_client(model_output(emergency_type="out_of_scope"))
    body = client.post(URL, json={"message": "J'ai mal aux dents"}).json()
    assert body["status"] == "out_of_scope"
    assert body["fallback_reason"] == "unsupported_situation"
    assert body["requires_clarification"] is False


def test_invalid_model_output_returns_safe_fallback(make_client):
    client = make_client("Désolé, voici les étapes de premiers secours: ...")
    r = client.post(URL, json={"message": "Il est tombé"})
    assert r.status_code == 502
    body = r.json()
    assert body["status"] == "technical_failure"
    assert body["fallback_reason"] == "invalid_model_output"
    assert body["emergency_type"] == "undetermined"
    obs = body["observations"]
    assert all(obs[k] == "unknown" for k in ("consciousness", "breathing", "external_bleeding"))
    assert obs["reported_signs"] == []
    assert obs["evidence"] == {}
    assert obs["incident_description"] is None
    assert "premiers secours" not in r.text


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (InferenceTimeoutError("t"), "inference_timeout"),
        (InferenceUnavailableError("u"), "inference_unavailable"),
        (InferenceResponseError("e"), "inference_unavailable"),
    ],
)
def test_inference_failures_return_503_fallback(make_client, error, reason):
    r = make_client(error=error).post(URL, json={"message": "طاح وما كيجاوبش", "language": "auto"})
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "technical_failure"
    assert body["fallback_reason"] == reason
    assert body["emergency_type"] == "undetermined"
    assert body["language"] == "darija"  # heuristic fallback, predefined Darija message
    assert body["user_message"].startswith("الخدمة")


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"content": "{bad json", "headers": {"Content-Type": "application/json"}}, "invalid_json"),
        ({"json": {}}, "invalid_request"),
        ({"json": {"language": "fr"}}, "invalid_request"),
        ({"json": {"message": ""}}, "invalid_request"),
        ({"json": {"message": "   "}}, "invalid_request"),
        ({"json": {"message": 42}}, "invalid_request"),
        ({"json": {"message": "x", "language": "es"}}, "unsupported_language"),
        ({"json": {"message": "x", "response_language": "auto"}}, "unsupported_language"),
        ({"json": {"message": "Il est tombé", "role": "system"}}, "unexpected_field"),
        ({"json": {"message": "a" * 10_001}}, "message_too_long"),
        ({"json": {"message": "a" * 501}}, "message_too_long"),
        ({"json": ["Il est tombé"]}, "invalid_request"),
    ],
)
def test_invalid_requests(make_client, kwargs, code):
    client = make_client(model_output())
    r = client.post(URL, **kwargs)
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == code
    assert body["request_id"]
    assert client.fake.calls == []  # never reaches the model


def test_unknown_route_has_structured_error(make_client):
    r = make_client().get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "http_404"


def test_unexpected_error_does_not_leak_details(make_client):
    client = make_client(error=RuntimeError("secret internal path /srv/api"))
    r = client.post(URL, json={"message": "Il est tombé"})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "secret" not in r.text
    assert "Traceback" not in r.text


def test_responses_declare_utf8_charset(make_client):
    r = make_client(model_output(language="darija")).post(URL, json={"message": "طاح وما كيجاوبش"})
    assert r.headers["content-type"] == "application/json; charset=utf-8"
    assert make_client().get("/health").headers["content-type"] == "application/json; charset=utf-8"
