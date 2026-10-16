"""Un dossier de candidature par offre, de la préparation aux documents (Mode A).

Ce sont ces fonctions que l'interface appelle (voir le tableau du README).
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from app.cv import Contenu, construire_cv, rendre_cv_ats, rendre_cv_humain
from app.profil import MARQUEURS, RACINE, Profil, charger_profil, textes_du_profil
from app.recherche import ParametresRecherche, charger_parametres

RACINE_CANDIDATURES = RACINE / "candidatures"
CONSIGNE = "app/consigne_redaction.md"

# Mots qui orientent une offre vers un angle du profil. Compter coûte 0 token.
MOTS_ANGLES = {
    "fullstack": ["full stack", "fullstack", "angular", ".net", "react", "javascript", "typescript",
                  "frontend", "front-end", "backend", "back-end", "api", "web"],
    "reseaux_cyber": ["réseau", "réseaux", "cyber", "cybersécurité", "sécurité", "infrastructure", "infrastructures",
                      "linux", "pare-feu", "firewall", "administrateur", "soc", "pentest", "système", "systèmes"],
    "dev_ia": ["python", "ia", "intelligence artificielle", "llm", "machine learning", "rag", "agent", "agents"],
}

# Technos à surveiller dans la lettre. Volontairement court : on l'allonge quand une offre l'exige.
TECHNOS = ["angular", "react", "vue", "javascript", "typescript", ".net", "c#", "java", "php", "node",
           "aws", "azure", "gcp", "docker", "kubernetes", "sql", "python", "linux", "windows", "ansible",
           "terraform", "git", "cisco", "active directory", "gpo", "spring", "django", "flask"]


def _compter(mot: str, texte: str) -> int:
    return len(re.findall(rf"(?<!\w){re.escape(mot)}(?!\w)", texte))


def _slug(texte: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")[:40]


def detecter_angles(texte_offre: str) -> list[str]:
    """Angles dont le score atteint au moins la moitié du meilleur. Aucun mot trouvé : tous."""
    texte = texte_offre.lower()
    scores = {angle: sum(_compter(m, texte) for m in mots) for angle, mots in MOTS_ANGLES.items()}
    meilleur = max(scores.values())
    if meilleur == 0:
        return list(MOTS_ANGLES)
    return [a for a, s in scores.items() if s * 2 >= meilleur]


def extraits_profil(profil: Profil, angles: list[str], disponibilite: str = "") -> dict:
    """Seulement ce qui sert à rédiger pour ces angles. Pas de coordonnées : le CV les ajoute lui-même.

    La disponibilité vient des paramètres de la dernière recherche, pas du profil.
    """
    r = profil.recherche
    experiences = []
    for e in profil.experiences:
        if not e.dans_cv:
            continue
        item = {"id": e.id, "titre": e.titre, "periode": e.periode}
        if e.confidentiel:
            item["confidentiel"] = True
        if e.missions_connues:
            item["missions"] = e.missions_connues
        if e.pertinence != "normale":
            item["pertinence"] = e.pertinence
        experiences.append(item)

    projets = []
    for p in profil.projets:
        if set(p.angles) & set(angles):
            item = {"id": p.id, "nom": p.nom, "faits": p.faits}
            if p.travail_en_equipe:
                item["travail_en_equipe"] = True
                item["ma_part"] = p.ma_part or "A_COMPLETER"
            projets.append(item)

    return {
        "angles": angles,
        "recherche": {
            "types_contrat": r.types_contrat,
            "disponibilite": disponibilite.strip() or "A_COMPLETER",
            "rythme_alternance": r.rythme_alternance,
        },
        "formation": [f.model_dump(include={"diplome", "ecole", "periode", "specialite", "statut"}, exclude_none=True)
                      for f in profil.formation],
        "experiences": experiences,
        "projets": projets,
        "competences": profil.competences,
        "langues": [f"{l.langue} : {l.niveau}" for l in profil.langues],
        "softskills": profil.softskills,
    }


def _ecrire_yaml(chemin: Path, donnees) -> None:
    chemin.write_text(yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")


def preparer_dossier(texte_offre: str, entreprise: str, poste: str, racine: Path = RACINE_CANDIDATURES,
                     profil: Profil | None = None, parametres: ParametresRecherche | None = None) -> Path:
    """Crée le dossier de l'offre avec offre.txt, infos.yaml et extraits_profil.yaml.

    La disponibilité est reprise de la dernière recherche. Sans recherche lancée, elle reste à compléter.
    """
    profil = profil or charger_profil()
    parametres = parametres or charger_parametres()
    disponibilite = parametres.disponibilite if parametres else ""
    dossier = Path(racine) / f"{date.today().isoformat()}_{_slug(entreprise)}_{_slug(poste)}"
    if dossier.exists():
        raise FileExistsError(f"Ce dossier existe déjà : {dossier.name}")
    dossier.mkdir(parents=True)
    (dossier / "offre.txt").write_text(texte_offre.strip() + "\n", encoding="utf-8")
    infos = {"entreprise": entreprise, "poste": poste, "disponibilite": disponibilite, "date": date.today().isoformat()}
    _ecrire_yaml(dossier / "infos.yaml", infos)
    _ecrire_yaml(dossier / "extraits_profil.yaml", extraits_profil(profil, detecter_angles(texte_offre), disponibilite))
    return dossier


def consigne_claude(dossier: Path) -> str:
    """La phrase à dire à Claude Code (Mode A)."""
    chemin = Path(dossier).resolve()
    try:
        chemin = chemin.relative_to(RACINE)
    except ValueError:
        pass
    return f"Traite le dossier {chemin} en suivant {CONSIGNE}"


def contenu_pret(dossier: Path) -> bool:
    return (Path(dossier) / "contenu.yaml").exists()


def verifier_lettre(texte: str, profil: Profil) -> list[str]:
    """Signale ce qu'il faut relire. Ne corrige rien : tu gardes le dernier mot."""
    avertissements = [f"À compléter dans la lettre : {m}" for m in re.findall(r"\[[^\]]*\]", texte)]
    avertissements += [f"Marqueur « {m} » présent dans la lettre." for m in MARQUEURS if m in texte]
    bas = texte.lower()
    profil_bas = " ".join(textes_du_profil(profil)).lower()
    en_apprentissage = " ".join(profil.competences.get("en_apprentissage", [])).lower()
    for t in TECHNOS:
        if not _compter(t, bas):
            continue
        if _compter(t, en_apprentissage):
            avertissements.append(f"« {t} » est en apprentissage : vérifie que la lettre ne le présente pas comme maîtrisé.")
        elif not _compter(t, profil_bas):
            avertissements.append(f"« {t} » est cité dans la lettre mais absent du profil.")
    mots = len(texte.split())
    if mots > 400:
        avertissements.append(f"Lettre longue : {mots} mots (viser 250 à 350).")
    return avertissements


