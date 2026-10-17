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

RACINE_CANDIDATURES = RACINE / "candidatures"  # offres/ et spontanees/ dedans

# Dans chaque dossier de candidature, seuls les documents à envoyer sont visibles ;
# tout le reste (offre, choix de Claude, fiche…) va dans le sous-dossier caché .travail.
TRAVAIL = ".travail"
PUBLICS = {"cv.pdf", "cv_ats.pdf", "lettre.pdf", "mail.txt"}


def fichier(dossier: Path, nom: str) -> Path:
    dossier = Path(dossier)
    return dossier / nom if nom in PUBLICS else dossier / TRAVAIL / nom
POSTE_SPONTANE = "Candidature spontanée en alternance"
CONSIGNE = "code/app/consigne_redaction.md"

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

    ident = profil.identite
    return {
        "angles": angles,
        # Pour signer et situer le candidat. Téléphone et mail restent hors des extraits : le CV les ajoute lui-même.
        "candidat": {"nom": ident.nom, "ville": ident.ville, "permis_vehicule": ident.permis_vehicule},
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


def deviner_contrat(texte_offre: str, poste: str = "") -> str:
    """alternance / stage / cdi d'après l'intitulé puis le texte de l'offre (0 token). Par défaut : alternance."""
    for texte in (poste, texte_offre):
        bas = texte.lower()
        for contrat, mots in (("alternance", ("alternance", "apprentissage", "alternant")), ("stage", ("stage", "stagiaire")),
                              ("cdi", ("cdi",))):
            if any(_compter(m, bas) for m in mots):
                return contrat
    return "alternance"


def _ecrire_yaml(chemin: Path, donnees) -> None:
    chemin.write_text(yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")


def preparer_dossier(texte_offre: str, entreprise: str, poste: str, lien: str = "",
                     racine: Path | None = None, profil: Profil | None = None,
                     parametres: ParametresRecherche | None = None) -> Path:
    """Crée le dossier de l'offre avec offre.txt, infos.yaml et extraits_profil.yaml.

    La disponibilité est reprise de la dernière recherche. Sans recherche lancée, elle reste à compléter.
    """
    profil = profil or charger_profil()
    parametres = parametres or charger_parametres()
    disponibilite = parametres.disponibilite if parametres else ""
    racine = Path(racine or RACINE_CANDIDATURES / "offres")  # lu à l'appel : les tests peuvent le rediriger
    dossier = racine / f"{date.today().isoformat()}_{_slug(entreprise)}_{_slug(poste)}"
    if dossier.exists():
        raise FileExistsError(f"Ce dossier existe déjà : {dossier.name}")
    (dossier / TRAVAIL).mkdir(parents=True)
    fichier(dossier, "offre.txt").write_text(texte_offre.strip() + "\n", encoding="utf-8")
    infos = {"entreprise": entreprise, "poste": poste, "lien": lien.strip(), "disponibilite": disponibilite,
             "contrat": deviner_contrat(texte_offre, poste), "date": date.today().isoformat()}
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos)
    _ecrire_yaml(fichier(dossier, "extraits_profil.yaml"), extraits_profil(profil, detecter_angles(texte_offre), disponibilite))
    return dossier


def preparer_candidature_spontanee(id_entreprise: str, racine: Path | None = None,
                                   memoire: Memoire | None = None, profil: Profil | None = None,
                                   parametres: ParametresRecherche | None = None) -> Path:
    """Dossier d'une entreprise gardée dans la liste « candidatures spontanées ».

    offre.txt ne contient que ce que la source sait de l'entreprise : rien n'est inventé ni récupéré ailleurs.
    """
    racine = Path(racine or RACINE_CANDIDATURES / "spontanees")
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
    infos = yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos | {"type": "candidature_spontanee", "id_entreprise": id_entreprise})
    return dossier


A_IDENTIFIER = "À identifier"


def preparer_offre_manuelle(titre: str, texte: str, lien: str = "", racine: Path | None = None,
                            profil: Profil | None = None, parametres: ParametresRecherche | None = None) -> Path:
    """Offre ajoutée à la main (lien ou fichier) : Claude retrouvera l'entreprise et le poste en rédigeant."""
    poste = (titre or "Offre").strip()[:80]
    try:
        dossier = preparer_dossier(texte, A_IDENTIFIER, poste, lien, racine=racine, profil=profil, parametres=parametres)
    except FileExistsError:
        dossier = preparer_dossier(texte, A_IDENTIFIER, f"{poste} {int(time.time()) % 10000}", lien, racine=racine,
                                   profil=profil, parametres=parametres)
    infos = yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos | {"a_identifier": True})
    return dossier


