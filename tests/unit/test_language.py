import pytest

from app.domain.emergencies.enums import DetectedLanguage as L
from app.domain.emergencies.enums import RequestLanguage as R
from app.nlp.language import detect_language, resolve_language, script_conflicts


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Une personne est tombée et ne répond plus.", L.FR),
        ("il saigne bcp de la jambe", L.FR),
        ("سقط رجل في الشارع ولا يستجيب", L.AR),
        ("طاح وما كيجاوبش", L.DARIJA),
        ("ما عرفتش واش كيتنفس", L.DARIJA),
        ("khouya ta7 o ma kayjawebch", L.DARIJA),
        ("wach normal ila ma kaytnfesch mzyan", L.DARIJA),
        ("Mon fils واش كيتنفس ? il ne répond pas", L.MIXED),
        ("il est tombé w ma kayjawebch, rah f zn9a", L.MIXED),
        ("He is bleeding a lot from his arm, he is conscious and talking to me.", L.EN),
        ("My son swallowed something and he can’t breathe", L.EN),
        ("12345 !!!", L.UNKNOWN),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) is expected


def test_arabic_script_is_not_automatically_msa():
    assert detect_language("واش كاين شي دم؟") is L.DARIJA


def test_resolve_language_priority():
    assert resolve_language(R.FR, L.AR, L.AR) is L.FR
    assert resolve_language(R.AUTO, L.DARIJA, L.AR) is L.DARIJA
    assert resolve_language(R.AUTO, L.UNKNOWN, L.FR) is L.FR
    assert resolve_language(R.AUTO, None, L.AR) is L.AR
    assert resolve_language(R.AUTO, L.FR, L.EN) is L.EN  # the prompt does not offer English
    assert resolve_language(R.FR, L.FR, L.EN) is L.FR


def test_script_conflicts():
    assert script_conflicts(R.FR, L.AR)
    assert not script_conflicts(R.DARIJA, L.FR)  # Darija may be written in Latin script
    assert not script_conflicts(R.AUTO, L.AR)
