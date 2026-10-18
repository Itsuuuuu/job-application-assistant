"""Offres de la fonction publique : jeu de données officiel « Les offres diffusées sur Choisir le Service Public ».

Source : https://www.data.gouv.fr/datasets/les-offres-diffusees-sur-choisir-le-service-public (DGAFP, vérifié le
2026-10-18). Licence Ouverte 2.0, mis à jour chaque semaine, sans clé. Un fichier CSV d'environ 120 Mo : il est
téléchargé au plus une fois par semaine, réduit aux offres encore publiées, et gardé dans code/donnees/ (hors git).
Pas de description complète dans le fichier : titre, métier, compétences attendues, lieu, catégorie... suffisent au tri ;
le lien mène à l'offre en ligne (choisirleservicepublic.gouv.fr/offre-emploi/reference-<référence>/).
"""

import csv
import gzip
import io
import json
import re
import time
from datetime import date, datetime

import requests

from app.offres import Offre, nettoyer
from app.profil import DONNEES
from app.sources.commun import (ErreurSource, commune_exacte, commune_par_code_postal, contrat_du_texte,
                                correspond_au_sujet, liste_du_sujet)

NOM = "fonction_publique"
LIBELLE = "Fonction publique (Choisir le Service Public)"
DESCRIPTION = "Offres de l'État, des collectivités et des hôpitaux (données publiques, mises à jour chaque semaine)."
CONTRATS = {"stage", "alternance", "cdi"}
CLES: dict = {}
INSCRIPTION = None
ESSENTIELLE = False
SITE = "https://choisirleservicepublic.gouv.fr"
JEU = "https://www.data.gouv.fr/api/1/datasets/les-offres-diffusees-sur-choisir-le-service-public/"
CACHE = DONNEES / "fonction_publique.json.gz"
DUREE_CACHE = 7 * 24 * 3600

COLONNES = {  # nom dans le fichier -> nom court gardé dans le cache
    "Référence": "ref", "Intitulé du poste": "titre", "Organisme de rattachement": "organisme", "Employeur": "employeur",
    "Versant": "versant", "Métier": "metier", "Spécialisation": "specialisation", "Lieu d'affectation": "lieu",
    "Localisation du poste": "localisation", "Nature de l'emploi": "nature", "Nature de contrat": "nature_contrat",
    "Durée du contrat": "duree", "Catégorie": "categorie", "Niveau d'études": "etudes", "Télétravail": "teletravail",
    "Compétences attendues": "competences", "Date de première publication": "publie_le",
    "Date de fin de publication par défaut": "fin",
}


def configuree() -> bool:
    return True  # données publiques, sans clé


