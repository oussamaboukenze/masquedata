"""detection-service : trouve les données personnelles dans un texte."""

import os
import re
import time

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest
from pydantic import BaseModel, Field

TEXTE_MAX = int(os.environ.get("TEXTE_MAX", "5000"))

# Séparateur : espace (normal ou insécable), point ou tiret.
SEP = r"[ \u00a0\u202f.-]"

# L'ordre compte : si deux données se chevauchent, la première de la liste gagne.
REGEX = {
    "EMAIL": re.compile(r"(?<![\w.%+-])[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}"),
    "RIB": re.compile(
        rf"(?<![0-9])(?:[Mm][Aa][0-9]{{2}}{SEP}?)?"  # préfixe IBAN facultatif
        rf"(?:[0-9]{{24}}"  # 24 chiffres collés
        rf"|[0-9]{{3}}{SEP}[0-9]{{3}}{SEP}[0-9]{{16}}{SEP}[0-9]{{2}}"  # 3-3-16-2
        rf"|[0-9]{{4}}(?:{SEP}[0-9]{{4}}){{5}})"  # 6 groupes de 4
        rf"(?![0-9])"
    ),
    "TEL": re.compile(
        rf"(?<![0-9])(?:\+212|00212|212|0){SEP}?[5-8](?:{SEP}?[0-9]){{8}}(?![0-9])"
    ),
    "CIN": re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,2}[0-9]{5,6}(?![A-Za-z0-9])"),
}

DUREE = Histogram(
    "http_request_duration_seconds",
    "Durée des requêtes HTTP en secondes",
    ["method", "route", "status"],
)

app = FastAPI(title="detection-service")


class Demande(BaseModel):
    # pattern \S : au moins un caractère qui n'est pas un espace.
    texte: str = Field(min_length=1, max_length=TEXTE_MAX, pattern=r"\S")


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


def trouver_donnees(texte: str) -> list[dict]:
    donnees = []
    for type_donnee, regex in REGEX.items():
        for m in regex.finditer(texte):
            libre = all(m.end() <= d["debut"] or m.start() >= d["fin"] for d in donnees)
            if libre:
                donnees.append({"type": type_donnee, "debut": m.start(), "fin": m.end()})
    return sorted(donnees, key=lambda d: d["debut"])


@app.post("/detecter")
def detecter(demande: Demande):
    return {"donnees": trouver_donnees(demande.texte)}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
