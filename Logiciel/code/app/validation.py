"""Écran de validation : la liste des dossiers et leur statut. Tu gardes le dernier mot (envoi : voir app/envoi.py)."""

from pathlib import Path

import yaml

from app import dossier as _dossier
from app.dossier import TRAVAIL, fichier
from app.securite import ecrire_texte, lire_texte

# Statuts que tu choisis. « modifié », « à générer »... sont calculés à partir des fichiers.
STATUTS_CHOISIS = {"a_relire", "valide", "envoye", "supprime"}


def _infos(dossier: Path) -> dict:
    return yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))


def _ecarts(dossier: Path) -> list[str]:
    fiche = fichier(dossier, "fiche.md")
    section = lire_texte(fiche).partition("## Écarts avec mon profil")[2] if fiche.exists() else ""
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
            # documents prêts mais pas marqués envoyés : l'interface demande « Envoyée ? » (cloche sur la carte)
            "envoi_a_confirmer": etat in ("a_relire", "modifie", "valide"),
            "envoi_raison": ("Le mail a été ouvert dans ta messagerie." if infos.get("mail_ouvert_le") else
                             "Tes PDF ont été exportés." if infos.get("export_le") else
                             "Tes documents sont prêts : dis-le dès que tu l'as envoyée."),
        })
    return resultat


def marquer(dossier: Path, nouveau: str) -> None:
    """Valider, marquer envoyé, supprimer (simple statut, aucun fichier effacé), ou remettre à relire."""
    if nouveau not in STATUTS_CHOISIS:
        raise ValueError(f"Statut inconnu : {nouveau} ({', '.join(sorted(STATUTS_CHOISIS))})")
    chemin = fichier(dossier, "infos.yaml")
    infos = _infos(Path(dossier)) | {"statut": nouveau}
    ecrire_texte(chemin, yaml.safe_dump(infos, allow_unicode=True, sort_keys=False))


def renommer(dossier: Path, entreprise: str, poste: str = "", memoire=None) -> None:
    """Corrige le nom de l'entreprise (et le poste) écrits dans le dossier : infos, fiche et ligne du suivi.
    Les documents déjà générés (lettre, mail, PDF) ne changent pas : à toi de les régénérer s'il le faut."""
    from app.memoire import Memoire

    entreprise, poste = " ".join(entreprise.split()), " ".join(poste.split())
    if not entreprise or entreprise == _dossier.A_IDENTIFIER:
        raise ValueError("Écris le nom de l'entreprise.")
    if len(entreprise) > 80 or len(poste) > 160:
        raise ValueError("Nom trop long (80 caractères pour l'entreprise, 160 pour le poste).")
    dossier = Path(dossier)
    infos = _infos(dossier)
    infos["entreprise"] = entreprise
    if poste:
        infos["poste"] = poste
    ecrire_texte(fichier(dossier, "infos.yaml"), yaml.safe_dump(infos, allow_unicode=True, sort_keys=False))
    fiche = fichier(dossier, "fiche.md")
    if fiche.exists():  # les deux lignes du haut de la fiche, rien d'autre
        lignes = lire_texte(fiche).split("\n")
        for etiquette, valeur in (("- **Entreprise** : ", entreprise), ("- **Poste** : ", infos["poste"])):
            i = next((n for n, l in enumerate(lignes) if l.startswith(etiquette)), None)
            if i is not None:
                lignes[i] = etiquette + valeur
        ecrire_texte(fiche, "\n".join(lignes))
    memoire = memoire or Memoire()
    spontanee = infos.get("type") == "candidature_spontanee"
    with memoire.connexion:  # déjà dans le tableau de suivi : même nom partout
        memoire.connexion.execute("UPDATE suivi SET entreprise = ?, poste = ? WHERE dossier = ?",
                                  (entreprise, "" if spontanee else infos["poste"], dossier.name))


def dossiers_en_attente(racine: Path | None = None) -> list[Path]:
    """Dossiers créés par le tri qui attendent la rédaction par Claude (pas encore de contenu.yaml)."""
    return [d for d in tous_les_dossiers(racine) if statut(d) == "attente_claude"]


def consigne_dossiers_en_attente(racine: Path | None = None) -> str:
    """La phrase à dire à Claude Code pour « traite mes offres gardées » (Mode A)."""
    from app.redaction import consigne_copier_coller

    attente = dossiers_en_attente(racine)
    if not attente:
        return "Aucun dossier en attente de rédaction."
    return consigne_copier_coller(attente)
