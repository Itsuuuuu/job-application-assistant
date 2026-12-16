"""Chargement et validation de profil/profil.yaml, la source de vérité.

pydantic vérifie la forme du fichier au chargement : s'il manque un champ
obligatoire, on a un message clair au lieu d'un plantage plus loin.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

CODE = Path(__file__).resolve().parent.parent  # le dossier code/
RACINE = CODE.parent  # le dossier du projet
MES_DOCUMENTS = RACINE / "mes_documents"  # tout ce que l'utilisateur donne (CV, diplômes…), hors git
DOSSIER_PROFIL = MES_DOCUMENTS / ".profil"  # caché : le profil fabriqué à partir de ses documents
DONNEES = CODE / "donnees"  # données internes du logiciel (base, paramètres), hors git
CHEMIN_PROFIL = DOSSIER_PROFIL / "profil.yaml"
MODELES = CODE / "modeles"  # profil vierge à copier pour un nouvel utilisateur


class ProfilAbsent(ValueError):
    """Message lisible, affiché tel quel par l'interface."""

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


class Angle(Souple):
    """Une orientation de candidature (ex. « réseaux et cybersécurité »). Propre à chaque utilisateur."""

    id: str
    libelle: str = ""
    mots_cles: list[str] = []  # mots qui, dans une offre, désignent cette orientation (détection sans token)
    interet: str = ""  # fin de la phrase du CV : « avec une forte appétence pour <interet> »
    motivations: list[str] = []  # ce qui t'attire vraiment, avec tes mots : la seule source des motivations d'une lettre

    @property
    def mots(self) -> list[str]:
        """Mots-clés donnés, sinon les mots significatifs du libellé."""
        return [m.lower() for m in self.mots_cles] or [m.lower() for m in self.libelle.replace(",", " ").split() if len(m) > 3]


class Recherche(Souple):
    types_contrat: list[str] = ["alternance"]
    rythme_alternance: str = ""
    angles: list[Angle] = []
    lieu_par_defaut: str = ""  # ville proposée dans le formulaire de recherche (sinon identite.ville)
    romes: str = ""  # codes métiers France Travail proposés par défaut (ex. « M1805,M1810 »)
    niveau_diplome: str = ""  # ex. « Bac+5 »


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
    angles: list[str] = []
    faits: list[str]
    periode: str = ""  # ex. « 2025 » ou « oct. 2024 – janv. 2025 »
    contexte: str = ""  # école, personnel, entreprise, hackathon…
    technos: list[str] = []  # langages, outils : comptent double pour choisir les projets d'une offre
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
    style: list[str] = []  # ta façon d'écrire (ton, mots, longueur) : imitée dans la lettre et le mail, jamais une source de faits


def preparer_profil_vierge() -> bool:
    """Premier lancement chez un nouvel utilisateur : copie le profil d'exemple dans profil/. Renvoie True si copié."""
    dossier = CHEMIN_PROFIL.parent
    copie = False
    for modele, cible in (("profil.exemple.yaml", dossier / "profil.yaml"),
                          ("resume_court.exemple.md", dossier / "resume_court.md"),
                          ("A_REMPLIR_mes_informations.md", MES_DOCUMENTS / "A_REMPLIR_mes_informations.md")):
        if not cible.exists() and (MODELES / modele).exists():
            cible.parent.mkdir(parents=True, exist_ok=True)
            texte = (MODELES / modele).read_text(encoding="utf-8")
            if cible.parent == dossier:  # profil et résumé : chiffrés dès leur création (voir app/securite.py)
                from app.securite import ecrire_texte

                ecrire_texte(cible, texte)
            else:
                cible.write_text(texte, encoding="utf-8")
            copie = True
    for sous_dossier in ("cv", "diplomes", "projets", "objectifs", "autres"):  # pour y déposer ses fichiers
        (MES_DOCUMENTS / sous_dossier).mkdir(parents=True, exist_ok=True)
    return copie


def charger_profil(chemin: Path | None = None) -> Profil:
    chemin = Path(chemin or CHEMIN_PROFIL)
    if not chemin.exists():
        preparer_profil_vierge()
        raise ProfilAbsent("Ton profil n'est pas encore rempli : va dans Réglages > Configuration et clique sur "
                           "« Préparer mon profil » (à partir de ton CV ou du questionnaire de mes_documents).")
    from app.securite import lire_texte

    donnees = yaml.safe_load(lire_texte(chemin))
    if (donnees.get("identite") or {}).get("nom") == "Prénom Nom":
        raise ProfilAbsent("Ton profil contient encore les exemples : va dans Réglages > Configuration et clique sur "
                           "« Préparer mon profil ».")
    donnees["competences"].pop("source", None)  # une source n'est pas une compétence
    from app import projets

    donnees["projets"] = projets.fusion(donnees.get("projets"))  # la base mes_projets/ (+ ceux d'avant)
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

    parcourir(profil.model_dump(exclude={"style"}))
    return textes
