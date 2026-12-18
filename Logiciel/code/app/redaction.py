"""Rédaction automatique (Claude Code en mode « api ») : le programme fait lui-même ce que tu fais en Mode A.

Pour chaque dossier en attente : la consigne, offre.txt et les extraits du profil sont envoyés à `claude -p`
(sans aucun outil : Claude ne lit ni n'écrit rien sur ton disque), sa réponse YAML est vérifiée exactement
comme en Mode A (identifiants du profil, format), puis les documents sont générés. Rien n'est envoyé.
"""

import re
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import yaml
from pydantic import ValidationError

from app.cv import Contenu, construire_cv
from app.dossier import contrat_oublie, controler_lettre, entrees_pour_ia, fichier, generer_documents
from app.ia import ErreurIA, charger_ia, lancer_claude
from app.memoire import Memoire
from app.profil import CODE, Profil, charger_profil
from app.validation import dossiers_en_attente
from app.securite import ecrire_texte, lire_texte

CONSIGNE = CODE / "app" / "consigne_redaction.md"
MODELE_REDACTION = "sonnet"  # CLAUDE.md : le modèle léger pour juger, un modèle plus capable pour rédiger
# Mesuré le 2026-11-25 sur la même offre : 10 483 tokens en effort réduit contre 23 391 sans réglage (presque toute la
# différence est de la réflexion). Les règles à ne pas rater sont donc tenues par les données envoyées et par le code.
EFFORT_REDACTION = "low"


def consigne_automatique(dossier: Path) -> str:
    """Tout le nécessaire en un seul message : consigne + offre + extraits ciblés (jamais le profil entier)."""
    return (f"{CONSIGNE.read_text(encoding='utf-8')}\n\n"
            "Ici, tu n'as accès à aucun fichier : les deux fichiers sont recopiés ci-dessous. "
            "Les repères entre crochets ([CANDIDAT], [VILLE]…) remplacent des informations personnelles : recopie-les "
            "tels quels, ne les remplace jamais par un autre nom ou une autre ville (« 42 [VILLE] » reste « 42 [VILLE] »). "
            "Réponds UNIQUEMENT par le contenu YAML de contenu.yaml, sans bloc de code ni texte autour.\n\n"
            f"{entrees_pour_ia(dossier)}")


def consigne_copier_coller(dossiers: list[Path]) -> str:
    """Mode A : le message à coller dans Claude Code. Les fichiers de travail sont chiffrés, donc recopiés ici,
    masqués dossier par dossier (le même masque est refait à l'import de contenu.yaml)."""
    from app.dossier import RACINE, TRAVAIL
    from app.masque import masquer

    blocs = []
    for n, dossier in enumerate(dossiers, 1):
        chemin = Path(dossier).resolve() / TRAVAIL / "contenu.yaml"
        try:
            chemin = chemin.relative_to(RACINE)
        except ValueError:
            pass
        blocs.append(f"##### Dossier {n} : écris contenu.yaml dans {chemin}\n\n{masquer(entrees_pour_ia(dossier))[0]}")
    return ("Rédige ces dossiers de candidature. Ici, offre.txt et extraits_profil.yaml sont recopiés ci-dessous "
            "(sur le disque ils sont chiffrés : ne les cherche pas). Les repères entre crochets ([CANDIDAT], [VILLE]…) "
            "remplacent des informations personnelles : recopie-les tels quels. Pour chaque dossier, écris contenu.yaml "
            "à l'endroit indiqué, puis arrête-toi.\n\n"
            f"{CONSIGNE.read_text(encoding='utf-8')}\n\n" + "\n\n".join(blocs))


