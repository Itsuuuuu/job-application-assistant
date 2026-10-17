"""Bibliothèque de documents (CV, diplômes, projets, objectifs…), rangée dans profil/documents/ (privé, hors git).

Règle n°1 : ces fichiers ne sont PAS des sources de faits pour le CV ou la lettre (la source reste profil.yaml).
Seuls les documents « objectif » marqués utilisés servent : un court extrait est ajouté au lot de jugement,
pour que Claude sache ce que tu vises.
"""

import json
import re
import uuid
from datetime import date
from pathlib import Path

from app.lecture import ErreurLecture, lire_fichier
from app.offres import tronquer
from app.profil import RACINE

DOSSIER_DOCUMENTS = RACINE / "profil" / "documents"
CATEGORIES = {"cv", "diplome", "projet", "objectif", "autre"}


def _index(dossier: Path) -> Path:
    return dossier / "index.json"


def lister(dossier: Path | None = None) -> list[dict]:
    dossier = Path(dossier or DOSSIER_DOCUMENTS)
    if not _index(dossier).exists():
        return []
    return json.loads(_index(dossier).read_text(encoding="utf-8"))


def _enregistrer_index(dossier: Path, documents: list[dict]) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    _index(dossier).write_text(json.dumps(documents, ensure_ascii=False, indent=1), encoding="utf-8")


def ajouter(nom: str, contenu: bytes, categorie: str, dossier: Path | None = None) -> dict:
    if categorie not in CATEGORIES:
        raise ValueError(f"Catégorie inconnue : {categorie} ({', '.join(sorted(CATEGORIES))})")
    dossier = Path(dossier or DOSSIER_DOCUMENTS)
    nom_sur = re.sub(r"[^\w.\- ]", "_", Path(nom).name) or "document"
    document = {"id": uuid.uuid4().hex[:12], "nom": nom_sur, "categorie": categorie, "taille": len(contenu),
                "date": date.today().isoformat(), "utilise": True}
    (dossier / categorie).mkdir(parents=True, exist_ok=True)
    (dossier / categorie / f"{document['id']}_{nom_sur}").write_bytes(contenu)
    _enregistrer_index(dossier, [document] + lister(dossier))
    return document


def _trouver(documents: list[dict], id_: str) -> dict:
    for d in documents:
        if d["id"] == id_:
            return d
    raise KeyError("Document introuvable.")


def utiliser(id_: str, utilise: bool, dossier: Path | None = None) -> None:
    dossier = Path(dossier or DOSSIER_DOCUMENTS)
    documents = lister(dossier)
    _trouver(documents, id_)["utilise"] = bool(utilise)
    _enregistrer_index(dossier, documents)


def supprimer(id_: str, dossier: Path | None = None) -> None:
    """Retire le document de la bibliothèque et efface sa copie dans profil/documents/ (ton original n'est pas touché)."""
    dossier = Path(dossier or DOSSIER_DOCUMENTS)
    documents = lister(dossier)
    document = _trouver(documents, id_)
    (dossier / document["categorie"] / f"{document['id']}_{document['nom']}").unlink(missing_ok=True)
    _enregistrer_index(dossier, [d for d in documents if d["id"] != id_])


def objectifs(dossier: Path | None = None, longueur: int = 600) -> str:
    """Court extrait des documents « objectif » utilisés, pour le lot de jugement (tokens limités)."""
    dossier = Path(dossier or DOSSIER_DOCUMENTS)
    textes = []
    for d in lister(dossier):
        if d["categorie"] == "objectif" and d["utilise"]:
            try:
                textes.append(lire_fichier(dossier / "objectif" / f"{d['id']}_{d['nom']}", d["nom"])[1])
            except ErreurLecture:
                continue
    return tronquer(" ".join(" ".join(t.split()) for t in textes), longueur) if textes else ""
