"""Les deux seuls points de contact avec Claude (CLAUDE.md : appel interchangeable).

Mode A (par défaut) : le programme prépare les fichiers, tu parles à Claude Code.
Mode B (étape 6) : appel de `claude -p`, après vérification du crédit Agent SDK.
"""

import os
from pathlib import Path

from app.dossier import consigne_claude
from app.jugement import CONSIGNE as CONSIGNE_JUGEMENT
from app.jugement import preparer_jugement

MODE = os.environ.get("MODE_CLAUDE", "A")


def juger_offres(memoire=None) -> str:
    """Mode A : écrit le lot (toutes les offres à juger, résumé du profil) et renvoie la phrase à dire à Claude Code.

    Ensuite : importer_jugement() lit code/donnees/jugement.json. Mode B (étape 6) : appel direct, mêmes fichiers.
    """
    if MODE != "A":
        raise NotImplementedError("Mode B : étape 6, après vérification du crédit Agent SDK.")
    _, nombre = preparer_jugement(memoire)
    if nombre == 0:
        return "Aucune offre à juger (ou plafond du jour atteint)."
    return f"Juge les nouvelles offres : {nombre} offres dans code/donnees/lot_a_juger.md, en suivant {CONSIGNE_JUGEMENT}"


def rediger_dossier(dossier: Path) -> str:
    """Mode A : renvoie la consigne à donner à Claude Code, qui écrira contenu.yaml."""
    if MODE == "A":
        return consigne_claude(dossier)
    raise NotImplementedError("Mode B : étape 6, après vérification du crédit Agent SDK.")
