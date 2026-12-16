"""Connexion à l'IA, réglée dans l'interface.

- Claude Code (par défaut) : mode « api » = automatique, le programme lance `claude -p` sur ton Mac,
  avec ton abonnement (mêmes limites d'usage que tes sessions) ; mode « manuel » = tu copies la consigne.
- Les autres fournisseurs sont enregistrés mais pas encore branchés (CLAUDE.md : aucune clé API payante).
- Une clé éventuelle va dans le Trousseau macOS, jamais dans un fichier ni dans git, et n'est jamais renvoyée.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

from app import usage
from app.profil import DONNEES

CHEMIN_IA = DONNEES / "ia.yaml"
SERVICE_TROUSSEAU = "assistant-candidature"
LIMITE = re.compile(r"usage limit|rate limit|limit reached|quota|too many requests|limite", re.I)


class ErreurIA(Exception):
    """Message lisible, affiché tel quel par l'interface."""


class ConfigIA(BaseModel):
    fournisseur: Literal["claude_code", "anthropic", "openai", "google", "mistral", "ollama", "custom"] = "claude_code"
    modele: str = ""
    url_base: str = ""
    mode: Literal["api", "manuel"] = "api"


def charger_ia(chemin: Path | None = None) -> ConfigIA:
    """Réglage enregistré, sinon : automatique si Claude Code est installé sur cet ordinateur, copier-coller sinon."""
    chemin = Path(chemin or CHEMIN_IA)
    if not chemin.exists():
        return ConfigIA(mode="api" if shutil.which("claude") else "manuel")
    return ConfigIA.model_validate(yaml.safe_load(chemin.read_text(encoding="utf-8")) or {})


def enregistrer_ia(config: ConfigIA, chemin: Path | None = None) -> None:
    chemin = Path(chemin or CHEMIN_IA)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(yaml.safe_dump(config.model_dump(), sort_keys=False), encoding="utf-8")


# --- Trousseau macOS (commande `security`, fournie avec macOS) -------------------

def enregistrer_cle(fournisseur: str, cle: str) -> None:
    if not shutil.which("security"):
        raise ErreurIA("L'enregistrement d'une clé passe par le Trousseau de macOS : il n'est pas disponible ici.")
    resultat = subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE_TROUSSEAU, "-a", fournisseur,
                               "-w", cle], capture_output=True, text=True)
    if resultat.returncode != 0:
        raise ErreurIA("Impossible d'enregistrer la clé dans le Trousseau macOS.")


def cle_definie(fournisseur: str) -> bool:
    if not shutil.which("security"):  # pas de Trousseau (autre système que macOS)
        return False
    resultat = subprocess.run(["security", "find-generic-password", "-s", SERVICE_TROUSSEAU, "-a", fournisseur],
                              capture_output=True, text=True)
    return resultat.returncode == 0


def etat(config: ConfigIA | None = None) -> dict:
    """Ce que voit l'interface : la configuration, et seulement si une clé existe (jamais la clé)."""
    config = config or charger_ia()
    besoin_cle = config.fournisseur not in ("claude_code", "ollama")
    return config.model_dump() | {"cle_definie": besoin_cle and cle_definie(config.fournisseur)}


# --- Claude Code en automatique ----------------------------------------------------

def env_propre() -> dict:
    """Environnement sans les variables CLAUDE*/ANTHROPIC* : si le serveur a été lancé depuis l'app Claude,
    elles feraient croire à `claude -p` qu'il tourne dans une session de l'app (et pourraient viser une clé API)."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}


def verifier_connexion() -> None:
    """Message précis si la commande `claude` du Terminal n'est pas connectée à ton compte."""
    resultat = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True, timeout=30, env=env_propre())
    try:
        connecte = json.loads(resultat.stdout).get("loggedIn", True)
    except json.JSONDecodeError:
        return  # format inconnu : on laisse `claude -p` répondre lui-même
    if not connecte:
        raise ErreurIA("La commande « claude » du Terminal n'est pas connectée à ton compte (c'est indépendant de "
                       "l'app Claude). Ouvre le Terminal, tape « claude auth login », connecte-toi avec ton compte "
                       "Claude Pro, puis réessaie.")


SYSTEME = "Tu suis strictement la consigne fournie et tu réponds uniquement par ce qu'elle demande, sans texte autour."


def _lire_flux(stdout: str) -> tuple[dict | None, dict | None]:
    """(ligne du résultat, état de l'abonnement) dans le flux JSON, même entouré de lignes de journal."""
    resultat = abonnement = None
    for ligne in stdout.splitlines():
        try:
            donnees = json.loads(ligne)
        except json.JSONDecodeError:
            continue
        if not isinstance(donnees, dict):
            continue
        if donnees.get("type") == "rate_limit_event":
            abonnement = donnees.get("rate_limit_info")
        elif "result" in donnees:
            resultat = donnees
    return resultat, abonnement