def consigne_claude(dossier: Path) -> str:
    """La phrase à dire à Claude Code (Mode A)."""
    chemin = Path(dossier).resolve()
    try:
        chemin = chemin.relative_to(RACINE)
    except ValueError:
        pass
    return f"Traite le dossier {chemin / TRAVAIL} en suivant {CONSIGNE}"


def contenu_pret(dossier: Path) -> bool:
    return fichier(dossier, "contenu.yaml").exists()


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
    """Markdown simple, lu tel quel par l'interface : titres `##`, puces `- `, étiquettes `**Libellé** : valeur`."""
    fiche = contenu.fiche
    spontanee = infos.get("type") == "candidature_spontanee"
    lignes = [
        "## Poste",
        "",
        f"- **Entreprise** : {infos['entreprise']}",
        f"- **Poste** : {infos['poste']}",
        f"- **Lien** : {infos.get('lien') or 'non renseigné'}",
        f"- **Contact** : {', '.join(contacts) if contacts else 'aucune adresse dans l’offre : candidater par le lien'}",
        f"- **Disponibilité** : {infos.get('disponibilite') or 'non renseignée'}",
        f"- **Dossier préparé le** : {infos['date']}",
        "",
        "## Entreprise",
        "",
        f"- {fiche.entreprise}" if fiche else "- Non résumée (contenu.yaml sans section fiche).",
        "",
        "## Missions",
        "",
        *([f"- {m}" for m in fiche.missions] if fiche and fiche.missions
          else ["- Candidature spontanée : aucune mission publiée." if spontanee else "- Non résumées."]),
        "",
        "## Écarts avec mon profil",
        "",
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
    entete, _, corps = fichier(dossier, "mail.txt").read_text(encoding="utf-8").partition("\n\n")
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


ELEMENTS = ("cv", "cvats", "lettre", "mail")


def generer_documents(dossier: Path, profil: Profil | None = None, elements: list[str] | None = None) -> Resultat:
    """Crée les documents demandés à partir de contenu.yaml (tous si `elements` est vide).

    elements : "cv" (cv.pdf), "cvats" (cv_ats.pdf), "lettre" (lettre.md + lettre.pdf), "mail" (mail.txt).
    lettre.md et mail.txt déjà présents ne sont jamais écrasés : ils ont peut-être été modifiés à la main.
    lettre.pdf est refaite depuis lettre.md, pour suivre tes modifications. fiche.md est toujours refaite.
    """
    dossier = Path(dossier)
    elements = set(elements or ELEMENTS)
    inconnus = elements - set(ELEMENTS)
    if inconnus:
        raise ValueError(f"Éléments inconnus : {', '.join(sorted(inconnus))} (cv, cvats, lettre, mail)")
    if not fichier(dossier, "contenu.yaml").exists():
        raise ValueError("Claude n'a pas encore rédigé ce dossier : rien à générer.")
    profil = profil or charger_profil()
    contenu = Contenu.model_validate(yaml.safe_load(fichier(dossier, "contenu.yaml").read_text(encoding="utf-8")))
    infos = yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))
    if infos.get("a_identifier") and contenu.fiche:  # offre ajoutée à la main : Claude a trouvé l'entreprise et le poste
        infos["entreprise"] = contenu.fiche.nom_entreprise or infos["entreprise"]
        infos["poste"] = contenu.fiche.poste or infos["poste"]
        infos.pop("a_identifier")

    cv = construire_cv(profil, contenu, infos["poste"])  # valide les identifiants même sans PDF demandé
    fichiers = []
    avertissements_cv = []
    if "cv" in elements:
        avertissements_cv = _rendre_cv(profil, contenu, infos, cv, dossier)
        fichiers.append(fichier(dossier, "cv.pdf"))
    if "cvats" in elements:
        rendre_cv_ats(cv, fichier(dossier, "cv_ats.pdf"))
        fichiers.append(fichier(dossier, "cv_ats.pdf"))

    lettre = fichier(dossier, "lettre.md")
    if "lettre" in elements:
        if not lettre.exists():
            lettre.write_text(contenu.lettre.strip() + "\n", encoding="utf-8")
        rendre_lettre(lettre.read_text(encoding="utf-8"), profil, fichier(dossier, "lettre.pdf"))
        fichiers += [lettre, fichier(dossier, "lettre.pdf")]

    texte_offre = fichier(dossier, "offre.txt").read_text(encoding="utf-8")
    contacts = trouver_emails(texte_offre)
    ecarts = contenu.ecarts + ecarts_technos(texte_offre, profil, contenu.ecarts)
    _ecrire_fiche(fichier(dossier, "fiche.md"), infos, contenu, ecarts, contacts)
    fichiers.append(fichier(dossier, "fiche.md"))

    avertissements = [f"Écart : {e}" for e in ecarts]
    avertissements += cv.avertissements + avertissements_cv
    if lettre.exists():
        avertissements += verifier_lettre(lettre.read_text(encoding="utf-8"), profil)

    mail = fichier(dossier, "mail.txt")
    if "mail" in elements and not mail.exists() and contenu.mail:
        _ecrire_mail(mail, contenu, contacts)
    if mail.exists():
        if "mail" in elements:
            fichiers.append(mail)
        destinataire, _, corps = lire_mail(dossier)
        avertissements += verifier_lettre(corps, profil, nom="mail", max_mots=180)
        if destinataire.startswith("["):
            avertissements.append("Mail : aucune adresse dans l'offre, candidater par le lien.")
    for section in ("fiche", "mail"):
        if getattr(contenu, section) is None:
            avertissements.append(f"contenu.yaml sans section « {section} » : demande à Claude de la compléter.")
    if "genere_le" not in infos:  # première génération : sert à détecter tes modifications ensuite
        infos["genere_le"] = time.time()
        Memoire().noter("dossiers_generes", 1)
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos)
    return Resultat(fichiers=fichiers, avertissements=avertissements)


