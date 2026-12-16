"""Remplir son profil sans écrire de YAML : formulaire (lecture/écriture), brouillon préparé par l'IA, résumé court.

Règle n°1 : le brouillon ne contient que des faits des documents de la personne ; le reste est A_COMPLETER,
et rien n'est enregistré tant qu'elle ne l'a pas relu et validé (PUT /api/profil).
"""

import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from app import documents, projets
from app import profil as _profil
from app.ia import lancer_claude
from app.lecture import ErreurLecture
from app.masque import demasquer, masquer
from app.profil import CODE, MODELES, Profil
from app.securite import ecrire_texte, est_chiffre, lire_texte

QUESTIONNAIRE = "A_REMPLIR_mes_informations.md"
CONSIGNE = CODE / "app" / "consigne_profil.md"


def _chemin() -> Path:  # lu à l'appel : les tests peuvent rediriger le profil
    return _profil.CHEMIN_PROFIL


def _brouillon() -> Path:
    return _chemin().parent / "profil.brouillon.yaml"
MARQUEUR_AUTO = "<!-- Généré depuis ton profil. Pour le garder tel quel quand le profil change, supprime cette ligne. -->"
LONGUEUR_MAX_DOCUMENT = 12000  # caractères : un CV tient largement, et ça borne le coût


def _valider(donnees: dict) -> Profil:
    try:
        return Profil.model_validate(dict(donnees, competences={k: v for k, v in (donnees.get("competences") or {}).items()
                                                               if k != "source"}))
    except ValidationError as e:
        erreur = e.errors()[0]
        raise ValueError(f"Profil incomplet ou mal formé : « {'.'.join(map(str, erreur['loc']))} » "
                         f"{erreur['msg']}.") from e


# --- Formulaire -----------------------------------------------------------------------------

def lire() -> dict:
    """Le profil tel qu'il est enregistré (vide s'il n'existe pas encore)."""
    if not _chemin().exists():
        return {}
    donnees = yaml.safe_load(lire_texte(_chemin())) or {}
    donnees["projets"] = projets.fusion(donnees.get("projets"))  # le formulaire montre la base mes_projets/
    return donnees


def enregistrer(donnees: dict) -> Profil:
    """Vérifie puis enregistre le profil (l'ancien est gardé en copie), et met le résumé court à jour."""
    donnees = dict(donnees) | {"projets": [projets.normaliser(p) for p in donnees.get("projets") or []]}
    profil = _valider(donnees)
    if (donnees.get("identite") or {}).get("nom") in (None, "", "Prénom Nom"):
        raise ValueError("Indique ton prénom et ton nom.")
    chemin = _chemin()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if chemin.exists():
        ecrire_texte(chemin.parent / "profil.precedent.yaml", lire_texte(chemin))
    projets.enregistrer_tous(donnees.pop("projets", None) or [])  # un fichier par projet dans mes_projets/
    ecrire_texte(chemin, yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120))
    _brouillon().unlink(missing_ok=True)
    mettre_a_jour_resume(profil)
    return profil


# --- Résumé court (pour le jugement), fabriqué par le code : 0 token -----------------------------

def resume_depuis_profil(p: Profil) -> str:
    r = p.recherche
    f0 = p.formation[0] if p.formation else None
    maitrise = [c for cat, liste in p.competences.items() if cat != "en_apprentissage" for c in liste][:12]
    lignes = [MARQUEUR_AUTO, "# Profil court (pour juger les offres)"]
    if f0:
        lignes.append(f"- Formation : {f0.diplome}, {f0.ecole} ({f0.periode})" + (f", {f0.statut}" if f0.statut else "") + ".")
    lignes.append(f"- Cherche : {', '.join(r.types_contrat)}" + (f" (rythme {r.rythme_alternance})" if r.rythme_alternance else "") + ".")
    lignes.append(f"- Zone : autour de {r.lieu_par_defaut or p.identite.ville}.")
    if r.angles:
        lignes.append("- Cibles, par ordre : " + " ; ".join(f"{i}) {a.libelle or a.id}" for i, a in enumerate(r.angles, 1)) + ".")
    if maitrise:
        lignes.append(f"- Compétences : {', '.join(maitrise)}.")
    if p.competences.get("en_apprentissage"):
        lignes.append(f"- En apprentissage, non maîtrisés : {', '.join(p.competences['en_apprentissage'])}.")
    experiences = [e.titre for e in p.experiences if e.dans_cv and e.pertinence == "normale"][:4]
    if experiences:
        lignes.append(f"- Expériences : {' ; '.join(experiences)}.")
    if p.langues:
        lignes.append("- Langues : " + ", ".join(f"{l.langue} {l.niveau}" for l in p.langues) + ".")
    lignes.append(f"- Bon signe : poste junior, {' ou '.join(r.types_contrat)}, dans les cibles ci-dessus.")
    lignes.append("- Mauvais signe : poste senior ou confirmé, plusieurs années d'expérience exigées, "
                  "techno centrale jamais pratiquée.")
    return "\n".join(lignes) + "\n"


