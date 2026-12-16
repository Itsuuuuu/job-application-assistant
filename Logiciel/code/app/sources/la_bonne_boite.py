"""API officielle La Bonne Boîte v2 (France Travail) : entreprises qui devraient recruter dans les 6 prochains mois.

Doc : https://francetravail.io/produits-partages/catalogue/bonne-boite-v2 (spécification OpenAPI vérifiée le 2026-10-17).
Accès libre, licence Etalab : compte francetravail.io -> une « application » -> identifiant + clé secrète (FT_CLIENT_ID,
FT_CLIENT_SECRET). Authentification OAuth2 « client credentials », scopes « search office api_labonneboitev2 ».
Pas d'offres : des entreprises (SIRET, activité, effectif), rangées dans les candidatures spontanées. Aucun mail ni site.
Utile pour les stages et les CDI (pour l'alternance, La Bonne Alternance donne déjà ses recruteurs).
"""

import time

from app.offres import Entreprise, nettoyer
from app.sources.commun import ErreurSource, appeler, cle_facultative

NOM = "la_bonne_boite"
LIBELLE = "La Bonne Boîte (France Travail)"
DESCRIPTION = "Entreprises qui devraient recruter dans les 6 prochains mois, pour tes candidatures spontanées de stage ou de CDI."
CONTRATS = {"stage", "cdi"}
CLES = {"FT_CLIENT_ID": "Identifiant client", "FT_CLIENT_SECRET": "Clé secrète"}
INSCRIPTION = "https://francetravail.io/produits-partages/catalogue/bonne-boite-v2"
ESSENTIELLE = False

URL_JETON = "https://authentification-partenaire.francetravail.io/connexion/oauth2/access_token"
URL = "https://api.francetravail.io/partenaire/labonneboite/v2/recherche"
SCOPES = "search office api_labonneboitev2"
_jeton: dict = {}  # {"valeur", "expire", "client"} : réutilisé tant qu'il est valable (environ 25 min)


def configuree() -> bool:
    return all(cle_facultative(nom) for nom in CLES)


def jeton(client_id: str | None = None, secret: str | None = None) -> str:
    client_id = client_id or cle_facultative("FT_CLIENT_ID")
    secret = secret or cle_facultative("FT_CLIENT_SECRET")
    if not (client_id and secret):
        raise ErreurSource(f"{LIBELLE} : identifiant ou clé secrète absent (Réglages > Configuration, « Sources d'offres »).")
    if _jeton.get("client") == client_id and _jeton.get("expire", 0) > time.time() + 30:
        return _jeton["valeur"]
    reponse = appeler("POST", URL_JETON, LIBELLE, params={"realm": "/partenaire"},
                      data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret,
                            "scope": SCOPES})
    donnees = reponse.json()
    _jeton.update(valeur=donnees["access_token"], expire=time.time() + int(donnees.get("expires_in", 1499)),
                  client=client_id)
    return _jeton["valeur"]


def tester(cles: dict) -> tuple[bool, str]:
    try:
        jeton(cles["FT_CLIENT_ID"], cles["FT_CLIENT_SECRET"])
    except ErreurSource as e:
        return False, f"{e} Vérifie aussi que l'API La Bonne Boîte est bien associée à ton application."
    return True, "Identifiants valides."


def convertir(item: dict) -> Entreprise:
    siret, lieu = item.get("siret"), item.get("location") or {}
    mini, maxi = item.get("headcount_min"), item.get("headcount_max")
    return Entreprise(
        id=f"siret:{siret}" if siret else f"{NOM}:{item.get('id')}",
        source=NOM,
        nom=nettoyer(item.get("company_name") or item.get("office_name") or "Entreprise non précisée"),
        adresse=nettoyer(f"{item.get('postcode') or ''} {item.get('city') or ''}"),
        url=f"https://annuaire-entreprises.data.gouv.fr/etablissement/{siret}" if siret else "",
        activite=f"{item['naf_label']} ({item.get('naf', '')})" if item.get("naf_label") else "",
        taille=f"{mini}-{maxi}" if mini and maxi else "",
        lat=lieu.get("lat"),
        lon=lieu.get("lon"),
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list, list[Entreprise]]:
    params = {"latitude": lat, "longitude": lon, "distance": max(1, min(parametres.rayon_km, 199)), "page_size": 100}
    if parametres.romes:  # sinon : tous les métiers
        params["rome"] = parametres.romes.split(",")
    reponse = appeler("GET", URL, LIBELLE, params=params, headers={"Authorization": f"Bearer {jeton()}"})
    return [], [convertir(item) for item in reponse.json().get("items") or []]