def _rendre_cv(profil: Profil, contenu: Contenu, infos: dict, cv, dossier: Path) -> list[str]:
    """CV mis en forme : reproduction du CV modèle (app/cv_modele.py) avec Chrome ; sinon l'ancien rendu, signalé."""
    from app.cv_modele import chrome_disponible, rendre_cv_modele

    if not chrome_disponible():
        rendre_cv_humain(cv, fichier(dossier, "cv.pdf"))
        return ["Google Chrome introuvable : CV mis en forme simplifié, pas celui du modèle."]
    extraits = yaml.safe_load(fichier(dossier, "extraits_profil.yaml").read_text(encoding="utf-8")) or {}
    angle = (extraits.get("angles") or ["reseaux_cyber"])[0]
    return rendre_cv_modele(profil, contenu, infos, fichier(dossier, "cv.pdf"), angle=angle)


def _marquer_modifie(dossier: Path) -> None:
    chemin = fichier(dossier, "infos.yaml")
    infos = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    _ecrire_yaml(chemin, infos | {"modifie": True})


def enregistrer_lettre(dossier: Path, texte: str, profil: Profil | None = None) -> None:
    """Sauvegarde la lettre modifiée et refait lettre.pdf si elle existait déjà."""
    dossier = Path(dossier)
    fichier(dossier, "lettre.md").write_text(texte.strip() + "\n", encoding="utf-8")
    if fichier(dossier, "lettre.pdf").exists():
        rendre_lettre(texte, profil or charger_profil(), fichier(dossier, "lettre.pdf"))
    _marquer_modifie(dossier)


def enregistrer_mail(dossier: Path, texte: str) -> None:
    """Sauvegarde mail.txt modifié (garder les lignes « À : » et « Objet : » en tête)."""
    fichier(dossier, "mail.txt").write_text(texte.strip() + "\n", encoding="utf-8")
    _marquer_modifie(dossier)


def enregistrer_mail_champs(dossier: Path, destinataire: str, objet: str, corps: str) -> None:
    """Même chose, à partir des trois champs de l'interface."""
    enregistrer_mail(dossier, f"À : {destinataire}\nObjet : {objet}\nPièces jointes : cv.pdf, lettre.pdf\n\n{corps}")