def mettre_a_jour_resume(profil: Profil) -> bool:
    """Réécrit resume_court.md s'il a été généré (marqueur présent) ou n'existe pas. Un résumé écrit à la main reste."""
    chemin = _chemin().parent / "resume_court.md"
    if chemin.exists():
        texte = lire_texte(chemin)
        modele = (MODELES / "resume_court.exemple.md").read_text(encoding="utf-8")
        if not texte.startswith(MARQUEUR_AUTO) and texte != modele:
            return False
    ecrire_texte(chemin, resume_depuis_profil(profil))
    return True


# --- Brouillon préparé par l'IA ---------------------------------------------------------------

def sources_du_brouillon() -> list[tuple[str, str]]:
    """(titre, texte) : le CV le plus récent de mes_documents/cv/ et le questionnaire s'il a été rempli."""
    sources = []
    cvs = [d for d in documents.lister() if d["categorie"] == "cv"]
    if cvs:
        sources.append((f"CV ({cvs[0]['nom']})", documents.texte(cvs[0]["id"])[:LONGUEUR_MAX_DOCUMENT]))
    questionnaire = Path(documents.DOSSIER_DOCUMENTS) / QUESTIONNAIRE
    if questionnaire.exists():
        texte = lire_texte(questionnaire)
        if texte != (MODELES / QUESTIONNAIRE).read_text(encoding="utf-8"):
            sources.append(("Questionnaire", texte[:LONGUEUR_MAX_DOCUMENT]))
    if not sources:
        raise ValueError("Ajoute ton CV (bouton « Ajouter un document », catégorie CV) ou remplis "
                         f"mes_documents/{QUESTIONNAIRE}, puis réessaie.")
    return sources


def consigne_brouillon() -> str:
    """Tout ce qu'il faut à l'IA, en un seul message (aussi utilisé en copier-coller)."""
    modele = (MODELES / "profil.exemple.yaml").read_text(encoding="utf-8")
    modele = "\n".join(l.split("  #")[0].rstrip() for l in modele.splitlines() if not l.lstrip().startswith("#"))
    documents_texte = "\n\n".join(f"=== {titre} ===\n{texte}" for titre, texte in sources_du_brouillon())
    return f"{CONSIGNE.read_text(encoding='utf-8')}\n\n=== Modèle (structure à respecter) ===\n{modele}\n\n{documents_texte}"


def lire_brouillon(texte: str) -> dict:
    """La réponse de l'IA -> dictionnaire de profil vérifié (sans l'enregistrer)."""
    texte = re.sub(r"^```(?:ya?ml)?\s*|\s*```$", "", texte.strip())
    try:
        donnees = yaml.safe_load(texte)
    except yaml.YAMLError as e:
        raise ValueError(f"Brouillon illisible : {str(e).splitlines()[0]}") from e
    if not isinstance(donnees, dict):
        raise ValueError("Brouillon illisible : ce n'est pas un profil.")
    _valider(donnees)
    return donnees


def brouillon_automatique(lancer=None) -> dict:
    """Demande le brouillon à Claude (mode automatique). Il est gardé à part : rien n'écrase le profil sans validation."""
    reponse, _ = (lancer or lancer_claude)(consigne_brouillon(), modele="sonnet")
    donnees = lire_brouillon(reponse)
    _brouillon().parent.mkdir(parents=True, exist_ok=True)
    ecrire_texte(_brouillon(), yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120))
    return donnees


def brouillon_enregistre() -> dict | None:
    """Brouillon laissé par l'IA (mode automatique) ou écrit par Claude Code (copier-coller)."""
    if not _brouillon().exists():
        return None
    texte = lire_texte(_brouillon())
    if not est_chiffre(_brouillon()):  # écrit en clair par Claude Code (copier-coller) : repères remis, puis chiffré
        try:
            texte = demasquer(texte, masquer(consigne_brouillon())[1])
        except (ValueError, ErreurLecture):
            pass
        ecrire_texte(_brouillon(), texte)
    return lire_brouillon(texte)


def consigne_copier_coller() -> str:
    """Mode A : CV et questionnaire sont chiffrés, donc recopiés dans le message, masqués (mail, téléphone…)."""
    return (masquer(consigne_brouillon())[0] + "\n\nCes documents sont recopiés ici (sur le disque ils sont chiffrés : "
            "ne les cherche pas). Recopie tels quels les repères entre crochets ([EMAIL_1], [TELEPHONE_1]…). "
            "Au lieu de répondre dans la conversation, écris ce YAML dans mes_documents/.profil/profil.brouillon.yaml.")
