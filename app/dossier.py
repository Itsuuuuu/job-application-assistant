"""Un dossier de candidature par offre, de la préparation aux documents (Mode A).

Ce sont ces fonctions que l'interface appelle (voir le tableau du README).
"""

import re
import time
import unicodedata
from urllib.parse import quote
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from app.cv import Contenu, construire_cv, rendre_cv_ats, rendre_cv_humain, rendre_lettre
from app.memoire import Memoire
from app.profil import MARQUEURS, RACINE, Profil, charger_profil, textes_du_profil
from app.recherche import ParametresRecherche, charger_parametres

RACINE_CANDIDATURES = RACINE / "candidatures"
RACINE_SPONTANEES = RACINE_CANDIDATURES / "spontanees"  # catégorie à part
POSTE_SPONTANE = "Candidature spontanée en alternance"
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


def preparer_dossier(texte_offre: str, entreprise: str, poste: str, lien: str = "",
                     racine: Path = RACINE_CANDIDATURES, profil: Profil | None = None,
                     parametres: ParametresRecherche | None = None) -> Path:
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
    infos = {"entreprise": entreprise, "poste": poste, "lien": lien.strip(), "disponibilite": disponibilite,
             "date": date.today().isoformat()}
    _ecrire_yaml(dossier / "infos.yaml", infos)
    _ecrire_yaml(dossier / "extraits_profil.yaml", extraits_profil(profil, detecter_angles(texte_offre), disponibilite))
    return dossier


def preparer_candidature_spontanee(id_entreprise: str, racine: Path = RACINE_SPONTANEES,
                                   memoire: Memoire | None = None, profil: Profil | None = None,
                                   parametres: ParametresRecherche | None = None) -> Path:
    """Dossier d'une entreprise gardée dans la liste « candidatures spontanées ».

    offre.txt ne contient que ce que la source sait de l'entreprise : rien n'est inventé ni récupéré ailleurs.
    """
    memoire = memoire or Memoire()
    e = memoire.entreprise(id_entreprise)
    if e is None:
        raise KeyError(f"Entreprise inconnue : {id_entreprise}")
    lignes = [
        "CANDIDATURE SPONTANÉE : aucune offre publiée par cette entreprise.",
        f"Entreprise : {e['nom']}",
        f"Activité : {e['activite'] or 'non précisée'}",
        f"Adresse : {e['adresse']}",
        f"Taille : {e['taille'] or 'non précisée'}",
        f"Site : {e['site'] or 'non précisé'}",
        f"Recrute régulièrement des alternants dans les métiers recherchés (source : {e['source']}).",
    ]
    dossier = preparer_dossier("\n".join(lignes), e["nom"], POSTE_SPONTANE, e["url"], racine=racine,
                               profil=profil, parametres=parametres)
    infos = yaml.safe_load((dossier / "infos.yaml").read_text(encoding="utf-8"))
    _ecrire_yaml(dossier / "infos.yaml", infos | {"type": "candidature_spontanee", "id_entreprise": id_entreprise})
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


def verifier_lettre(texte: str, profil: Profil, nom: str = "lettre", max_mots: int = 400) -> list[str]:
    """Signale ce qu'il faut relire (lettre ou mail). Ne corrige rien : tu gardes le dernier mot."""
    avertissements = [f"À compléter dans la {nom} : {m}" for m in re.findall(r"\[[^\]]*\]", texte)]
    avertissements += [f"Marqueur « {m} » présent dans la {nom}." for m in MARQUEURS if m in texte]
    bas = texte.lower()
    profil_bas = " ".join(textes_du_profil(profil)).lower()
    en_apprentissage = " ".join(profil.competences.get("en_apprentissage", [])).lower()
    for t in TECHNOS:
        if not _compter(t, bas):
            continue
        if _compter(t, en_apprentissage):
            avertissements.append(f"« {t} » est en apprentissage : vérifie que la {nom} ne le présente pas comme maîtrisé.")
        elif not _compter(t, profil_bas):
            avertissements.append(f"« {t} » est cité dans la {nom} mais absent du profil.")
    mots = len(texte.split())
    if mots > max_mots:
        avertissements.append(f"{nom.capitalize()} longue : {mots} mots (maximum conseillé : {max_mots}).")
    return avertissements


