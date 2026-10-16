"""Paramètres saisis juste avant de lancer une recherche.

La disponibilité en fait partie : elle change d'une recherche à l'autre et sert
ensuite à toutes les candidatures issues de cette recherche.
La recherche elle-même (API officielles) arrive à l'étape 4.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.profil import RACINE

CHEMIN_PARAMETRES = RACINE / "donnees" / "recherche.yaml"


class ParametresRecherche(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # « ␣␣ » compte comme vide
    types_contrat: list[str] = Field(min_length=1)
    disponibilite: str = Field(min_length=1)  # obligatoire : ex. « dès janvier 2027, 6 mois »
    ville: str = "Le Havre"
    rayon_km: int = Field(default=30, gt=0)
    mots_cles: str = ""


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
