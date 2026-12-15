"""Outils partagés par les sources : clés (trousseau du système), erreurs, réponses HTTP, géocodage."""

import gzip
import json
import os
import re
import time
from functools import lru_cache

import keyring
import requests
from keyring.errors import KeyringError

from app.offres import normaliser
from app.profil import CODE, DONNEES


class ErreurSource(Exception):
    """Une source en panne n'arrête pas les autres : le message est montré à l'utilisateur."""


SERVICE_CLES = "assistant-candidature-cles"  # trousseau du système : une entrée par clé (LBA_API_KEY, ADZUNA_APP_KEY…)


def enregistrer_cle(nom: str, valeur: str) -> None:
    """Range une clé de source dans le trousseau du système (jamais dans un fichier ni dans git)."""
    try:
        keyring.set_password(SERVICE_CLES, nom, valeur)
    except KeyringError as e:
        raise ErreurSource(f"Impossible de ranger la clé dans le trousseau du système : {e}") from e


def _migrer_env() -> None:
    """Ancienne version : les clés étaient dans code/.env, en clair. Elles passent au trousseau, puis le fichier disparaît."""
    env = CODE / ".env"
    if not env.exists():
        return
    restantes = []
    for ligne in env.read_text(encoding="utf-8").splitlines():
        cle, _, valeur = ligne.partition("=")
        valeur = valeur.strip().strip('"')
        if cle.strip() and valeur and valeur != "colle_ta_cle_ici":
            try:
                enregistrer_cle(cle.strip(), valeur)
                continue
            except ErreurSource:
                pass
        if ligne.strip():
            restantes.append(ligne)
    if restantes:  # trousseau indisponible : on garde ce qui n'a pas pu être rangé
        env.write_text("\n".join(restantes) + "\n", encoding="utf-8")
    else:
        env.unlink()


def cle_facultative(nom: str) -> str | None:
    """Une clé de source : variable d'environnement (pour un serveur), sinon le trousseau du système. None si absente."""
    if os.environ.get(nom):
        return os.environ[nom]
    _migrer_env()
    try:
        return keyring.get_password(SERVICE_CLES, nom) or None
    except KeyringError:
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


def mots_du_sujet(parametres) -> str:
    """Les mots cherchés : mots-clés et domaines saisis, sinon les orientations du profil."""
    mots = [m.strip() for m in parametres.mots_cles.split(",") if m.strip()] + domaines_en_mots(parametres.domaines)
    if not mots:
        try:
            from app.profil import charger_profil

            mots = [m for angle in charger_profil().recherche.angles for m in angle.mots][:15]
        except (ValueError, OSError):
            mots = []
    return " ".join(dict.fromkeys(mots))


# Domaines proposés par l'écran de recherche dont le libellé n'est jamais écrit tel quel dans une offre
# (« Systèmes et Linux » : 0 offre de la fonction publique sur 17 000) : remplacés par les mots qu'on y trouve.
MOTS_DES_DOMAINES = {
    "systemes et linux": ["systèmes", "système", "linux", "administrateur systèmes"],
    "cloud et devops": ["cloud", "devops", "docker", "kubernetes"],
    "support et infrastructure": ["support informatique", "technicien informatique", "infrastructure", "helpdesk"],
    "developpement logiciel": ["développeur", "développement logiciel", "logiciel"],
    "developpement web": ["développeur web", "développement web"],
    "donnees et ia": ["données", "data", "intelligence artificielle", "IA"],
    "bases de donnees": ["base de données", "bases de données", "SQL"],
    "systemes embarques": ["embarqué", "systèmes embarqués"],
}


def domaines_en_mots(domaines: list[str]) -> list[str]:
    """« Systèmes et Linux » -> ["systèmes", "système", "linux", …] ; un domaine inconnu est gardé tel quel."""
    return list(dict.fromkeys(m for d in domaines for m in MOTS_DES_DOMAINES.get(normaliser(d), [d])))


def liste_du_sujet(parametres) -> list[str]:
    """Les mots du sujet, un par élément (mots-clés et domaines gardent leurs espaces : « cybersécurité », « réseaux »)."""
    mots = [m.strip() for m in parametres.mots_cles.split(",") if m.strip()] + domaines_en_mots(parametres.domaines)
    return mots or mots_du_sujet(parametres).split()


# Pour les sites en anglais (Himalayas, Remotive) : les mots courants du sujet, traduits (clé sans accents).
ANGLAIS = {
    "reseau": ["network"], "reseaux": ["network"], "cybersecurite": ["security", "cybersecurity"],
    "securite": ["security"], "systeme": ["system administrator"], "systemes": ["system administrator", "sysadmin"],
    "administrateur": ["administrator"], "administration": ["administrator"], "developpement": ["developer"],
    "developpeur": ["developer"], "logiciel": ["software"], "donnees": ["data"], "base de donnees": ["database"],
    "informatique": ["IT"], "technicien": ["technician"], "supervision": ["monitoring"], "infrastructure": ["infrastructure"],
    "intelligence artificielle": ["AI"], "ia": ["AI"], "embarque": ["embedded"], "telecom": ["telecom"],
    "developpement web": ["web developer"], "support": ["support"], "cloud": ["cloud"], "devops": ["devops"],
}


