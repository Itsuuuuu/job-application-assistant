"""Base de projets : le dossier mes_projets/, un fichier YAML par projet (chiffré, comme toutes tes données).

C'est la seule source des projets : le formulaire « Mon profil » les lit et les écrit ici, et un fichier .yaml
déposé à la main dans le Finder est pris en compte (puis chiffré au lancement suivant). Pour chaque offre,
le code classe les projets selon les mots qu'ils partagent avec l'offre (0 token) et seuls les plus pertinents
partent dans les extraits envoyés à l'IA, qui choisit ensuite ceux à mettre dans le CV.
"""

import re
import unicodedata
from pathlib import Path

import yaml

from app.profil import RACINE

DOSSIER = RACINE / "mes_projets"
LISEZ_MOI = "LISEZ-MOI.md"
MAX_PERTINENTS = 6  # projets envoyés à l'IA pour une offre : elle en garde 2 à 4
MOTS_VIDES = {"avec", "pour", "dans", "des", "les", "une", "sur", "par", "aux", "est", "son", "ses", "qui", "que",
              "the", "and", "for", "with", "projet", "projets", "mise", "place", "plus", "tout", "tous", "cette"}


# Ordre des champs dans le formulaire « Mon profil » (un projet ajouté reprend ces champs, vides).
CHAMPS = {"id": "", "nom": "", "periode": "", "contexte": "", "technos": [], "faits": [], "lien": "", "angles": [],
          "travail_en_equipe": False, "ma_part": ""}


def normaliser(projet: dict) -> dict:
    """Tous les champs, dans l'ordre du formulaire ; un projet sans identifiant en reçoit un, tiré de son nom."""
    p = {k: (projet.get(k) if projet.get(k) is not None else v) for k, v in CHAMPS.items()} | \
        {k: v for k, v in projet.items() if k not in CHAMPS}
    if not p["id"]:
        base = unicodedata.normalize("NFKD", str(p["nom"]).lower()).encode("ascii", "ignore").decode()
        p["id"] = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:40] or "projet"
    return p


def _dossier(dossier: Path | None) -> Path:
    return Path(dossier or DOSSIER)  # lu à l'appel : les tests le redirigent


def _fichiers(dossier: Path) -> list[Path]:
    if not dossier.is_dir():
        return []
    return sorted(f for f in dossier.iterdir() if f.is_file() and f.suffix in (".yaml", ".yml")
                  and not f.name.startswith((".", "_")))


def charger(dossier: Path | None = None) -> tuple[list[dict], list[str]]:
    """(projets, problèmes) : un fichier illisible ou incomplet est signalé, jamais inventé ni corrigé."""
    from app.securite import ErreurChiffrement, lire_texte

    projets, problemes = [], []
    for f in _fichiers(_dossier(dossier)):
        try:
            donnees = yaml.safe_load(lire_texte(f))
        except (yaml.YAMLError, ErreurChiffrement, UnicodeDecodeError) as e:
            problemes.append(f"mes_projets/{f.name} illisible : {str(e).splitlines()[0][:120]}")
            continue
        if not isinstance(donnees, dict) or not donnees.get("nom") or not donnees.get("faits"):
            problemes.append(f"mes_projets/{f.name} : il faut au moins « nom » et « faits ».")
            continue
        donnees.setdefault("id", f.stem)
        donnees.setdefault("angles", [])
        projets.append(donnees)
    return projets, problemes


def fusion(anciens: list[dict] | None, dossier: Path | None = None) -> list[dict]:
    """Les projets de mes_projets/, plus ceux encore écrits dans le profil (ancienne version) qui n'y sont pas."""
    projets, _ = charger(dossier)
    connus = {p["id"] for p in projets}
    return [normaliser(p) for p in projets + [p for p in anciens or [] if p.get("id") not in connus]]


def _nom_de_fichier(id_: str) -> str:
    return re.sub(r"[^\w-]", "_", id_)[:80] + ".yaml"


def enregistrer_tous(projets: list[dict], dossier: Path | None = None) -> None:
    """mes_projets/ devient exactement cette liste (celle du formulaire) : un fichier par projet, chiffré."""
    from app.securite import ecrire_texte

    dossier = _dossier(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    gardes = set()
    for p in map(normaliser, projets):
        nom = _nom_de_fichier(p["id"])
        gardes.add(nom)
        ecrire_texte(dossier / nom, yaml.safe_dump(p, allow_unicode=True, sort_keys=False, width=120))
    for f in _fichiers(dossier):
        if f.name not in gardes:
            f.unlink()


def migrer_du_profil(dossier: Path | None = None) -> int:
    """Une fois : les projets écrits dans profil.yaml passent dans mes_projets/. Renvoie le nombre déplacé."""
    from app import profil as _profil
    from app.securite import ecrire_texte, lire_texte

    chemin = _profil.CHEMIN_PROFIL
    if not chemin.exists():
        return 0
    donnees = yaml.safe_load(lire_texte(chemin)) or {}
    anciens = donnees.get("projets") or []
    if not anciens or (donnees.get("identite") or {}).get("nom") == "Prénom Nom":  # profil modèle : rien à déplacer
        return 0
    enregistrer_tous(fusion(anciens, dossier), dossier)
    donnees.pop("projets")
    ecrire_texte(chemin, yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120))
    return len(anciens)


# --- Les plus pertinents pour une offre (0 token) ---------------------------------------------------

def _mots(texte: str) -> set[str]:
    texte = unicodedata.normalize("NFKD", texte.lower()).encode("ascii", "ignore").decode()
    return {m for m in re.findall(r"[a-z0-9+#.]{3,}", texte) if m not in MOTS_VIDES} | \
           {m for m in re.findall(r"\b(?:c#|c\+\+|go|r|ia|ai|ux|ui|qa)\b", texte)}


def score(projet, texte_offre: str) -> int:
    """Nombre de mots du projet (nom, technos, faits) qu'on retrouve dans l'offre ; les technos comptent double."""
    offre = _mots(texte_offre)
    get = projet.get if isinstance(projet, dict) else lambda k, d=None: getattr(projet, k, d)
    technos = _mots(" ".join(get("technos", None) or []))
    autres = _mots(" ".join([get("nom", "") or ""] + list(get("faits", []) or []) + [get("contexte", "") or ""]))
    return 2 * len(technos & offre) + len((autres - technos) & offre)


def pertinents(projets: list, texte_offre: str, n: int = MAX_PERTINENTS) -> list:
    """Les n projets qui partagent le plus de mots avec l'offre (à égalité : l'ordre de la base)."""
    classes = sorted(enumerate(projets), key=lambda ip: (-score(ip[1], texte_offre), ip[0]))
    return [p for _, p in classes[:n]]
