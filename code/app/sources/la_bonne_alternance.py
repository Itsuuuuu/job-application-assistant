"""API officielle La Bonne Alternance (offres d'alternance, toute la France).

Doc : https://api.apprentissage.beta.gouv.fr/fr/explorer/recherche-offre
Gratuite, usage non commercial, clé personnelle (LBA_API_KEY), 60 appels par minute.
Une recherche = un seul appel, qui renvoie à la fois :
- des offres publiées (jobs) ;
- des entreprises qui recrutent souvent des alternants sans offre publiée (recruiters),
  pour la catégorie à part « candidatures spontanées ».
"""

from datetime import date, datetime

import requests

from app.offres import Entreprise, Offre, nettoyer
from app.sources.commun import ErreurSource, cle_api, cle_facultative

URL = "https://api.apprentissage.beta.gouv.fr/api/job/v1/search"
NOM = "la_bonne_alternance"
LIBELLE = "La Bonne Alternance"
DESCRIPTION = "Offres d'alternance et entreprises qui recrutent des alternants (candidatures spontanées)."
CONTRATS = {"alternance"}
CLES = {"LBA_API_KEY": "Clé d'API"}
INSCRIPTION = "https://api.apprentissage.beta.gouv.fr/fr/compte/profil"
ESSENTIELLE = True  # sans elle, la recherche le signale à chaque fois
URL_TEST = "https://api.apprentissage.beta.gouv.fr/api/geographie/v1/departement"  # lecture seule


def configuree() -> bool:
    return cle_facultative("LBA_API_KEY") is not None


def tester(cles: dict) -> tuple[bool, str]:
    try:
        reponse = requests.get(URL_TEST, headers={"Authorization": f"Bearer {cles['LBA_API_KEY']}"}, timeout=20)
    except requests.RequestException as e:
        return False, f"Site injoignable : {e}"
    if reponse.status_code in (401, 403):
        return False, "Clé refusée : vérifie que tu l'as copiée en entier."
    return reponse.ok, "Clé valide." if reponse.ok else f"Réponse inattendue du site ({reponse.status_code})."


def _date(valeur: str | None) -> date | None:
    if not valeur:
        return None
    try:
        return datetime.fromisoformat(valeur.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def convertir(job: dict) -> Offre:
    """Une offre de l'API -> le format commun."""
    ident, lieu, offre = job["identifier"], job["workplace"], job["offer"]
    lat, lon = _point(lieu)
    return Offre(
        id=f"{NOM}:{ident.get('id') or ident['partner_job_id']}",
        source=NOM,
        titre=nettoyer(offre["title"]),
        entreprise=nettoyer(lieu.get("brand") or lieu.get("name") or lieu.get("legal_name") or "Entreprise non précisée"),
        ville=nettoyer((lieu.get("location") or {}).get("address") or ""),
        contrat="alternance",
        url=(job.get("apply") or {}).get("url") or "",
        description=nettoyer(offre.get("description") or ""),
        lat=lat,
        lon=lon,
        date_publication=_date((offre.get("publication") or {}).get("creation")),
        debut=((job.get("contract") or {}).get("start") or "")[:10],
        ouverte=offre.get("status", "Active") == "Active",
    )


def _point(lieu: dict) -> tuple[float | None, float | None]:
    point = (lieu.get("location") or {}).get("geopoint") or {}
    lon, lat = (point.get("coordinates") or [None, None])[:2]
    return lat, lon


def convertir_entreprise(recruteur: dict) -> Entreprise:
    """Un « recruteur potentiel » de l'API -> une entreprise pour candidature spontanée."""
    lieu = recruteur["workplace"]
    naf = (lieu.get("domain") or {}).get("naf") or {}
    lat, lon = _point(lieu)
    siret = lieu.get("siret")
    return Entreprise(
        id=f"siret:{siret}" if siret else f"{NOM}:{recruteur['identifier']['id']}",
        source=NOM,
        nom=nettoyer(lieu.get("brand") or lieu.get("name") or lieu.get("legal_name") or "Entreprise non précisée"),
        adresse=nettoyer((lieu.get("location") or {}).get("address") or ""),
        url=(recruteur.get("apply") or {}).get("url") or "",
        activite=f"{naf['label']} ({naf.get('code', '')})" if naf.get("label") else "",
        taille=lieu.get("size") or "",
        site=lieu.get("website") or "",
        lat=lat,
        lon=lon,
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list[Entreprise]]:
    """Renvoie (offres publiées, entreprises pour candidatures spontanées)."""
    if "alternance" not in parametres.types_contrat:
        return [], []
    params = {"latitude": lat, "longitude": lon, "radius": min(parametres.rayon_km, 200)}
    if parametres.romes:  # sinon : tous les métiers
        params["romes"] = parametres.romes
    if parametres.niveau_lba:
        params["target_diploma_level"] = parametres.niveau_lba
    try:
        reponse = requests.get(
            URL, params=params, headers={"Authorization": f"Bearer {cle_api('LBA_API_KEY')}"}, timeout=30
        )
    except requests.RequestException as e:
        raise ErreurSource(f"La Bonne Alternance injoignable : {e}") from e
    if reponse.status_code == 401:
        raise ErreurSource("La Bonne Alternance refuse la clé (401) : recolle-la dans Réglages > Configuration.")
    if reponse.status_code == 429:
        raise ErreurSource(f"La Bonne Alternance : quota atteint, réessaie dans {reponse.headers.get('retry-after', '?')} s.")
    if not reponse.ok:
        raise ErreurSource(f"La Bonne Alternance : erreur {reponse.status_code} ({reponse.text[:200]})")
    donnees = reponse.json()
    return ([convertir(job) for job in donnees.get("jobs", [])],
            [convertir_entreprise(r) for r in donnees.get("recruiters", [])])


def offre_ouverte(id_offre: str) -> bool | None:
    """Niveau 2 : l'offre est-elle toujours ouverte ? Un appel à l'API officielle, 0 token.

    True / False, ou None si on ne peut pas savoir (réseau, quota...) : dans ce cas on ne touche à rien.
    """
    try:
        reponse = requests.get(
            f"{URL.rsplit('/search', 1)[0]}/offer/{id_offre.removeprefix(NOM + ':')}",
            headers={"Authorization": f"Bearer {cle_api('LBA_API_KEY')}"}, timeout=30,
        )
    except (requests.RequestException, ErreurSource):
        return None
    if reponse.status_code == 404:
        return False
    if not reponse.ok:
        return None
    return (reponse.json().get("offer") or {}).get("status", "Active") == "Active"