@dataclass
class Resultat:
    fichiers: list[Path] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)


def generer_documents(dossier: Path, profil: Profil | None = None) -> Resultat:
    """Crée cv.pdf, cv_ats.pdf et lettre.md à partir de contenu.yaml.

    Une lettre déjà présente n'est jamais écrasée : elle a peut-être été modifiée à la main.
    """
    dossier = Path(dossier)
    profil = profil or charger_profil()
    contenu = Contenu.model_validate(yaml.safe_load((dossier / "contenu.yaml").read_text(encoding="utf-8")))
    infos = yaml.safe_load((dossier / "infos.yaml").read_text(encoding="utf-8"))

    cv = construire_cv(profil, contenu, infos["poste"])
    rendre_cv_humain(cv, dossier / "cv.pdf")
    rendre_cv_ats(cv, dossier / "cv_ats.pdf")

    lettre = dossier / "lettre.md"
    if not lettre.exists():
        lettre.write_text(contenu.lettre.strip() + "\n", encoding="utf-8")

    avertissements = [f"Écart : {e}" for e in contenu.ecarts]
    avertissements += cv.avertissements
    avertissements += verifier_lettre(lettre.read_text(encoding="utf-8"), profil)
    return Resultat(fichiers=[dossier / "cv.pdf", dossier / "cv_ats.pdf", lettre], avertissements=avertissements)


def enregistrer_lettre(dossier: Path, texte: str) -> None:
    (Path(dossier) / "lettre.md").write_text(texte.strip() + "\n", encoding="utf-8")
