"""Chargement et validation de profil/profil.yaml, la source de vérité.

pydantic vérifie la forme du fichier au chargement : s'il manque un champ
obligatoire, on a un message clair au lieu d'un plantage plus loin.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

CODE = Path(__file__).resolve().parent.parent  # le dossier code/
RACINE = CODE.parent  # le dossier du projet : profil/ et candidatures/ y sont, à portée de main
DONNEES = CODE / "donnees"  # données internes du logiciel (base, paramètres), hors git
CHEMIN_PROFIL = RACINE / "profil" / "profil.yaml"

# Valeurs posées pendant l'étape 1 : ce ne sont pas des faits, on ne les écrit jamais.
MARQUEURS = {"A_COMPLETER", "CONFIDENTIEL", "NON_DETAILLE", "NON_RENSEIGNE"}


class Souple(BaseModel):
    # Accepte les champs de travail du YAML (source, a_completer, note_ia...).
    model_config = ConfigDict(extra="allow")


class Identite(Souple):
    nom: str
    ville: str
    telephone: str
    email: str
    github: str = ""
    linkedin: str = ""
    permis_vehicule: bool = False


class Recherche(Souple):
    types_contrat: list[str]
    rythme_alternance: str = ""


class Formation(Souple):
    ecole: str
    diplome: str
    periode: str
    specialite: str | None = None
    statut: str | None = None


class Experience(Souple):
    id: str
    titre: str
    periode: str
    missions: list[str] | str
    confidentiel: bool = False
    pertinence: str = "normale"  # normale / faible / soft_skills

    @property
    def dans_cv(self) -> bool:
        """Sans période connue, la ligne n'apparaît dans aucun CV."""
        return self.periode not in MARQUEURS

    @property
    def missions_connues(self) -> list[str]:
        """Missions écrites dans le profil, hors confidentiel et non détaillé."""
        if self.confidentiel or isinstance(self.missions, str):
            return []
        return self.missions

    @property
    def missions_cv(self) -> list[str]:
        """Dans le CV, seules les expériences de pertinence normale ont des puces."""
        return self.missions_connues if self.pertinence == "normale" else []


class Projet(Souple):
    id: str
    nom: str
    angles: list[str]
    faits: list[str]
    lien: str | None = None
    travail_en_equipe: bool = False
    ma_part: str | None = None


class Langue(Souple):
    langue: str
    niveau: str


class Profil(Souple):
    identite: Identite
    recherche: Recherche
    formation: list[Formation]
    experiences: list[Experience]
    projets: list[Projet]
    competences: dict[str, list[str]]
    langues: list[Langue]
    softskills: list[str] = []
    hobbies: list[str] = []


def charger_profil(chemin: Path | None = None) -> Profil:
    donnees = yaml.safe_load(Path(chemin or CHEMIN_PROFIL).read_text(encoding="utf-8"))
    donnees["competences"].pop("source", None)  # une source n'est pas une compétence
    return Profil.model_validate(donnees)


def textes_du_profil(profil: Profil) -> set[str]:
    """Toutes les chaînes du profil : ce qu'un CV a le droit de contenir."""
    textes: set[str] = set()

    def parcourir(valeur):
        if isinstance(valeur, str):
            textes.add(valeur)
        elif isinstance(valeur, dict):
            for v in valeur.values():
                parcourir(v)
        elif isinstance(valeur, list):
            for v in valeur:
                parcourir(v)

    parcourir(profil.model_dump())
    return textes
