"""masquage-service : remplace les données personnelles par des codes."""

import asyncio
import hashlib
import hmac
import os
import re
import time
from collections import Counter

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest
from pydantic import BaseModel, Field


def lire_secret() -> str:
    """Lit la clé secrète. Sans clé valable, le service s'arrête."""
    secret = os.environ.get("MASQUE_SECRET", "")
    if len(secret) < 32:
        raise SystemExit("ERREUR : MASQUE_SECRET est obligatoire (32 caractères minimum).")
    return secret


SECRET = lire_secret()
DETECTION_URL = os.environ.get("DETECTION_URL", "http://localhost:8002")
TEXTE_MAX = int(os.environ.get("TEXTE_MAX", "5000"))
DELAI_MAX = 2  # secondes

DUREE = Histogram(
    "http_request_duration_seconds",
    "Durée des requêtes HTTP en secondes",
    ["method", "route", "status"],
)

app = FastAPI(title="masquage-service")
client_http = httpx.AsyncClient()


class Demande(BaseModel):
    # pattern \S : au moins un caractère qui n'est pas un espace.
    texte: str = Field(min_length=1, max_length=TEXTE_MAX, pattern=r"\S")


class Donnee(BaseModel):
    type: str
    debut: int
    fin: int


class Detection(BaseModel):
    donnees: list[Donnee]


@app.middleware("http")
async def mesurer(request: Request, call_next):
    """Mesure la durée de chaque requête, même quand elle finit en erreur 500."""
    debut = time.perf_counter()
    status = 500
    try:
        reponse = await call_next(request)
        status = reponse.status_code
        return reponse
    finally:
        route = request.scope.get("route")
        chemin = route.path if route else "inconnue"
        DUREE.labels(request.method, chemin, status).observe(time.perf_counter() - debut)


@app.exception_handler(RequestValidationError)
async def texte_invalide(request: Request, erreur: RequestValidationError):
    """Erreur 422 simple : la réponse par défaut de FastAPI répète le texte reçu."""
    message = f"Le texte doit contenir entre 1 et {TEXTE_MAX} caractères."
    return JSONResponse({"detail": message}, status_code=422)


async def appeler_detection(texte: str) -> list[Donnee]:
    """Demande les données à detection-service. Au moindre problème : erreur 503."""
    try:
        async with asyncio.timeout(DELAI_MAX):
            reponse = await client_http.post(f"{DETECTION_URL}/detecter", json={"texte": texte})
        reponse.raise_for_status()
        return Detection.model_validate(reponse.json()).donnees
    except (TimeoutError, httpx.HTTPError, ValueError):
        raise HTTPException(
            503, "Le service de détection est indisponible. Le texte n'a pas été masqué."
        ) from None


def normaliser(type_donnee: str, valeur: str) -> str:
    """Donne la même écriture à une même donnée, pour obtenir le même code."""
    if type_donnee == "EMAIL":
        return valeur.lower()
    if type_donnee == "CIN":
        return valeur.upper()
    chiffres = re.sub(r"[^0-9]", "", valeur)
    if type_donnee == "TEL":
        return chiffres[-9:]  # sans 0, 212 ou 00212
    return chiffres[-24:]  # RIB sans le préfixe IBAN


def creer_code(type_donnee: str, valeur: str, secret: str) -> str:
    message = f"{type_donnee}:{normaliser(type_donnee, valeur)}"
    empreinte = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return f"[{type_donnee}_{empreinte[:6]}]"


@app.get("/api/config")
def config():
    return {"texte_max": TEXTE_MAX}


@app.post("/api/masquer")
async def masquer(demande: Demande):
    texte = demande.texte
    donnees = await appeler_detection(texte)
    # On remplace de la fin vers le début pour ne pas décaler les positions.
    for d in reversed(donnees):
        code = creer_code(d.type, texte[d.debut : d.fin], SECRET)
        texte = texte[: d.debut] + code + texte[d.fin :]
    return {"texte": texte, "compte": Counter(d.type for d in donnees)}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
