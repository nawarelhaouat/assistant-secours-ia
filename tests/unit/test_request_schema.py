import pytest
from pydantic import ValidationError

from app.domain.emergencies.enums import RequestLanguage
from app.schemas.requests import HARD_MESSAGE_LIMIT, ClassificationRequest


def test_valid_request_defaults_to_auto_language():
    req = ClassificationRequest(message="Il est tombé.")
    assert req.language is RequestLanguage.AUTO


@pytest.mark.parametrize("language", ["fr", "en", "ar", "darija", "auto"])
def test_supported_languages(language):
    assert ClassificationRequest(message="test", language=language).language.value == language


@pytest.mark.parametrize("language", ["es", "es", "FR ", "", None, 3])
def test_unsupported_language_rejected(language):
    with pytest.raises(ValidationError):
        ClassificationRequest(message="test", language=language)


@pytest.mark.parametrize("message", ["", "   ", "\n\t  "])
def test_empty_or_whitespace_message_rejected(message):
    with pytest.raises(ValidationError):
        ClassificationRequest(message=message)


@pytest.mark.parametrize("message", [123, None, ["a"], {"text": "a"}])
def test_non_string_message_rejected(message):
    with pytest.raises(ValidationError):
        ClassificationRequest(message=message)


def test_message_over_hard_limit_rejected():
    with pytest.raises(ValidationError):
        ClassificationRequest(message="a" * (HARD_MESSAGE_LIMIT + 1))


def test_unexpected_field_rejected():
    with pytest.raises(ValidationError):
        ClassificationRequest(message="test", system_prompt="override")


def test_missing_message_rejected():
    with pytest.raises(ValidationError):
        ClassificationRequest.model_validate({"language": "fr"})
