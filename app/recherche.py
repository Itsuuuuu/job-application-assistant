"""Recherche d'offres : paramètres saisis juste avant, puis niveau 0 de l'entonnoir (0 token).

La disponibilité fait partie des paramètres : elle change d'une recherche à l'autre et sert
ensuite à toutes les candidatures issues de cette recherche.
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.memoire import Memoire
from app.offres import Offre, prefiltrer
from app.profil import RACINE

CHEMIN_PARAMETRES = RACINE / "donnees" / "recherche.yaml"

# Codes métiers ROME (France Travail) utilisés par La Bonne Alternance. Modifiables dans le formulaire.
# M1801 administration de SI, M1802 expertise et support en SI,
# M1805 études et développement informatique, M1810 production et exploitation de SI.
ROMES_PAR_DEFAUT = "M1801,M1802,M1805,M1810"


class ParametresRecherche(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # « ␣␣ » compte comme vide

    types_contrat: list[str] = Field(min_length=1)
    disponibilite: str = Field(min_length=1)  # obligatoire : ex. « dès janvier 2027, 6 mois »
    ville: str = "Le Havre"
    rayon_km: int = Field(default=30, gt=0)
    mots_cles: str = ""  # séparés par des virgules ; vide = pas de filtre
    romes: str = ROMES_PAR_DEFAUT
    niveau_diplome: str | None = "7"  # niveau visé (RNCP 7) ; l'API garde aussi les offres sans niveau précisé
    age_max_jours: int = Field(default=45, gt=0)


def enregistrer_parametres(parametres: ParametresRecherche, chemin: Path | None = None) -> None:
    chemin = Path(chemin or CHEMIN_PARAMETRES)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(yaml.safe_dump(parametres.model_dump(), allow_unicode=True, sort_keys=False), encoding="utf-8")


def charger_parametres(chemin: Path | None = None) -> ParametresRecherche | None:
    """Les paramètres de la dernière recherche, ou None si aucune recherche n'a été lancée."""
    chemin = Path(chemin or CHEMIN_PARAMETRES)
    if not chemin.exists():
        return None
    return ParametresRecherche.model_validate(yaml.safe_load(chemin.read_text(encoding="utf-8")))


@dataclass
class Bilan:
    """Ce que la recherche a donné : affiché à l'écran et journalisé."""

    vues: int = 0
    deja_connues: int = 0
    ecartees: list[tuple[Offre, str]] = field(default_factory=list)
    nouvelles: list[Offre] = field(default_factory=list)
    erreurs: list[str] = field(default_factory=list)


def lancer_recherche(parametres: ParametresRecherche, sources=None, geocoder=None, memoire: Memoire | None = None
                     ) -> Bilan:
    """Cherche dans les sources, pré-filtre et mémorise. Renvoie les nouvelles offres, prêtes à être jugées (étape 5)."""
    from app.sources import SOURCES, ErreurSource
    from app.sources import geocoder as geocoder_officiel

    enregistrer_parametres(parametres)
    sources = sources if sources is not None else SOURCES.values()
    bilan = Bilan()
    try:
        lat, lon = (geocoder or geocoder_officiel)(parametres.ville)
    except Exception as e:  # sans centre, aucune recherche possible
        bilan.erreurs.append(f"Géocodage impossible pour « {parametres.ville} » : {e}")
        return bilan

    brutes = []
    for source in sources:
        try:
            brutes += source.chercher(parametres, lat, lon)
        except ErreurSource as e:
            bilan.erreurs.append(str(e))
    bilan.vues = len(brutes)

    memoire = memoire or Memoire()
    inconnues = [o for o in brutes if not memoire.deja_vue(o)]
    bilan.deja_connues = bilan.vues - len(inconnues)
    gardees, bilan.ecartees = prefiltrer(
        inconnues, parametres.types_contrat, (lat, lon), parametres.rayon_km, parametres.age_max_jours,
        parametres.mots_cles,
    )
    # Les gardées d'abord : une copie écartée (ex. même texte sur un site lointain) ne doit pas masquer la bonne.
    for offre in gardees:
        if memoire.deja_vue(offre):  # même texte publié deux fois dans ce lot
            bilan.deja_connues += 1
            continue
        memoire.enregistrer(offre, "a_juger")
        bilan.nouvelles.append(offre)
    for offre, raison in bilan.ecartees:
        memoire.enregistrer(offre, "ecartee_prefiltre", raison)
    memoire.journaliser(parametres.model_dump(), bilan.vues, bilan.deja_connues, len(bilan.ecartees),
                        len(bilan.nouvelles), bilan.erreurs)
    return bilan
