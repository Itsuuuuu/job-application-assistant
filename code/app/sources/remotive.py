"""Remotive : offres en télétravail (surtout tech), gardées seulement si ouvertes depuis la France ou l'Europe.

Doc : https://github.com/remotive-com/remote-jobs-api (vérifiée le 2026-10-18). API publique sans clé. Conditions :
citer Remotive et renvoyer vers le lien de l'offre sur Remotive (fait : « via Remotive », lien `url`) ; pas plus de
4 appels par jour conseillés (réponse gardée 6 heures dans code/donnees/), offres publiées avec 24 h de décalage.
"""

import json
import re
import time
from datetime import datetime

from app.offres import Offre, nettoyer
from app.profil import DONNEES
from app.sources.commun import ErreurSource, appeler, contrat_du_texte, correspond_au_sujet, liste_du_sujet, mots_en_anglais

NOM = "remotive"
LIBELLE = "Remotive"
DESCRIPTION = "Offres en télétravail (surtout tech) ouvertes depuis la France ou l'Europe."
CONTRATS = {"stage", "cdi"}
CLES: dict = {}
INSCRIPTION = None
ESSENTIELLE = False
SITE = "https://remotive.com"
URL = "https://remotive.com/api/remote-jobs"
CACHE = DONNEES / "remotive.json"
DUREE_CACHE = 6 * 3600  # 4 appels par jour au plus
LIEUX_OUVERTS = re.compile(r"france|europe|emea|\beu\b|worldwide|anywhere", re.I)
TYPES = {"internship": "stage", "full_time": "cdi", "contract": "cdd", "freelance": "cdd", "part_time": "cdd"}


def configuree() -> bool:
    return True


def annonces() -> list[dict]:
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < DUREE_CACHE:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    liste = appeler("GET", URL, LIBELLE, params={"limit": 500}).json().get("jobs") or []
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    return liste


def convertir(annonce: dict) -> Offre:
    lieu = annonce.get("candidate_required_location") or ""
    date = None
    try:
        date = datetime.fromisoformat(str(annonce.get("publication_date"))[:19]).date()
    except ValueError:
        pass
    titre = nettoyer(annonce.get("title") or "")
    return Offre(
        id=f"{NOM}:{annonce.get('id')}",
        source=NOM,
        titre=titre,
        entreprise=nettoyer(annonce.get("company_name") or "Entreprise non précisée"),
        ville=f"Télétravail ({lieu or 'lieu non précisé'})",
        contrat=contrat_du_texte(titre, TYPES.get(annonce.get("job_type") or "", "cdi")),
        url=annonce.get("url") or "",  # conditions : renvoyer vers l'offre sur Remotive
        description=nettoyer(annonce.get("description") or ""),
        date_publication=date,
        ecart="" if LIEUX_OUVERTS.search(lieu) else f"télétravail réservé à : {lieu or 'lieu non précisé'}",
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list]:
    mots = liste_du_sujet(parametres)
    mots = mots + mots_en_anglais(mots)  # site en anglais
    if not mots:
        raise ErreurSource("Remotive : indique des mots-clés ou un domaine pour chercher.")
    retenues = [a for a in annonces()
                if correspond_au_sujet(f"{a.get('title', '')} {a.get('category', '')} {' '.join(a.get('tags') or [])}", mots)]
    return [convertir(a) for a in retenues], []
