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
from app.dossier import controler_lettre, entrees_pour_ia, fichier, generer_documents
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


CORRECTION = """Corrige cette lettre de motivation. Le code y a relevé ces problèmes :
{problemes}

Règles : corrige seulement ces points. N'ajoute aucun fait : tu peux retirer une phrase, resserrer, ou développer un
fait déjà écrit dans la lettre ; les seules données nouvelles permises sont celles-ci : {donnees}.
Corps (sans « Madame, Monsieur, » ni signature) : vise 230 à 250 mots, jamais plus de 270. Pour raccourcir, retire
d'abord les répétitions et les phrases générales ; garde toujours ce que l'offre exige (langue, contrat, rythme, lieu)
et la phrase sur ce qui manque au candidat. Aucun tiret long, presque aucun
tiret court (des virgules), ni liste, ni gras. Ne nomme aucun outil d'IA de rédaction ; pas d'anecdote d'enfance ; le
poste n'est jamais un tremplin vers autre chose. Garde la première ligne et la signature telles quelles.
Réponds UNIQUEMENT par la lettre corrigée, sans texte autour.

LETTRE :
{lettre}"""


def corriger_lettre(contenu: Contenu, profil: Profil, infos: dict, texte_offre: str, lancer, modele: str,
                    memoire: Memoire | None = None) -> Contenu:
    """Une seule correction, courte (la lettre et les problèmes, pas tout le dossier), si un contrôle échoue.
    Gardée seulement si elle règle des problèmes sans en créer ; sinon la lettre d'origine reste et tu vois
    les avertissements. Jamais livré en silence."""
    problemes = controler_lettre(contenu.lettre, profil, infos, texte_offre)
    if not problemes:
        return contenu
    donnees = {k: v for k, v in {"poste": infos.get("poste"), "entreprise": infos.get("entreprise"),
                                 "disponibilite": infos.get("disponibilite"), "contrat": infos.get("contrat"),
                                 "rythme_alternance": profil.recherche.rythme_alternance}.items() if v}
    try:
        reponse, consommation = lancer(CORRECTION.format(problemes="\n".join(f"- {x}" for x in problemes),
                                                         donnees=donnees, lettre=contenu.lettre), modele=modele)
        corrige = Contenu.model_validate(contenu.model_dump() | {"lettre": reponse.strip()})
    except (ErreurIA, ValidationError):
        return contenu
    if memoire:
        memoire.noter("tokens_redaction_entree", consommation["entree"])
        memoire.noter("tokens_redaction_sortie", consommation["sortie"])
    premiere = lambda t: t.strip().splitlines()[0].strip() if t.strip() else ""  # noqa: E731
    apres = controler_lettre(corrige.lettre, profil, infos, texte_offre)
    if premiere(corrige.lettre) != premiere(contenu.lettre) or len(apres) >= len(problemes):
        return contenu  # réponse hors sujet, ou pas meilleure
    return corrige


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
