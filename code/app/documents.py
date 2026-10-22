"""Bibliothèque de documents : le dossier mes_documents/, rangé par type (cv/, diplomes/, projets/, objectifs/, autres/).

Les fichiers ajoutés par l'interface y sont copiés sous leur vrai nom, et ceux que l'utilisateur y dépose lui-même
dans le Finder apparaissent automatiquement : la liste est relue à chaque fois. Un index caché garde seulement
l'identifiant et la case « utilisé » de chaque fichier.

Règle n°1 : ces fichiers ne sont PAS des sources de faits pour le CV ou la lettre (la source reste le profil).
Le CV sert à préparer un brouillon de profil, que l'utilisateur relit ; les documents « objectif » utilisés
ajoutent un court extrait au lot de jugement.
"""

import json
import re
import uuid
from datetime import date
from pathlib import Path

from app.lecture import ErreurLecture, lire_fichier
from app.offres import tronquer
from app.profil import MES_DOCUMENTS
from app.securite import copie_en_clair, ecrire_octets, ecrire_texte, lire_texte, taille_en_clair

DOSSIER_DOCUMENTS = MES_DOCUMENTS
SOUS_DOSSIERS = {"cv": "cv", "diplome": "diplomes", "projet": "projets", "objectif": "objectifs", "autre": "autres"}
CATEGORIES = set(SOUS_DOSSIERS)
INDEX = ".index.json"


def _racine(dossier: Path | None) -> Path:
    return Path(dossier or DOSSIER_DOCUMENTS)


def _lire_index(racine: Path) -> dict:
    chemin = racine / INDEX
    return json.loads(lire_texte(chemin)) if chemin.exists() else {}


def _ecrire_index(racine: Path, index: dict) -> None:
    racine.mkdir(parents=True, exist_ok=True)
    ecrire_texte(racine / INDEX, json.dumps(index, ensure_ascii=False, indent=1))


def _fichiers(racine: Path):
    """(catégorie, chemin) de chaque document présent dans les sous-dossiers."""
    for categorie, sous_dossier in SOUS_DOSSIERS.items():
        dossier = racine / sous_dossier
        if dossier.is_dir():
            for f in sorted(dossier.iterdir()):
                if f.is_file() and not f.name.startswith("."):
                    yield categorie, f


def lister(dossier: Path | None = None) -> list[dict]:
    """Les documents présents, y compris ceux déposés à la main. L'index suit les fichiers, pas l'inverse."""
    racine = _racine(dossier)
    ancien = _lire_index(racine)
    par_chemin = {v["chemin"]: (cle, v) for cle, v in ancien.items()}
    index, documents = {}, []
    for categorie, f in _fichiers(racine):
        relatif = str(f.relative_to(racine))
        id_, infos = par_chemin.get(relatif, (uuid.uuid4().hex[:12], {"utilise": True}))
        index[id_] = {"chemin": relatif, "utilise": infos.get("utilise", True)}
        documents.append({"id": id_, "nom": f.name, "categorie": categorie, "taille": taille_en_clair(f),
                          "date": date.fromtimestamp(f.stat().st_mtime).isoformat(), "utilise": index[id_]["utilise"]})
    if index != ancien:
        _ecrire_index(racine, index)
    return sorted(documents, key=lambda d: d["date"], reverse=True)


def ajouter(nom: str, contenu: bytes, categorie: str, dossier: Path | None = None) -> dict:
    if categorie not in CATEGORIES:
        raise ValueError(f"Catégorie inconnue : {categorie} ({', '.join(sorted(CATEGORIES))})")
    racine = _racine(dossier)
    cible = racine / SOUS_DOSSIERS[categorie]
    cible.mkdir(parents=True, exist_ok=True)
    nom_sur = re.sub(r"[^\w.\- ()]", "_", Path(nom).name) or "document"
    chemin, n = cible / nom_sur, 2
    while chemin.exists():  # jamais écraser un document déjà là
        chemin = cible / f"{Path(nom_sur).stem} ({n}){Path(nom_sur).suffix}"
        n += 1
    ecrire_octets(chemin, contenu)
    return next(d for d in lister(racine) if d["nom"] == chemin.name and d["categorie"] == categorie)


def _chemin(racine: Path, id_: str) -> Path:
    lister(racine)
    entree = _lire_index(racine).get(id_)
    if entree is None:
        raise KeyError("Document introuvable.")
    return racine / entree["chemin"]


def utiliser(id_: str, utilise: bool, dossier: Path | None = None) -> None:
    racine = _racine(dossier)
    _chemin(racine, id_)
    index = _lire_index(racine)
    index[id_]["utilise"] = bool(utilise)
    _ecrire_index(racine, index)


def supprimer(id_: str, dossier: Path | None = None) -> None:
    """Retire le document de mes_documents/ (il part à la corbeille de Python : supprimé du disque)."""
    racine = _racine(dossier)
    _chemin(racine, id_).unlink(missing_ok=True)
    lister(racine)


def texte(id_: str, dossier: Path | None = None) -> str:
    racine = _racine(dossier)
    with copie_en_clair(_chemin(racine, id_)) as chemin:
        return lire_fichier(chemin, chemin.name)[1]


def objectifs(dossier: Path | None = None, longueur: int = 600) -> str:
    """Court extrait des documents « objectif » utilisés, pour le lot de jugement (tokens limités)."""
    racine = _racine(dossier)
    textes = []
    for d in lister(racine):
        if d["categorie"] == "objectif" and d["utilise"]:
            try:
                textes.append(texte(d["id"], racine))
            except ErreurLecture:
                continue
    return tronquer(" ".join(" ".join(t.split()) for t in textes), longueur) if textes else ""