def _date(texte: str) -> date | None:
    try:
        return datetime.strptime(texte.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def url_du_fichier() -> str:
    """Le CSV le plus récent du jeu de données (l'adresse change chaque semaine)."""
    try:
        ressources = requests.get(JEU, timeout=30).json()["resources"]
    except (requests.RequestException, ValueError, KeyError) as e:
        raise ErreurSource(f"Fonction publique : data.gouv.fr injoignable ({e}).") from e
    csvs = [r for r in ressources if r.get("format") == "csv" and "offres" in r.get("title", "")]
    if not csvs:
        raise ErreurSource("Fonction publique : fichier des offres introuvable sur data.gouv.fr.")
    return max(csvs, key=lambda r: r.get("last_modified", ""))["url"]


def telecharger(aujourd_hui: date | None = None) -> list[dict]:
    """Lit le CSV en flux (sans tout charger en mémoire) et garde seulement les offres encore publiées."""
    aujourd_hui = aujourd_hui or date.today()
    try:
        reponse = requests.get(url_du_fichier(), stream=True, timeout=120)
        reponse.raise_for_status()
    except requests.RequestException as e:
        raise ErreurSource(f"Fonction publique : téléchargement impossible ({e}).") from e
    reponse.raw.decode_content = True
    lecteur = csv.DictReader(io.TextIOWrapper(reponse.raw, encoding="utf-8-sig", newline=""), delimiter=";")
    offres = []
    for ligne in lecteur:
        fin = _date(ligne.get("Date de fin de publication par défaut") or "")
        if fin and fin >= aujourd_hui:
            offres.append({court: (ligne.get(long) or "").strip() for long, court in COLONNES.items()})
    return offres


def offres_publiees() -> list[dict]:
    """Le cache de la semaine, refait s'il a plus de 7 jours."""
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < DUREE_CACHE:
        return json.loads(gzip.decompress(CACHE.read_bytes()))
    offres = telecharger()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(gzip.compress(json.dumps(offres, ensure_ascii=False).encode()))
    return offres


def contrat(ligne: dict) -> str:
    texte = " ".join((ligne["nature"], ligne["nature_contrat"], ligne["duree"])).lower()
    if re.search(r"apprenti|alternan", f"{texte} {ligne['titre'].lower()}"):
        return "alternance"
    par_defaut = "cdd" if re.search(r"\bcdd\b|contrat de projet|vacataire", texte) else "cdi"
    return contrat_du_texte(ligne["titre"], par_defaut)  # « stage » dans l'intitulé : stage


CODE_POSTAL = re.compile(r"\b(\d{2}) ?(\d{3})\b([^,;:()]*)")


def situer(ligne: dict) -> tuple[float, float] | None:
    """Le code postal du lieu ; sinon (CEDEX, code inconnu) la ville qui le suit ; sinon la ville de « Paris (75) »."""
    for texte in (ligne["lieu"], ligne["localisation"]):
        trouve = CODE_POSTAL.search(texte)
        if trouve:
            coordonnees = commune_par_code_postal(trouve.group(1) + trouve.group(2))
            ville = re.sub(r"\bcedex\b.*", "", trouve.group(3), flags=re.I).strip(" -")
            coordonnees = coordonnees or (commune_exacte(ville) if ville else None)
            if coordonnees:
                return coordonnees
    for nom in (ligne["lieu"].split(":")[-1].strip(), ligne["localisation"].split("(")[0].strip()):
        coordonnees = commune_exacte(nom) if nom and len(nom) < 40 else None  # un nom de ville, pas une adresse
        if coordonnees:
            return coordonnees
    return None


def convertir(ligne: dict) -> Offre:
    coordonnees = situer(ligne)
    details = [f"{nom} : {ligne[cle]}" for nom, cle in (
        ("Métier", "metier"), ("Spécialisation", "specialisation"), ("Versant", "versant"), ("Catégorie", "categorie"),
        ("Nature de l'emploi", "nature"), ("Niveau d'études", "etudes"), ("Télétravail", "teletravail"),
        ("Compétences attendues", "competences")) if ligne[cle]]
    return Offre(
        id=f"{NOM}:{ligne['ref']}",
        source=NOM,
        titre=nettoyer(ligne["titre"]),
        entreprise=nettoyer(ligne["employeur"] or ligne["organisme"] or "Employeur public"),
        ville=nettoyer(ligne["lieu"] or ligne["localisation"]),
        contrat=contrat(ligne),
        url=f"{SITE}/offre-emploi/reference-{ligne['ref']}/",
        description=nettoyer(". ".join(details)),
        lat=coordonnees[0] if coordonnees else None,
        lon=coordonnees[1] if coordonnees else None,
        # pas de date : une offre encore dans le fichier est encore publiée, même si elle date de plus de 45 jours
        ecart="" if coordonnees else f"lieu non situé ({ligne['lieu'] or ligne['localisation']})",
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list]:
    mots = liste_du_sujet(parametres)
    if not mots:
        raise ErreurSource("Fonction publique : indique des mots-clés ou un domaine (sinon des milliers d'offres).")
    # D'abord le sujet (0 token, sans réseau), ensuite seulement le lieu : peu de codes postaux à situer.
    retenues = [l for l in offres_publiees()
                if correspond_au_sujet(" ".join((l["titre"], l["metier"], l["specialisation"], l["competences"])), mots)]
    return [convertir(l) for l in retenues], []
