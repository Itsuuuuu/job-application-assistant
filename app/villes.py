"""Autocomplétion des villes, hors ligne, à partir du fichier officiel des communes.

Le fichier est téléchargé une seule fois depuis geo.api.gouv.fr (API officielle, gratuite)
puis gardé dans donnees/communes.json : ensuite, plus aucun appel réseau à chaque frappe.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import requests

from app.profil import RACINE

CHEMIN_COMMUNES = RACINE / "donnees" / "communes.json"
URL = "https://geo.api.gouv.fr/communes"


def _norme(texte: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return " ".join(re.split(r"[\s\-']+", ascii_)).strip()


def _telecharger(chemin: Path) -> None:
    reponse = requests.get(URL, params={"fields": "nom,codeDepartement,population", "format": "json"}, timeout=60)
    reponse.raise_for_status()
    communes = [[c["nom"], c.get("codeDepartement", ""), c.get("population") or 0] for c in reponse.json()]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(communes, ensure_ascii=False), encoding="utf-8")


@lru_cache(maxsize=1)
def _communes(chemin: Path = CHEMIN_COMMUNES) -> list[tuple[str, str, int, str]]:
    if not chemin.exists():
        _telecharger(chemin)
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    return [(nom, dep, pop, _norme(nom)) for nom, dep, pop in donnees]


def suggerer(q: str, limite: int = 8, communes=None) -> list[dict]:
    """D'abord les noms qui commencent par q, puis ceux dont un mot commence par q ; les plus peuplées d'abord."""
    q = _norme(q)
    if not q:
        return []
    debut, mot = [], []
    for nom, dep, pop, norme in communes if communes is not None else _communes():
        if norme == q:
            continue  # déjà exactement ce qui est tapé
        if norme.startswith(q):
            debut.append((pop, nom, dep))
        elif any(m.startswith(q) for m in norme.split()):
            mot.append((pop, nom, dep))
    resultat = sorted(debut, key=lambda x: -x[0]) + sorted(mot, key=lambda x: -x[0])
    return [{"nom": nom, "dep": dep} for _, nom, dep in resultat[:limite]]
