"""API officielle La Bonne Alternance (offres d'alternance, toute la France).

Doc : https://api.apprentissage.beta.gouv.fr/fr/explorer/recherche-offre
Gratuite, usage non commercial, clé personnelle (LBA_API_KEY), 60 appels par minute.
Une recherche = un seul appel.
"""

from datetime import date, datetime

import requests

from app.offres import Offre, nettoyer
from app.sources.commun import ErreurSource, cle_api

URL = "https://api.apprentissage.beta.gouv.fr/api/job/v1/search"
NOM = "la_bonne_alternance"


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
    point = (lieu.get("location") or {}).get("geopoint") or {}
    lon, lat = (point.get("coordinates") or [None, None])[:2]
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


def chercher(parametres, lat: float, lon: float) -> list[Offre]:
    if "alternance" not in parametres.types_contrat:
        return []
    params = {"latitude": lat, "longitude": lon, "radius": min(parametres.rayon_km, 200), "romes": parametres.romes}
    if parametres.niveau_diplome:
        params["target_diploma_level"] = parametres.niveau_diplome
    try:
        reponse = requests.get(
            URL, params=params, headers={"Authorization": f"Bearer {cle_api('LBA_API_KEY')}"}, timeout=30
        )
    except requests.RequestException as e:
        raise ErreurSource(f"La Bonne Alternance injoignable : {e}") from e
    if reponse.status_code == 401:
        raise ErreurSource("La Bonne Alternance refuse la clé (401) : vérifie LBA_API_KEY dans .env.")
    if reponse.status_code == 429:
        raise ErreurSource(f"La Bonne Alternance : quota atteint, réessaie dans {reponse.headers.get('retry-after', '?')} s.")
    if not reponse.ok:
        raise ErreurSource(f"La Bonne Alternance : erreur {reponse.status_code} ({reponse.text[:200]})")
    return [convertir(job) for job in reponse.json().get("jobs", [])]