def lire_reponse(texte: str, profil: Profil, poste: str) -> Contenu:
    """La réponse de Claude -> Contenu vérifié. Lève ValueError avec un message lisible si elle est invalide."""
    texte = re.sub(r"^```(?:ya?ml)?\s*|\s*```$", "", texte.strip())
    try:
        contenu = Contenu.model_validate(yaml.safe_load(texte))
    except (yaml.YAMLError, ValidationError, TypeError) as e:
        raise ValueError(f"Réponse de Claude illisible : {str(e).splitlines()[0][:200]}") from e
    construire_cv(profil, contenu, poste)  # refuse tout identifiant absent du profil (règle n°1)
    return contenu


def estimer(racine: Path | None = None, memoire: Memoire | None = None) -> dict:
    """Coût estimé de « Lancer la rédaction » pour les dossiers en attente (calcul local, 0 token)."""
    from app import usage

    memoire = memoire or Memoire()
    totaux = memoire.bilan()
    n = totaux.get("redactions_auto", 0)
    sortie = round(totaux.get("tokens_redaction_sortie", 0) / n) if n else usage.SORTIE_REDACTION_DEFAUT
    attente = dossiers_en_attente(racine)
    tokens = sum(usage.estimer_tokens(consigne_automatique(d), sortie) for d in attente)
    return {"dossiers": len(attente), "tokens": tokens, "pct_session": usage.en_pourcentage(tokens),
            "base": f"moyenne de {n} rédaction(s) mesurée(s)" if n else "estimation par défaut, avant toute mesure"}


@dataclass
class BilanRedaction:
    rediges: list[str] = field(default_factory=list)
    erreurs: list[str] = field(default_factory=list)


CORRECTION = """Corrige {quoi}. Le code y a relevé ces problèmes :
{problemes}

Règles : corrige seulement ces points. N'ajoute aucun fait : tu peux retirer une phrase, resserrer, ou développer un
fait déjà écrit ; les seules données nouvelles permises sont celles-ci : {donnees}.
{longueur}
Aucun tiret long, presque aucun tiret court, ni liste, ni gras. Sans tics d'IA : pas d'importance proclamée
(« crucial », « joue un rôle clé », « s'inscrit dans »), pas de « non seulement… mais aussi », pas de phrase qui résume ;
un fait vrai plutôt qu'une formule. Ne nomme aucun outil d'IA de
rédaction ; pas d'anecdote d'enfance ; le poste n'est jamais un tremplin vers autre chose. Garde la première ligne
et la signature telles quelles.
Réponds UNIQUEMENT par le texte corrigé, sans texte autour.

TEXTE :
{texte}"""
CIBLES = {
    "lettre": ("cette lettre de motivation",
               "Corps (sans « Madame, Monsieur, » ni signature) : vise 230 à 250 mots, jamais plus de 270. Pour raccourcir, "
               "retire d'abord les répétitions et les phrases générales ; garde toujours ce que l'offre exige (langue, "
               "contrat, rythme, lieu) et la phrase sur ce qui manque au candidat."),
    "mail": ("ce mail qui accompagne le CV et la lettre",
             "Corps (entre « Madame, Monsieur, » et « Cordialement, ») : 90 à 130 mots, 3 paragraphes courts. Il nomme "
             "l'entreprise et dit une chose propre à elle (d'après les données) ; il assume le contrat, jamais « à défaut » "
             "ni un second contrat ; il annonce le CV et la lettre de motivation en pièces jointes. Si tu ajoutes une phrase, "
             "raccourcis-en une autre pour rester sous 130 mots."),
}


def _problemes(nom: str, contenu: Contenu, profil: Profil, infos: dict, texte_offre: str) -> list[str]:
    if nom == "lettre":
        return controler_lettre(contenu.lettre, profil, infos, texte_offre)
    if not contenu.mail:
        return []
    return controler_lettre(contenu.mail.corps, profil, infos, texte_offre, "mail") + contrat_oublie(
        contenu.mail.corps, profil, infos, "mail")


