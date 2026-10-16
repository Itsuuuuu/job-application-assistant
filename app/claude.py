"""Les deux seuls points de contact avec Claude (CLAUDE.md : appel interchangeable).

Mode A (par défaut) : le programme prépare les fichiers, tu parles à Claude Code.
Mode B (étape 6) : appel de `claude -p`, après vérification du crédit Agent SDK.
"""

import os
from pathlib import Path

from app.dossier import consigne_claude

MODE = os.environ.get("MODE_CLAUDE", "A")


def juger_offres(offres, resume_profil):
    raise NotImplementedError("Jugement en lot : étape 5.")


def rediger_dossier(dossier: Path) -> str:
    """Mode A : renvoie la consigne à donner à Claude Code, qui écrira contenu.yaml."""
    if MODE == "A":
        return consigne_claude(dossier)
    raise NotImplementedError("Mode B : étape 6, après vérification du crédit Agent SDK.")
