"""Himalayas : offres en télétravail, filtrées sur celles ouvertes aux candidats en France.

Doc : https://himalayas.app/api (vérifiée le 2026-10-18). API publique sans clé. Conditions (himalayas.app/terms#api) :
usage personnel permis ; postuler par le lien `applicationLink` fourni ; citer Himalayas avec un lien visible
(fait dans l'interface : « via Himalayas ») ; ne pas redistribuer les offres. Une requête par mot du sujet (traduit en anglais, 3 au plus) et par contrat.
"""

from datetime import datetime

from app.offres import Offre, nettoyer
from app.sources.commun import ErreurSource, appeler, contrat_du_texte, liste_du_sujet, mots_en_anglais

NOM = "himalayas"
LIBELLE = "Himalayas"
DESCRIPTION = "Offres en télétravail ouvertes aux candidats en France (surtout des CDI, quelques stages)."
CONTRATS = {"stage", "cdi"}
CLES: dict = {}
INSCRIPTION = None
ESSENTIELLE = False
SITE = "https://himalayas.app"
URL = "https://himalayas.app/jobs/api/search"
TYPES = {"stage": "Intern", "cdi": "Full Time"}
SENIORITES_EXCLUES = {"Senior", "Lead", "Manager", "Director", "Executive"}


def lieu_refuse(annonce: dict) -> str:
    """Raison d'écarter une offre réservée aux résidents d'autres pays (champ `locationRestrictions` de l'API ; vide :
    ouverte à tous). Le paramètre `country=France` de la recherche ne suffit pas : des offres réservées aux États-Unis
    reviennent quand même."""
    pays = annonce.get("locationRestrictions") or []
    if not pays or "France" in pays:
        return ""
    return f"réservée aux résidents de : {', '.join(pays[:4])}{'…' if len(pays) > 4 else ''}"


def configuree() -> bool:
    return True


def convertir(annonce: dict, contrat: str) -> Offre:
    seniorite = set(annonce.get("seniority") or [])
    date = None
    if str(annonce.get("pubDate") or "").isdigit():
        date = datetime.fromtimestamp(int(annonce["pubDate"])).date()
    titre = nettoyer(annonce.get("title") or "")
    return Offre(
        id=f"{NOM}:{annonce.get('guid') or annonce.get('applicationLink')}",
        source=NOM,
        titre=titre,
        entreprise=nettoyer(annonce.get("companyName") or "Entreprise non précisée"),
        ville="Télétravail (ouvert depuis la France)",
        contrat=contrat_du_texte(titre, contrat),
        url=annonce.get("applicationLink") or annonce.get("guid") or "",  # conditions : postuler par ce lien
        description=nettoyer(annonce.get("description") or annonce.get("excerpt") or ""),
        date_publication=date,
        ecart=lieu_refuse(annonce) or ("poste senior ou de direction" if seniorite & SENIORITES_EXCLUES else ""),
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list]:
    """Site en anglais : une requête par mot du sujet traduit (3 au plus) et par contrat, 20 offres chacune."""
    mots = mots_en_anglais(liste_du_sujet(parametres))[:3]
    if not mots:
        raise ErreurSource("Himalayas : indique des mots-clés ou un domaine pour chercher.")
    offres, vues = [], set()
    for contrat in [c for c in parametres.types_contrat if c in TYPES]:
        for mot in mots:
            reponse = appeler("GET", URL, LIBELLE, params={"q": mot, "country": "France", "employment_type": TYPES[contrat],
                                                           "sort": "recent", "limit": 20})
            for annonce in reponse.json().get("jobs") or []:
                offre = convertir(annonce, contrat)
                if offre.id not in vues:
                    vues.add(offre.id)
                    offres.append(offre)
    return offres, []
