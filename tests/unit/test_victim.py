""" "It's me": the hurt person may be the one who writes."""

import pytest

from app.nlp.victim import OTHER, SELF, speaks_of_someone_else, who_is_hurt


@pytest.mark.parametrize(
    "text",
    [
        "Aide moi je me suis fait coupé et j'arrive pas a arrêter mon saignement !",
        "ET BEIN C MOII LA PERSONNE",
        "Oui c'est moi pas une autre personne!!!",
        "c'est moi",
        "mais c moi",
        "moi",
        "non c'est moi qui saigne",
        "c'est moi qui me suis coupé",
        "c'est moi qui suis blessée",
        "la victime c'est moi",
        "je suis la victime",
        "jme suis brulé la main",
        "je me suis ouvert le doigt en cuisinant",
        "je saigne beaucoup",
        "mon doigt saigne",
        "ma main est brûlée",
        "j'ai une grosse coupure au bras",
        "je m'étouffe",
        "j'ai mal au bras",
        "il y a personne d'autre, je parle de moi",
        "I cut my finger",
        "I've just burned my hand",
        "I'm bleeding a lot",
        "it's me",
        "it's me who is hurt",
        "I am the victim",
        "my wound won't stop",
        "جرحت يدي",
        "أنا المصاب",
        "الشخص هو أنا",
        "تجرحت فيدي",
        "كيسيل مني الدم",
        "انا اللي مجروح",
        "tjre7t f yeddi",
        "ana li mejrou7",
    ],
)
def test_the_user_is_hurt(text):
    assert who_is_hurt(text) == SELF


@pytest.mark.parametrize(
    "text",
    [
        "c'est pas moi, c'est ma mère",
        "c'est mon fils",
        "mon fils s'est brûlé la main",
        "ma mère saigne beaucoup",
        "it's not me",
        "it's my brother",
        "my son is bleeding",
        "non pas moi",
        "ماشي أنا",
    ],
)
def test_somebody_else_is_hurt(text):
    assert who_is_hurt(text) == OTHER


@pytest.mark.parametrize(
    "text",
    [
        "c'est moi qui appuie",
        "c'est moi qui ai appelé les secours",
        "ma mère arrive pour m'aider",
        "c'est ma soeur qui m'aide",
        "j'appuie fort",
        "je suis seul",
        "j'ai peur",
        "je suis fatigué",
        "j'ai mal compris",
        "il saigne encore",
        "elle ne répond plus",
        "je suis à côté de lui",
        "ça saigne beaucoup",
        "je saigne pas",
        "si je me suis coupé qu'est-ce que je fais",
        "i am pressing on it",
        "i'm alone with him",
        "يدي على الجرح",
        "je fais le massage, j'ai mis mes mains au centre",
        "c'est quoi un garrot",
        "je me suis lavé les mains",
        "je suis tombé sur un homme par terre",
        "j'ai pris un tissu",
        "je suis son fils",
        "c'est fait",
        "تحرقت",  # "I" or "she"
        "tjre7t",
        "je suis la personne qui a appelé",
    ],
)
def test_nothing_is_guessed(text):
    assert who_is_hurt(text) is None


def test_somebody_else_is_mentioned():
    assert speaks_of_someone_else("il saigne beaucoup")
    assert speaks_of_someone_else("ma mère s'est coupée")
    assert not speaks_of_someone_else("ça saigne beaucoup, aidez moi")
