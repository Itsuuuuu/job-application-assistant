"""Outils partagés par les sources : clés (code/.env, hors git), erreurs, réponses HTTP, géocodage."""

import os
import re
from functools import lru_cache

import requests

from app.offres import normaliser
from app.profil import CODE


class ErreurSource(Exception):
    """Une source en panne n'arrête pas les autres : le message est montré à l'utilisateur."""


def cle_facultative(nom: str) -> str | None:
    """Lit une clé dans les variables d'environnement, sinon dans code/.env. None si elle n'y est pas."""
    if os.environ.get(nom):
        return os.environ[nom]
    env = CODE / ".env"
    if env.exists():
        for ligne in env.read_text(encoding="utf-8").splitlines():
            cle, _, valeur = ligne.partition("=")
            valeur = valeur.strip().strip('"')
            if cle.strip() == nom and valeur and valeur != "colle_ta_cle_ici":  # le texte du fichier d'exemple
                return valeur
    return None


def cle_api(nom: str) -> str:
    """Comme cle_facultative, mais une clé absente arrête la source avec un message clair."""
    valeur = cle_facultative(nom)
    if valeur is None:
        raise ErreurSource("Clé de recherche absente : va dans Réglages > Configuration et clique sur « Obtenir ma clé » "
                           "(gratuite, sur le site La Bonne Alternance).")
    return valeur


def verifier(reponse: requests.Response, libelle: str) -> requests.Response:
    """Traduit les erreurs HTTP courantes en messages lisibles."""
    if reponse.status_code in (401, 403):
        raise ErreurSource(f"{libelle} refuse la clé ({reponse.status_code}) : vérifie-la dans Réglages > Configuration, « Sources d'offres ».")
    if reponse.status_code == 429:
        raise ErreurSource(f"{libelle} : quota atteint, réessaie plus tard ({reponse.headers.get('retry-after', '?')} s).")
    if not reponse.ok:
        raise ErreurSource(f"{libelle} : erreur {reponse.status_code} ({reponse.text[:200]})")
    return reponse


def appeler(methode: str, url: str, libelle: str, **options) -> requests.Response:
    try:
        reponse = requests.request(methode, url, timeout=30, **options)
    except requests.RequestException as e:
        raise ErreurSource(f"{libelle} injoignable : {e}") from e
    return verifier(reponse, libelle)


def contrat_du_texte(titre: str, par_defaut: str) -> str:
    """Le contrat d'après l'intitulé (plus fiable que la requête), sinon celui de la requête."""
    titre = titre.lower()
    if re.search(r"\b(alternan\w*|apprenti\w*|contrat pro\w*)\b", titre):
        return "alternance"
    if re.search(r"\b(stage|stagiaire|intern|internship)\b", titre):
        return "stage"
    return par_defaut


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


@lru_cache(maxsize=512)
def commune_exacte(nom: str) -> tuple[float, float] | None:
    """Coordonnées d'une commune française dont le nom correspond exactement (« London » ne donne rien).

    Sert aux offres des pages carrières, qui ne donnent qu'un lieu en texte. None si inconnu ou réseau absent.
    """
    try:
        reponse = requests.get("https://geo.api.gouv.fr/communes",
                               params={"nom": nom, "fields": "nom,centre", "boost": "population", "limit": 5}, timeout=15)
        reponse.raise_for_status()
    except requests.RequestException:
        return None
    for commune in reponse.json():
        if normaliser(commune["nom"]) == normaliser(nom):
            lon, lat = commune["centre"]["coordinates"]
            return lat, lon
    return None
