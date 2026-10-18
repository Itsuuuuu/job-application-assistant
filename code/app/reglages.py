"""Réglages de l'entonnoir, modifiables dans l'interface (donnees/reglages.yaml, hors git)."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from app.profil import DONNEES

CHEMIN_REGLAGES = DONNEES / "reglages.yaml"


class Reglages(BaseModel):
    seuil: float = Field(default=12, ge=0, le=20)  # note sur 20 minimum pour qu'une offre soit retenue
    max_jugees_par_jour: int = Field(default=50, gt=0)  # plafond de tokens pour le jugement
    max_dossiers_par_jour: int = Field(default=5, gt=0)  # plafond de tokens pour la rédaction
    max_adresses_par_jour: int = Field(default=3, ge=0)  # recherches d'adresse par l'IA (≈ 35 000 tokens chacune)
    sources_desactivees: list[str] = []  # sources coupées par l'utilisateur (voir app/sources : SOURCES)
    modele_cv: str = "bandeau"  # mise en page du CV : voir app/cv_modele.py (MODELES_CV)


def charger_reglages(chemin: Path | None = None) -> Reglages:
    chemin = Path(chemin or CHEMIN_REGLAGES)
    if not chemin.exists():
        return Reglages()
    return Reglages.model_validate(yaml.safe_load(chemin.read_text(encoding="utf-8")) or {})


def enregistrer_reglages(reglages: Reglages, chemin: Path | None = None) -> None:
    chemin = Path(chemin or CHEMIN_REGLAGES)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(yaml.safe_dump(reglages.model_dump(), sort_keys=False), encoding="utf-8")