def lancer_claude(consigne: str, modele: str = "", delai: int = 900, systeme: str = SYSTEME,
                  outils: str = "", effort: str = "") -> tuple[str, dict]:
    """Lance `claude -p` sans aucun outil (il ne peut ni lire ni écrire de fichier) : texte en entrée, texte en sortie.

    `outils` : seule exception, « WebSearch,WebFetch » pour chercher une adresse publiée sur le web (app/adresses.py) ;
    toujours sans accès aux fichiers ni aux commandes.

    Économie de tokens (CLAUDE.md, priorité n°1) : instruction système courte au lieu de celle de Claude Code,
    aucun serveur MCP ni compétence, et lancement depuis un dossier neutre pour qu'aucun CLAUDE.md ne soit chargé.
    Mesuré : environ 400 tokens d'entrée pour une question d'une ligne, contre 6 500 sans ces réglages.

    Pseudonymisation (app/masque.py) : ton nom, ta ville, ton téléphone, ton mail et tes liens sont remplacés par
    des repères avant l'envoi, puis remis dans la réponse ici. L'IA ne sait jamais qui tu es.

    Renvoie (réponse, consommation). Lève ErreurIA si Claude Code est absent, en erreur ou à court de limite d'usage.
    """
    from app.masque import demasquer, masquer

    if outils and set(outils.split(",")) - {"WebSearch", "WebFetch"}:
        raise ErreurIA("Seules la recherche web et la lecture de pages peuvent être autorisées.")
    if not shutil.which("claude"):
        raise ErreurIA("La commande « claude » est introuvable : installe Claude Code ou passe en mode copier-coller.")
    verifier_connexion()
    consigne, table = masquer(consigne)
    commande = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence", "--tools", outils,
                "--system-prompt", systeme, "--strict-mcp-config", "--disable-slash-commands"]
    if outils:
        commande += ["--allowedTools", outils]
    if modele:
        commande += ["--model", modele]
    if effort:  # moins de réflexion = moins de tokens (low, medium, high)
        commande += ["--effort", effort]
    try:
        resultat = subprocess.run(commande, input=consigne, capture_output=True, text=True, timeout=delai,
                                  cwd=tempfile.gettempdir(), env=env_propre())
    except subprocess.TimeoutExpired as e:
        raise ErreurIA(f"Claude Code n'a pas répondu en {delai // 60} minutes.") from e
    if effort and resultat.returncode != 0 and re.search(r"unknown option.*effort", resultat.stderr + resultat.stdout, re.I):
        return lancer_claude(demasquer(consigne, table), modele, delai, systeme, outils)  # Claude Code trop ancien : sans réglage
    sortie, abonnement = _lire_flux(resultat.stdout)
    sortie = sortie or {"is_error": True, "result": (resultat.stdout or resultat.stderr).strip()[-500:]}
    texte = str(sortie.get("result", ""))
    if resultat.returncode != 0 or sortie.get("is_error"):
        if LIMITE.search(texte + resultat.stderr) or (abonnement or {}).get("status") == "rejected":
            raise ErreurIA("Limite d'usage de ton abonnement atteinte : réessaie plus tard ou passe en copier-coller.")
        if re.search(r"authenticat|log ?in|oauth", texte + resultat.stderr, re.I):
            raise ErreurIA("Claude Code n'est pas connecté à ton compte : ouvre le Terminal, tape "
                           "« claude auth login », connecte-toi, puis réessaie.")
        raise ErreurIA(f"Claude Code a renvoyé une erreur : {(texte or resultat.stderr).strip()[:300]}")
    tokens = sortie.get("usage") or {}
    consommation = {
        "entree": tokens.get("input_tokens", 0) + tokens.get("cache_read_input_tokens", 0)
        + tokens.get("cache_creation_input_tokens", 0),
        "sortie": tokens.get("output_tokens", 0),
    }
    usage.compter("claude_code", consommation["entree"], consommation["sortie"])
    if abonnement:  # % réel de ta session de 5 h et de ta semaine, gardé pour l'interface
        usage.enregistrer(abonnement, consommation["entree"] + consommation["sortie"])
    return demasquer(texte.strip(), table), consommation


NOMS = {"claude_code": "Claude Code", "anthropic": "Claude (API)", "openai": "OpenAI", "google": "Gemini",
        "mistral": "Mistral", "ollama": "Ollama", "custom": "cette IA"}
BRANCHES = {"claude_code"}  # fournisseurs utilisables en connexion directe ; les autres marchent en copier-coller


def verifier_config(config: ConfigIA) -> None:
    """Refuse une connexion directe à une IA pas encore branchée (elle casserait le jugement et la rédaction)."""
    if config.mode == "api" and config.fournisseur not in BRANCHES:
        raise ErreurIA(f"{NOMS[config.fournisseur]} n'est pas encore branché en connexion directe : choisis Claude Code, "
                       f"ou le mode « Copier-coller » (tu donnes toi-même les consignes à {NOMS[config.fournisseur]}).")


def tester(config: ConfigIA | None = None) -> str:
    """Teste la configuration donnée (ta saisie), sans rien enregistrer ; sinon celle qui est enregistrée."""
    config = config or charger_ia()
    verifier_config(config)
    if config.mode == "manuel":
        return "Mode copier-coller : rien à tester ici."
    if config.fournisseur == "claude_code":
        reponse, _ = lancer_claude("Réponds uniquement par : connexion OK", modele=config.modele or "haiku", delai=120)
        return f"Claude Code répond : {reponse}"
    if config.fournisseur != "ollama" and not cle_definie(config.fournisseur):
        raise ErreurIA("Ajoute une clé API pour tester la connexion.")
    raise ErreurIA("Ce fournisseur n'est pas encore branché : pour l'instant, seul Claude Code fonctionne.")
