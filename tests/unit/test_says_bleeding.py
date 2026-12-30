import pytest

from app.nlp.keywords import says_bleeding


@pytest.mark.parametrize(
    "text",
    [
        "j'arrive pas a arrêter mon saignement !",
        "ça saigne beaucoup",
        "il y a du sang partout",
        "elle perd beaucoup de sang",
        "it won't stop bleeding",
        "there is blood everywhere",
        "يدي تنزف",
        "كيسيل مني الدم بزاف",
    ],
)
def test_bleeding(text):
    assert says_bleeding(text)


@pytest.mark.parametrize(
    "text",
    [
        "ça ne saigne pas",
        "il n'y a pas de sang",
        "le saignement s'est arrêté",
        "est-ce que ça saigne ?",
        "the bleeding has stopped",
        "it is not bleeding",
        "لا يوجد نزيف",
        "je me suis brûlé",
    ],
)
def test_no_bleeding(text):
    assert not says_bleeding(text)