def mots_en_anglais(mots: list[str]) -> list[str]:
    """« Réseaux, Cybersécurité » -> ["network", "security", "cybersecurity"] ; un mot inconnu est gardé tel quel."""
    resultat = []
    for mot in mots:
        cle = normaliser(mot)
        resultat += ANGLAIS.get(cle) or [w for p in cle.split() for w in ANGLAIS.get(p, [])] or [mot]
    return list(dict.fromkeys(resultat))


def correspond_au_sujet(texte: str, mots: list[str]) -> bool:
    """Le texte contient-il au moins un des mots du sujet (sans accents ni majuscules, mot entier) ?"""
    texte = f" {normaliser(texte)} "
    return any(f" {normaliser(m)} " in texte for m in mots if normaliser(m))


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


COMMUNES = DONNEES / "communes.json.gz"  # données publiques (pas personnelles) : non chiffré, comme fonction_publique
DUREE_COMMUNES = 30 * 24 * 3600


_TABLE: dict = {}  # la liste chargée, ou l'heure du dernier échec (on ne retente pas à chaque offre)


def _table() -> tuple[dict, dict] | None:
    """La liste des communes, chargée une fois ; après un échec réseau, retentée 5 minutes plus tard (pas jamais)."""
    if "liste" in _TABLE:
        return _TABLE["liste"]
    if time.time() - _TABLE.get("echec", 0) < 300:
        return None
    for essai in range(2):  # une panne passagère du site de l'État ne doit pas ralentir toute la recherche
        liste = _charger_table()
        if liste:
            _TABLE.clear()
            _TABLE["liste"] = liste
            return liste
        time.sleep(1 + essai)
    _TABLE["echec"] = time.time()
    return None


def _charger_table() -> tuple[dict, dict] | None:
    """Toutes les communes en un seul téléchargement (geo.api.gouv.fr, ~4 Mo, gardé 30 jours).

    Situer des centaines d'offres (Fonction publique, pages carrières) sans une requête chacune : avant, 300 codes
    postaux = 300 requêtes, plusieurs minutes. Renvoie (code postal -> coordonnées, nom -> coordonnées), la commune
    la plus peuplée d'abord. None si le réseau manque : on revient aux requêtes une par une.
    """
    try:
        if COMMUNES.exists() and time.time() - COMMUNES.stat().st_mtime < DUREE_COMMUNES:
            communes = json.loads(gzip.decompress(COMMUNES.read_bytes()))
        else:
            reponse = requests.get("https://geo.api.gouv.fr/communes",
                                   params={"fields": "nom,codesPostaux,centre,population"}, timeout=60)
            reponse.raise_for_status()
            communes = reponse.json()
            COMMUNES.parent.mkdir(parents=True, exist_ok=True)
            COMMUNES.write_bytes(gzip.compress(json.dumps(communes, ensure_ascii=False).encode()))
    except (requests.RequestException, ValueError, OSError):
        return None
    par_code, par_nom = {}, {}
    for commune in sorted(communes, key=lambda c: -(c.get("population") or 0)):
        if not commune.get("centre"):
            continue
        lon, lat = commune["centre"]["coordinates"]
        for code in commune.get("codesPostaux") or []:
            par_code.setdefault(code, (lat, lon))
        par_nom.setdefault(normaliser(commune["nom"]), (lat, lon))
    return par_code, par_nom


@lru_cache(maxsize=512)
def commune_exacte(nom: str) -> tuple[float, float] | None:
    """Coordonnées d'une commune française dont le nom correspond exactement (« London » ne donne rien).

    Sert aux offres des pages carrières, qui ne donnent qu'un lieu en texte. None si inconnu ou réseau absent.
    """
    if table := _table():
        return table[1].get(normaliser(nom))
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


@lru_cache(maxsize=4096)
def commune_par_code_postal(code_postal: str) -> tuple[float, float] | None:
    """Coordonnées de la commune principale d'un code postal (geo.api.gouv.fr, officiel, sans clé). None si inconnu."""
    if table := _table():
        return table[0].get(code_postal)
    try:
        reponse = requests.get("https://geo.api.gouv.fr/communes",
                               params={"codePostal": code_postal, "fields": "centre", "limit": 1}, timeout=15)
        reponse.raise_for_status()
        communes = reponse.json()
    except (requests.RequestException, ValueError):
        return None
    if not communes:
        return None
    lon, lat = communes[0]["centre"]["coordinates"]
    return lat, lon