def corriger_lettre(contenu: Contenu, profil: Profil, infos: dict, texte_offre: str, lancer, modele: str,
                    memoire: Memoire | None = None) -> Contenu:
    """Une correction courte par texte (lettre, puis mail : le texte et ses problèmes, pas tout le dossier) si un
    contrôle échoue. Gardée seulement si elle règle des problèmes sans en créer ; sinon le texte d'origine reste et tu
    vois les avertissements. Jamais livré en silence."""
    activite = next((l.split(":", 1)[1].strip() for l in texte_offre.splitlines() if l.startswith("Activité :")), "")
    donnees = {k: v for k, v in {"poste": infos.get("poste"), "entreprise": infos.get("entreprise"), "activite": activite,
                                 "disponibilite": infos.get("disponibilite"), "contrat": infos.get("contrat"),
                                 "rythme_alternance": profil.recherche.rythme_alternance}.items() if v}
    premiere = lambda t: t.strip().splitlines()[0].strip() if t.strip() else ""  # noqa: E731
    for nom, (quoi, longueur) in CIBLES.items():
        problemes = _problemes(nom, contenu, profil, infos, texte_offre)
        if not problemes:
            continue
        texte = contenu.lettre if nom == "lettre" else contenu.mail.corps
        try:
            reponse, consommation = lancer(CORRECTION.format(quoi=quoi, problemes="\n".join(f"- {x}" for x in problemes),
                                                             donnees=donnees, longueur=longueur, texte=texte), modele=modele)
            change = {"lettre": reponse.strip()} if nom == "lettre" else {
                "mail": contenu.mail.model_dump() | {"corps": reponse.strip()}}
            corrige = Contenu.model_validate(contenu.model_dump() | change)
        except (ErreurIA, ValidationError):
            continue
        if memoire:
            memoire.noter("tokens_redaction_entree", consommation["entree"])
            memoire.noter("tokens_redaction_sortie", consommation["sortie"])
        nouveau = corrige.lettre if nom == "lettre" else corrige.mail.corps
        if premiere(nouveau) == premiere(texte) and len(_problemes(nom, corrige, profil, infos, texte_offre)) < len(problemes):
            contenu = corrige  # sinon : réponse hors sujet, ou pas meilleure
    return contenu


def rediger_tous(racine: Path | None = None, profil: Profil | None = None, memoire: Memoire | None = None,
                 lancer=None) -> BilanRedaction:
    """Rédige tous les dossiers en attente, un appel par dossier. S'arrête proprement si la limite d'usage est atteinte."""
    profil = profil or charger_profil()
    memoire = memoire or Memoire()
    lancer = lancer or partial(lancer_claude, effort=EFFORT_REDACTION)
    modele = charger_ia().modele or MODELE_REDACTION
    bilan = BilanRedaction()
    for dossier in dossiers_en_attente(racine):
        infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
        try:
            reponse, consommation = lancer(consigne_automatique(dossier), modele=modele)
            contenu = lire_reponse(reponse, profil, infos["poste"])
            contenu = corriger_lettre(contenu, profil, infos, lire_texte(fichier(dossier, "offre.txt")), lancer, modele,
                                      memoire)
        except ErreurIA as e:
            bilan.erreurs.append(str(e))
            if "Limite" in str(e) or "connecté" in str(e) or "introuvable" in str(e):
                break  # inutile d'insister sur les dossiers suivants
            continue
        except ValueError as e:
            bilan.erreurs.append(f"{dossier.name} : {e}")
            continue
        ecrire_texte(fichier(dossier, "contenu.yaml"),
                     yaml.safe_dump(contenu.model_dump(exclude_none=True), allow_unicode=True, sort_keys=False, width=120))
        generer_documents(dossier, profil=profil)
        memoire.noter("tokens_redaction_entree", consommation["entree"])
        memoire.noter("tokens_redaction_sortie", consommation["sortie"])
        memoire.noter("redactions_auto", 1)
        bilan.rediges.append(dossier.name)
    return bilan
