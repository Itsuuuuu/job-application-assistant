"""Connexion à l'IA, réglée dans l'interface.

- Claude Code (par défaut) : mode « api » = automatique, le programme lance `claude -p` sur ton Mac,
  avec ton abonnement (mêmes limites d'usage que tes sessions) ; mode « manuel » = tu copies la consigne.
- Les autres fournisseurs sont enregistrés mais pas encore branchés (CLAUDE.md : aucune clé API payante).
- Une clé éventuelle va dans le Trousseau macOS, jamais dans un fichier ni dans git, et n'est jamais renvoyée.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

from app.profil import RACINE

CHEMIN_IA = RACINE / "donnees" / "ia.yaml"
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
    chemin = Path(chemin or CHEMIN_IA)
    if not chemin.exists():
        return ConfigIA()
    return ConfigIA.model_validate(yaml.safe_load(chemin.read_text(encoding="utf-8")) or {})


def enregistrer_ia(config: ConfigIA, chemin: Path | None = None) -> None:
    chemin = Path(chemin or CHEMIN_IA)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(yaml.safe_dump(config.model_dump(), sort_keys=False), encoding="utf-8")


# --- Trousseau macOS (commande `security`, fournie avec macOS) -------------------

def enregistrer_cle(fournisseur: str, cle: str) -> None:
    resultat = subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE_TROUSSEAU, "-a", fournisseur,
                               "-w", cle], capture_output=True, text=True)
    if resultat.returncode != 0:
        raise ErreurIA("Impossible d'enregistrer la clé dans le Trousseau macOS.")


def cle_definie(fournisseur: str) -> bool:
    resultat = subprocess.run(["security", "find-generic-password", "-s", SERVICE_TROUSSEAU, "-a", fournisseur],
                              capture_output=True, text=True)
    return resultat.returncode == 0


def etat(config: ConfigIA | None = None) -> dict:
    """Ce que voit l'interface : la configuration, et seulement si une clé existe (jamais la clé)."""
    config = config or charger_ia()
    besoin_cle = config.fournisseur not in ("claude_code", "ollama")
    return config.model_dump() | {"cle_definie": besoin_cle and cle_definie(config.fournisseur)}


# --- Claude Code en automatique ----------------------------------------------------

def lancer_claude(consigne: str, modele: str = "", delai: int = 900) -> tuple[str, dict]:
    """Lance `claude -p` sans aucun outil (il ne peut ni lire ni écrire de fichier) : texte en entrée, texte en sortie.

    Renvoie (réponse, consommation). Lève ErreurIA si Claude Code est absent, en erreur ou à court de limite d'usage.
    """
    if not shutil.which("claude"):
        raise ErreurIA("La commande « claude » est introuvable : installe Claude Code ou passe en mode copier-coller.")
    commande = ["claude", "-p", "--output-format", "json", "--no-session-persistence", "--tools", ""]
    if modele:
        commande += ["--model", modele]
    try:
        resultat = subprocess.run(commande, input=consigne, capture_output=True, text=True, timeout=delai, cwd=RACINE)
    except subprocess.TimeoutExpired as e:
        raise ErreurIA(f"Claude Code n'a pas répondu en {delai // 60} minutes.") from e
    try:
        sortie = json.loads(resultat.stdout)
    except json.JSONDecodeError:
        sortie = {"is_error": True, "result": (resultat.stdout or resultat.stderr).strip()}
    texte = str(sortie.get("result", ""))
    if resultat.returncode != 0 or sortie.get("is_error"):
        if LIMITE.search(texte + resultat.stderr):
            raise ErreurIA("Limite d'usage de ton abonnement atteinte : réessaie plus tard ou passe en copier-coller.")
        if re.search(r"authenticat|log ?in|oauth", texte + resultat.stderr, re.I):
            raise ErreurIA("Claude Code n'est pas connecté à ton compte : ouvre le Terminal, tape « claude », "
                           "puis /login, et réessaie.")
        raise ErreurIA(f"Claude Code a renvoyé une erreur : {(texte or resultat.stderr).strip()[:300]}")
    usage = sortie.get("usage") or {}
    return texte.strip(), {
        "entree": usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0),
        "sortie": usage.get("output_tokens", 0),
    }


def tester(config: ConfigIA | None = None) -> str:
    config = config or charger_ia()
    if config.mode == "manuel":
        return "Mode copier-coller : rien à tester ici."
    if config.fournisseur == "claude_code":
        reponse, _ = lancer_claude("Réponds uniquement par : connexion OK", modele=config.modele or "haiku", delai=120)
        return f"Claude Code répond : {reponse}"
    if config.fournisseur != "ollama" and not cle_definie(config.fournisseur):
        raise ErreurIA("Ajoute une clé API pour tester la connexion.")
    raise ErreurIA("Ce fournisseur n'est pas encore branché : pour l'instant, seul Claude Code fonctionne.")