def trouver_emails(texte: str) -> list[str]:
    """Adresses de contact présentes dans l'offre, sans doublon, dans l'ordre."""
    return list(dict.fromkeys(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", texte)))


def ecarts_technos(texte_offre: str, profil: Profil, ecarts_claude: list[str]) -> list[str]:
    """Filet de sécurité : technos de l'offre absentes ou en apprentissage, que Claude n'a pas signalées."""
    offre = texte_offre.lower()
    deja = " ".join(ecarts_claude).lower()
    profil_bas = " ".join(textes_du_profil(profil)).lower()
    en_apprentissage = " ".join(profil.competences.get("en_apprentissage", [])).lower()
    ecarts = []
    for t in TECHNOS:
        if not _compter(t, offre) or _compter(t, deja):
            continue
        if _compter(t, en_apprentissage):
            ecarts.append(f"{t} demandé : en apprentissage seulement (détecté par le code)")
        elif not _compter(t, profil_bas):
            ecarts.append(f"{t} demandé : absent du profil (détecté par le code)")
    return ecarts


def _ecrire_fiche(chemin: Path, infos: dict, contenu: Contenu, ecarts: list[str], contacts: list[str]) -> None:
    fiche = contenu.fiche
    lignes = [
        f"# {infos['poste']} - {infos['entreprise']}",
        "",
        f"- **Lien** : {infos.get('lien') or 'non renseigné'}",
        f"- **Contact** : {', '.join(contacts) if contacts else 'aucune adresse dans l’offre : candidater par le lien'}",
        f"- **Ma disponibilité** : {infos.get('disponibilite') or 'non renseignée'}",
        f"- **Dossier préparé le** : {infos['date']}",
        "",
        "## Entreprise",
        fiche.entreprise if fiche else "Non résumée (contenu.yaml sans section fiche).",
        "",
        "## Missions",
        *([f"- {m}" for m in fiche.missions] if fiche and fiche.missions
          else ["Candidature spontanée : aucune mission publiée." if infos.get("type") == "candidature_spontanee"
                else "Non résumées."]),
        "",
        "## Écarts avec mon profil",
        *([f"- {e}" for e in ecarts] or ["- Aucun écart relevé."]),
    ]
    chemin.write_text("\n".join(lignes) + "\n", encoding="utf-8")


def _ecrire_mail(chemin: Path, contenu: Contenu, contacts: list[str]) -> None:
    destinataire = contacts[0] if contacts else "[À COMPLÉTER : pas d'adresse dans l'offre, candidater par le lien]"
    chemin.write_text(
        f"À : {destinataire}\n"
        f"Objet : {contenu.mail.objet}\n"
        f"Pièces jointes : cv.pdf, lettre.pdf\n"
        f"\n{contenu.mail.corps.strip()}\n",
        encoding="utf-8",
    )


def lire_mail(dossier: Path) -> tuple[str, str, str]:
    """(destinataire, objet, corps) depuis mail.txt, même modifié à la main."""
    entete, _, corps = (Path(dossier) / "mail.txt").read_text(encoding="utf-8").partition("\n\n")
    champs = dict(ligne.split(" : ", 1) for ligne in entete.splitlines() if " : " in ligne)
    return champs.get("À", ""), champs.get("Objet", ""), corps.strip()


def lien_mailto(dossier: Path) -> str:
    """Ouvre la messagerie avec le mail pré-rempli. Rien n'est envoyé : c'est toi qui cliques sur Envoyer.

    Un lien mailto ne peut pas joindre de fichiers : cv.pdf et lettre.pdf sont à joindre à la main.
    """
    destinataire, objet, corps = lire_mail(dossier)
    if destinataire.startswith("["):
        destinataire = ""
    return f"mailto:{quote(destinataire, safe='@')}?subject={quote(objet)}&body={quote(corps)}"


@dataclass
class Resultat:
    fichiers: list[Path] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)


def generer_documents(dossier: Path, profil: Profil | None = None) -> Resultat:
    """Crée cv.pdf, cv_ats.pdf, lettre.md, lettre.pdf, fiche.md et mail.txt à partir de contenu.yaml.

    lettre.md et mail.txt déjà présents ne sont jamais écrasés : ils ont peut-être été modifiés à la main.
    lettre.pdf est refaite à chaque fois depuis lettre.md, pour suivre tes modifications.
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
    texte_lettre = lettre.read_text(encoding="utf-8")
    rendre_lettre(texte_lettre, profil, dossier / "lettre.pdf")

    texte_offre = (dossier / "offre.txt").read_text(encoding="utf-8")
    contacts = trouver_emails(texte_offre)
    ecarts = contenu.ecarts + ecarts_technos(texte_offre, profil, contenu.ecarts)
    _ecrire_fiche(dossier / "fiche.md", infos, contenu, ecarts, contacts)
    fichiers = [dossier / n for n in ("cv.pdf", "cv_ats.pdf", "lettre.md", "lettre.pdf", "fiche.md")]

    avertissements = [f"Écart : {e}" for e in ecarts]
    avertissements += cv.avertissements
    avertissements += verifier_lettre(texte_lettre, profil)

    mail = dossier / "mail.txt"
    if not mail.exists() and contenu.mail:
        _ecrire_mail(mail, contenu, contacts)
    if mail.exists():
        fichiers.append(mail)
        destinataire, _, corps = lire_mail(dossier)
        avertissements += verifier_lettre(corps, profil, nom="mail", max_mots=180)
        if destinataire.startswith("["):
            avertissements.append("Mail : aucune adresse dans l'offre, candidater par le lien.")
    for section in ("fiche", "mail"):
        if getattr(contenu, section) is None:
            avertissements.append(f"contenu.yaml sans section « {section} » : demande à Claude de la compléter.")
    if "genere_le" not in infos:  # première génération : sert à détecter tes modifications ensuite
        _ecrire_yaml(dossier / "infos.yaml", infos | {"genere_le": time.time()})
        Memoire().noter("dossiers_generes", 1)
    return Resultat(fichiers=fichiers, avertissements=avertissements)


def enregistrer_lettre(dossier: Path, texte: str) -> None:
    """Sauvegarde la lettre modifiée. Relancer generer_documents met à jour lettre.pdf."""
    (Path(dossier) / "lettre.md").write_text(texte.strip() + "\n", encoding="utf-8")


def enregistrer_mail(dossier: Path, texte: str) -> None:
    """Sauvegarde mail.txt modifié (garder les lignes « À : » et « Objet : » en tête)."""
    (Path(dossier) / "mail.txt").write_text(texte.strip() + "\n", encoding="utf-8")
