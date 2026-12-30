"""pytest lit ce fichier en premier : il crée une clé aléatoire avant d'importer main."""

import os
import secrets

os.environ["MASQUE_SECRET"] = secrets.token_hex(32)
