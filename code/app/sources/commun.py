"""Outils partagés par les sources : clé API, erreurs, géocodage."""

import os

import requests

from app.profil import CODE


class ErreurSource(Exception):
    """Une source en panne n'arrête pas les autres : le message est montré à l'utilisateur."""


def cle_api(nom: str) -> str:
    """Lit une clé dans les variables d'environnement, sinon dans .env (hors git)."""
    if os.environ.get(nom):
        return os.environ[nom]
    env = CODE / ".env"
    if env.exists():
        for ligne in env.read_text(encoding="utf-8").splitlines():
            cle, _, valeur = ligne.partition("=")
            valeur = valeur.strip().strip('"')
            if cle.strip() == nom and valeur and valeur != "colle_ta_cle_ici":  # le texte du fichier d'exemple
                return valeur
    raise ErreurSource(f"Clé {nom} absente : crée-la gratuitement sur https://api.apprentissage.beta.gouv.fr "
                       f"(Mon compte > clés d'API), puis colle-la dans {CODE / '.env'} après {nom}=.")


def geocoder(ville: str) -> tuple[float, float]:
    """Ville -> (latitude, longitude) avec l'API officielle geo.api.gouv.fr (gratuite, sans clé)."""
    reponse = requests.get(
        "https://geo.api.gouv.fr/communes",
        params={"nom": ville, "fields": "centre", "boost": "population", "limit": 1},
        timeout=15,
    )
    reponse.raise_for_status()
    communes = reponse.json()
    if not communes:
        raise ErreurSource(f"Ville introuvable : {ville}")
    lon, lat = communes[0]["centre"]["coordinates"]
    return lat, lon
