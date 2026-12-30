"""Tests de masquage-service. detection-service est remplacé par une fausse réponse."""

import asyncio
import re
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app, raise_server_exceptions=False)


def simuler_detection(monkeypatch, fonction):
    """Remplace les appels HTTP vers detection-service par une fonction."""
    faux_client = httpx.AsyncClient(transport=httpx.MockTransport(fonction))
    monkeypatch.setattr(main, "client_http", faux_client)


def repondre(monkeypatch, *donnees):
    """Fait répondre detection-service avec ces données : (type, debut, fin)."""
    liste = [{"type": t, "debut": d, "fin": f} for t, d, f in donnees]
    simuler_detection(monkeypatch, lambda requete: httpx.Response(200, json={"donnees": liste}))


def masquer(texte):
    return client.post("/api/masquer", json={"texte": texte})


def test_masquer_un_telephone(monkeypatch):
    repondre(monkeypatch, ("TEL", 4, 14))
    reponse = masquer("tel 0612345678")
    assert reponse.status_code == 200
    assert re.fullmatch(r"tel \[TEL_[0-9a-f]{6}\]", reponse.json()["texte"])
    assert reponse.json()["compte"] == {"TEL": 1}


def test_plusieurs_donnees(monkeypatch):
    repondre(monkeypatch, ("TEL", 0, 10), ("CIN", 14, 22), ("TEL", 26, 36))
    resultat = masquer("0612345678 et AB123456 et 0712345678 fin").json()
    code = r"\[{}_[0-9a-f]{{6}}\]"
    attendu = f"{code.format('TEL')} et {code.format('CIN')} et {code.format('TEL')} fin"
    assert re.fullmatch(attendu, resultat["texte"])
    assert resultat["compte"] == {"TEL": 2, "CIN": 1}


def test_texte_normal_inchange(monkeypatch):
    repondre(monkeypatch)
    assert masquer("Bonjour à tous 👋").json() == {"texte": "Bonjour à tous 👋", "compte": {}}


@pytest.mark.parametrize(
    "type_donnee, ecriture_1, ecriture_2",
    [
        ("TEL", "0612345678", "+212 6 12 34 56 78"),
        ("TEL", "06.12.34.56.78", "00212612345678"),
        ("EMAIL", "Sara@Exemple.ma", "sara@exemple.ma"),
        ("CIN", "ab123456", "AB123456"),
        ("RIB", "111222333344445555666677", "MA00 1112 2233 3344 4455 5566 6677"),
    ],
)
def test_meme_donnee_meme_code(type_donnee, ecriture_1, ecriture_2):
    cle = secrets.token_hex(32)
    code_1 = main.creer_code(type_donnee, ecriture_1, cle)
    code_2 = main.creer_code(type_donnee, ecriture_2, cle)
    assert code_1 == code_2


def test_deux_cles_donnent_deux_codes():
    # 20 numéros à la fois : un seul code de 6 caractères pourrait être égal par hasard.
    numeros = [f"06123456{n}" for n in range(10, 30)]
    cle_1, cle_2 = secrets.token_hex(32), secrets.token_hex(32)
    codes_1 = [main.creer_code("TEL", n, cle_1) for n in numeros]
    codes_2 = [main.creer_code("TEL", n, cle_2) for n in numeros]
    assert codes_1 != codes_2


@pytest.mark.parametrize("cle", [None, "", "x" * 31])
def test_cle_absente_ou_trop_courte(monkeypatch, cle):
    monkeypatch.delenv("MASQUE_SECRET")
    if cle is not None:
        monkeypatch.setenv("MASQUE_SECRET", cle)
    with pytest.raises(SystemExit, match="MASQUE_SECRET est obligatoire"):
        main.lire_secret()


def verifier_503():
    reponse = masquer("tel 0612345678")
    assert reponse.status_code == 503
    assert "indisponible" in reponse.json()["detail"]
    assert "0612345678" not in reponse.text


def test_detection_arretee(monkeypatch):
    def refuser(requete):
        raise httpx.ConnectError("connexion refusée")

    simuler_detection(monkeypatch, refuser)
    verifier_503()


def test_detection_trop_lente(monkeypatch):
    async def attendre(requete):
        await asyncio.sleep(10)

    assert main.DELAI_MAX == 2
    monkeypatch.setattr(main, "DELAI_MAX", 0.1)  # pour ne pas ralentir les tests
    simuler_detection(monkeypatch, attendre)
    verifier_503()


@pytest.mark.parametrize(
    "mauvaise_reponse",
    [
        httpx.Response(500),
        httpx.Response(422, json={"detail": "erreur"}),
        httpx.Response(200, text="pas du JSON"),
        httpx.Response(200, json={}),
    ],
)
def test_detection_en_erreur(monkeypatch, mauvaise_reponse):
    simuler_detection(monkeypatch, lambda requete: mauvaise_reponse)
    verifier_503()


@pytest.mark.parametrize("texte", ["", "   ", "a" * (main.TEXTE_MAX + 1)])
def test_texte_vide_ou_trop_long(texte):
    reponse = masquer(texte)
    assert reponse.status_code == 422
    assert "caractères" in reponse.json()["detail"]


def test_config():
    reponse = client.get("/api/config")
    assert reponse.status_code == 200
    assert reponse.json() == {"texte_max": main.TEXTE_MAX}


def test_health_sans_detection(monkeypatch):
    def interdit(requete):
        raise AssertionError("health ne doit pas appeler detection-service")

    simuler_detection(monkeypatch, interdit)
    reponse = client.get("/health")
    assert reponse.status_code == 200
    assert reponse.json() == {"status": "ok"}


def test_metrics(monkeypatch):
    repondre(monkeypatch)
    masquer("bonjour")

    def panne(requete):
        raise RuntimeError("panne de test")

    simuler_detection(monkeypatch, panne)
    assert masquer("bonjour").status_code == 500

    texte = client.get("/metrics").text
    debut = "http_request_duration_seconds_count"
    assert f'{debut}{{method="POST",route="/api/masquer",status="200"}}' in texte
    assert f'{debut}{{method="POST",route="/api/masquer",status="500"}}' in texte
