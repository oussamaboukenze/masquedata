"""Tests de detection-service. Toutes les données sont inventées."""

import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app, raise_server_exceptions=False)


def detecter(texte):
    """Retourne une liste simple : [(type, morceau de texte trouvé)]."""
    reponse = client.post("/detecter", json={"texte": texte})
    assert reponse.status_code == 200
    return [(d["type"], texte[d["debut"] : d["fin"]]) for d in reponse.json()["donnees"]]


def test_format_de_la_reponse():
    reponse = client.post("/detecter", json={"texte": "tel 0612345678"})
    assert reponse.json() == {"donnees": [{"type": "TEL", "debut": 4, "fin": 14}]}


@pytest.mark.parametrize(
    "type_donnee, valeur",
    [
        ("EMAIL", "sara.test@exemple.ma"),
        ("EMAIL", "sara+info@mail.exemple.com"),
        ("EMAIL", "0612345678@exemple.ma"),
        ("TEL", "0512345678"),
        ("TEL", "0612345678"),
        ("TEL", "0712345678"),
        ("TEL", "0812345678"),
        ("TEL", "06 12 34 56 78"),
        ("TEL", "06.12.34.56.78"),
        ("TEL", "06-12-34-56-78"),
        ("TEL", "06\u00a012\u00a034\u00a056\u00a078"),
        ("TEL", "+212612345678"),
        ("TEL", "+212 6 12 34 56 78"),
        ("TEL", "212612345678"),
        ("TEL", "00212 612-345-678"),
        ("CIN", "A12345"),
        ("CIN", "A123456"),
        ("CIN", "AB12345"),
        ("CIN", "ab123456"),
        ("RIB", "111222333344445555666677"),
        ("RIB", "111 222 3333444455556666 77"),
        ("RIB", "1112 2233 3344 4455 5566 6677"),
        ("RIB", "MA00111222333344445555666677"),
        ("RIB", "MA00 1112 2233 3344 4455 5566 6677"),
        ("RIB", "MA00 111 222 3333444455556666 77"),
    ],
)
def test_chaque_format(type_donnee, valeur):
    assert detecter(f"Voici : {valeur}, merci.") == [(type_donnee, valeur)]


@pytest.mark.parametrize(
    "texte",
    [
        "Bonjour, la réunion est à 14h30 en salle 12.",
        "Il coûte 12500 dirhams depuis 2024.",
        "Numéro trop court : 061234567",
        "Numéro trop long : 06123456789",
        "Mauvais début : 0912345678",
        "Trop de lettres : ABC123456",
        "Trop de chiffres : AB1234567",
        "RIB trop court : 11122233334444555566667",
    ],
)
def test_texte_sans_donnee(texte):
    assert detecter(texte) == []


def test_plusieurs_donnees_dans_l_ordre():
    texte = "CIN AB123456, tel 0612345678, RIB 111222333344445555666677, mail a@b.ma"
    assert detecter(texte) == [
        ("CIN", "AB123456"),
        ("TEL", "0612345678"),
        ("RIB", "111222333344445555666677"),
        ("EMAIL", "a@b.ma"),
    ]


@pytest.mark.parametrize("texte", ["", "   ", "a" * (main.TEXTE_MAX + 1)])
def test_texte_vide_ou_trop_long(texte):
    reponse = client.post("/detecter", json={"texte": texte})
    assert reponse.status_code == 422
    assert "caractères" in reponse.json()["detail"]


def test_texte_de_longueur_maximale():
    assert detecter("a" * main.TEXTE_MAX) == []


def test_health():
    reponse = client.get("/health")
    assert reponse.status_code == 200
    assert reponse.json() == {"status": "ok"}


def test_metrics(monkeypatch):
    client.post("/detecter", json={"texte": "bonjour"})
    client.get("/page-absente")

    def panne(texte):
        raise RuntimeError("panne de test")

    monkeypatch.setattr(main, "trouver_donnees", panne)
    assert client.post("/detecter", json={"texte": "bonjour"}).status_code == 500

    texte = client.get("/metrics").text
    debut = "http_request_duration_seconds_count"
    assert f'{debut}{{method="POST",route="/detecter",status="200"}}' in texte
    assert f'{debut}{{method="POST",route="/detecter",status="500"}}' in texte
    assert f'{debut}{{method="GET",route="inconnue",status="404"}}' in texte
