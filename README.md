# MasqueData

MasqueData remplace les données personnelles d'un texte par des codes, avant de le partager.

Exemple : `tel 0612345678` devient `tel [TEL_83aacd]` (le code dépend de la clé secrète).

## Architecture

```text
Navigateur -> frontend (5173) -> masquage-service (8001) -> detection-service (8002)
```

| Dossier | Rôle |
| --- | --- |
| `frontend/` | Page web en React, TypeScript et Vite. Appelle seulement `/api`. |
| `masquage-service/` | Reçoit le texte et crée les codes. Seul service qui possède la clé secrète. |
| `detection-service/` | Trouve les données avec des expressions régulières. Ne connaît pas la clé. |

## Installation (une seule fois)

Il faut Python 3.13 et Node.js. Dans PowerShell, à la racine du projet :

```powershell
py -3.13 -m venv detection-service\.venv
detection-service\.venv\Scripts\python.exe -m pip install -r detection-service\requirements.txt

py -3.13 -m venv masquage-service\.venv
masquage-service\.venv\Scripts\python.exe -m pip install -r masquage-service\requirements.txt

cd frontend
npm ci
```

## Lancement

Ouvrir trois fenêtres PowerShell à la racine du projet.

Fenêtre 1, detection-service :

```powershell
cd detection-service
.venv\Scripts\python.exe -m uvicorn main:app --port 8002
```

Fenêtre 2, masquage-service, avec une clé aléatoire créée au moment du lancement :

```powershell
cd masquage-service
$env:MASQUE_SECRET = py -3.13 -c "import secrets; print(secrets.token_hex(32))"
.venv\Scripts\python.exe -m uvicorn main:app --port 8001
```

Fenêtre 3, frontend :

```powershell
cd frontend
npm run dev
```

Ouvrir ensuite http://localhost:5173. `Ctrl+C` arrête chaque partie.

Une nouvelle clé donne de nouveaux codes. Pour garder les mêmes codes, il faut réutiliser la même
clé. Ne jamais l'écrire dans le code.

## Tests

```powershell
cd detection-service
.venv\Scripts\python.exe -m pytest
```

```powershell
cd masquage-service
.venv\Scripts\python.exe -m pytest
```

```powershell
cd frontend
npm test
```

## Variables d'environnement

| Variable | Service | Valeur par défaut | Rôle |
| --- | --- | --- | --- |
| `MASQUE_SECRET` | masquage-service | aucune, obligatoire | Clé des codes, 32 caractères minimum. Sinon le service refuse de démarrer. |
| `DETECTION_URL` | masquage-service | `http://localhost:8002` | Adresse de detection-service. |
| `TEXTE_MAX` | les deux services Python | `5000` | Longueur maximale du texte. Mettre la même valeur dans les deux services. |

## Routes

| Service | Route | Réponse |
| --- | --- | --- |
| masquage | `GET /api/config` | `{"texte_max": 5000}` |
| masquage | `POST /api/masquer` | `{"texte": "tel [TEL_83aacd]", "compte": {"TEL": 1}}` |
| detection | `POST /detecter` | `{"donnees": [{"type": "TEL", "debut": 4, "fin": 14}]}` |
| les deux | `GET /health` | `{"status": "ok"}` |
| les deux | `GET /metrics` | Mesures au format Prometheus |

Les deux routes `POST` reçoivent `{"texte": "..."}`.

Erreurs :

- `422` : texte vide ou trop long.
- `503` : detection-service est arrêté, en erreur, ou ne répond pas en 2 secondes. Le texte non masqué
  n'est jamais renvoyé.

## Données reconnues

| Type | Formats |
| --- | --- |
| `EMAIL` | `nom@exemple.ma` |
| `TEL` | Numéros marocains en 05, 06, 07 ou 08, avec `0`, `+212`, `212` ou `00212`, collés ou séparés par espace, point ou tiret |
| `CIN` | 1 ou 2 lettres suivies de 5 ou 6 chiffres |
| `RIB` | 24 chiffres collés, groupés 3-3-16-2 ou par 4, avec ou sans préfixe IBAN `MAxx` |

## Limites

- Les noms, les adresses et les numéros étrangers ne sont pas reconnus. Il faut relire le texte avant
  de le partager.
- Une référence comme `AB12345` ressemble à une CIN : elle est masquée aussi.
- Une CIN écrite avec un espace (`AB 123456`) n'est pas reconnue.
- Le format est vérifié, mais pas l'existence de la donnée (la clé de contrôle du RIB, par exemple).
- Le code ne garde que 6 caractères : deux données différentes peuvent, rarement, avoir le même code.
- Un code ne permet pas de retrouver la donnée : le masquage est définitif.
