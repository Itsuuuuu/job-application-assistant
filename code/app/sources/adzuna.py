"""API Adzuna : offres de nombreux sites d'emploi (agrégateur), dont des stages et des CDI.

Doc : https://developer.adzuna.com (vérifiée le 2026-10-17). Clé gratuite (ADZUNA_APP_ID, ADZUNA_APP_KEY),
usage personnel permis. Limites : 25 appels/min, 250/jour, 1 000/semaine, 2 500/mois : une recherche fait
au plus un appel par type de contrat coché (3 au maximum).
Conditions : chaque annonce affichée porte la mention « Adzuna » avec un lien vers le site (fait dans l'interface).
"""

from datetime import datetime

from app.offres import Offre, nettoyer
from app.sources.commun import ErreurSource, appeler, cle_facultative, contrat_du_texte

NOM = "adzuna"
LIBELLE = "Adzuna"
DESCRIPTION = "Offres de stage, d'alternance et de CDI reprises de nombreux sites d'emploi."
CONTRATS = {"stage", "alternance", "cdi"}
CLES = {"ADZUNA_APP_ID": "App ID", "ADZUNA_APP_KEY": "App key"}
INSCRIPTION = "https://developer.adzuna.com/signup"
ESSENTIELLE = False
URL = "https://api.adzuna.com/v1/api/jobs/fr/search/1"
SITE = "https://www.adzuna.fr"

# Ce qui s'ajoute aux mots du sujet pour chaque contrat (Adzuna ne connaît ni « stage » ni « alternance » en filtre).
REQUETES = {
    "stage": {"what_and": "stage"},
    "alternance": {"what_and": "alternance"},
    "cdi": {"permanent": 1, "what_exclude": "stage alternance apprentissage"},
}


def configuree() -> bool:
    return all(cle_facultative(nom) for nom in CLES)


def _cles() -> dict:
    return {"app_id": cle_facultative("ADZUNA_APP_ID"), "app_key": cle_facultative("ADZUNA_APP_KEY")}


def tester(cles: dict) -> tuple[bool, str]:
    try:
        appeler("GET", URL, LIBELLE, params={"app_id": cles["ADZUNA_APP_ID"], "app_key": cles["ADZUNA_APP_KEY"],
                                             "what": "informatique", "results_per_page": 1})
    except ErreurSource as e:
        return False, str(e)
    return True, "Clés valides."


def mots_du_sujet(parametres) -> str:
    """Les mots cherchés : mots-clés et domaines saisis, sinon les orientations du profil."""
    mots = [m.strip() for m in parametres.mots_cles.split(",") if m.strip()] + list(parametres.domaines)
    if not mots:
        try:
            from app.profil import charger_profil

            mots = [m for angle in charger_profil().recherche.angles for m in angle.mots][:15]
        except (ValueError, OSError):
            mots = []
    return " ".join(dict.fromkeys(mots))


def convertir(annonce: dict, contrat: str) -> Offre:
    date = None
    if annonce.get("created"):
        try:
            date = datetime.fromisoformat(annonce["created"].replace("Z", "+00:00")).date()
        except ValueError:
            pass
    titre = nettoyer(annonce.get("title") or "")
    return Offre(
        id=f"{NOM}:{annonce['id']}",
        source=NOM,
        titre=titre,
        entreprise=nettoyer((annonce.get("company") or {}).get("display_name") or "Entreprise non précisée"),
        ville=nettoyer((annonce.get("location") or {}).get("display_name") or ""),
        contrat=contrat_du_texte(titre, contrat),
        url=annonce.get("redirect_url") or "",
        description=nettoyer(annonce.get("description") or ""),
        lat=annonce.get("latitude"),
        lon=annonce.get("longitude"),
        date_publication=date,
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list]:
    sujet = mots_du_sujet(parametres)
    if not sujet:
        raise ErreurSource("Adzuna : indique des mots-clés ou un domaine pour chercher (sinon trop d'offres sans rapport).")
    offres, vues = [], set()
    for contrat in [c for c in parametres.types_contrat if c in REQUETES]:
        params = {**_cles(), "what_or": sujet, "where": parametres.ville, "distance": parametres.rayon_km,
                  "max_days_old": parametres.age_max_jours, "results_per_page": 50, "content-type": "application/json",
                  **REQUETES[contrat]}
        for annonce in appeler("GET", URL, LIBELLE, params=params).json().get("results") or []:
            if annonce.get("id") not in vues:
                vues.add(annonce.get("id"))
                offres.append(convertir(annonce, contrat))
    return offres, []
