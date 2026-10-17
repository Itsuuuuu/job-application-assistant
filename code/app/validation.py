"""Écran de validation : la liste des dossiers et leur statut. Tu gardes le dernier mot (envoi : voir app/envoi.py)."""

from pathlib import Path

import yaml

from app import dossier as _dossier
from app.dossier import CONSIGNE, TRAVAIL, fichier
from app.profil import RACINE

# Statuts que tu choisis. « modifié », « à générer »... sont calculés à partir des fichiers.
STATUTS_CHOISIS = {"a_relire", "valide", "envoye", "supprime"}


def _infos(dossier: Path) -> dict:
    return yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))


def _ecarts(dossier: Path) -> list[str]:
    fiche = fichier(dossier, "fiche.md")
    section = fiche.read_text(encoding="utf-8").partition("## Écarts avec mon profil")[2] if fiche.exists() else ""
    ecarts = [l[2:] for l in section.splitlines() if l.startswith("- ") and l != "- Aucun écart relevé."]
    ferme = _infos(dossier).get("offre_fermee_le")
    return ([f"L'offre n'est plus en ligne (vérifié le {ferme}) : inutile de l'envoyer."] if ferme else []) + ecarts


def statut(dossier: Path) -> str:
    dossier = Path(dossier)
    infos = _infos(dossier)
    if infos.get("statut") in STATUTS_CHOISIS - {"a_relire"}:
        return infos["statut"]
    if not fichier(dossier, "contenu.yaml").exists():
        return "attente_claude"
    if not fichier(dossier, "cv.pdf").exists():
        return "a_generer"
    if infos.get("modifie"):
        return "modifie"
    genere_le = infos.get("genere_le", 0)
    modifies = [f for f in ("lettre.md", "mail.txt") if fichier(dossier, f).exists() and fichier(dossier, f).stat().st_mtime > genere_le + 1]
    return "modifie" if modifies else "a_relire"


def tous_les_dossiers(racine: Path | None = None) -> list[Path]:
    racine = Path(racine or _dossier.RACINE_CANDIDATURES)
    # candidatures/offres/<dossier>/.travail/infos.yaml et candidatures/spontanees/<dossier>/.travail/infos.yaml
    trouves = list(racine.glob(f"*/{TRAVAIL}/infos.yaml")) + list(racine.glob(f"*/*/{TRAVAIL}/infos.yaml"))
    return sorted({p.parent.parent for p in trouves})


def lister_dossiers(racine: Path | None = None) -> list[dict]:
    """Pour la liste de gauche de l'écran de validation."""
    resultat = []
    for dossier in tous_les_dossiers(racine):
        infos = _infos(dossier)
        etat = statut(dossier)
        resultat.append({
            "chemin": dossier, "entreprise": infos["entreprise"], "poste": infos["poste"],
            "type": infos.get("type", "offre"), "statut": etat, "ecarts": _ecarts(dossier),
            "lien": infos.get("lien", ""),
            # mail ouvert dans la messagerie mais pas marqué envoyé : l'interface peut demander « Envoyé ? »
            "envoi_a_confirmer": bool(infos.get("mail_ouvert_le")) and etat not in ("envoye", "supprime"),
        })
    return resultat


def marquer(dossier: Path, nouveau: str) -> None:
    """Valider, marquer envoyé, supprimer (simple statut, aucun fichier effacé), ou remettre à relire."""
    if nouveau not in STATUTS_CHOISIS:
        raise ValueError(f"Statut inconnu : {nouveau} ({', '.join(sorted(STATUTS_CHOISIS))})")
    chemin = fichier(dossier, "infos.yaml")
    infos = _infos(Path(dossier)) | {"statut": nouveau}
    chemin.write_text(yaml.safe_dump(infos, allow_unicode=True, sort_keys=False), encoding="utf-8")


def dossiers_en_attente(racine: Path | None = None) -> list[Path]:
    """Dossiers créés par le tri qui attendent la rédaction par Claude (pas encore de contenu.yaml)."""
    return [d for d in tous_les_dossiers(racine) if statut(d) == "attente_claude"]


def consigne_dossiers_en_attente(racine: Path | None = None) -> str:
    """La phrase à dire à Claude Code pour « traite mes offres gardées » (Mode A)."""
    attente = dossiers_en_attente(racine)
    if not attente:
        return "Aucun dossier en attente de rédaction."
    chemins = []
    for d in attente:
        try:
            chemins.append(str((d / TRAVAIL).resolve().relative_to(RACINE)))
        except ValueError:
            chemins.append(str(d))
    return f"Traite mes offres gardées : pour chacun de ces dossiers, suis {CONSIGNE} :\n" + "\n".join(f"- {c}" for c in chemins)
