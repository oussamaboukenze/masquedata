# Image de base : Linux léger avec Python 3.13
FROM python:3.13-slim

# Dossier de travail dans l'image
WORKDIR /app

# Les dépendances d'abord : Docker les garde en cache si elles ne changent pas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Puis le code
COPY main.py .

# Ne pas lancer le service en administrateur (root)
USER 1000

EXPOSE 8001

# 0.0.0.0 : accepte les appels qui viennent des autres conteneurs
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
