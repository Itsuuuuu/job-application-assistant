"""Les statuts avancent tout seuls (en mode IA automatique) pour réduire les clics de l'utilisateur.

- après une recherche : les nouvelles offres sont jugées sans « Préparer / Importer » ;
- après « Garder » (ou une offre ajoutée à la main) : rédaction et génération en arrière-plan -> « À relire » ;
- les offres retenues, à trier ou gardées sont revérifiées (une fois par jour) : pourvues -> « Fermée ».
Rien n'est jamais envoyé ; les plafonds par jour s'appliquent toujours ; en copier-coller, rien de tout ça ne se lance.
"""

import json
import shutil
import threading
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from app import jugement
from app.dossier import fichier
from app.ia import ErreurIA, charger_ia, lancer_claude
from app.memoire import Memoire
from app.reglages import Reglages

MODELE_JUGEMENT = "haiku"  # CLAUDE.md : un modèle léger pour juger
_verrou = threading.Lock()
_encore = threading.Event()  # un « Garder » arrivé pendant une rédaction : on refait un tour


def mode_automatique() -> bool:
    config = charger_ia()
    return config.fournisseur == "claude_code" and config.mode == "api" and bool(shutil.which("claude"))


# --- Jugement sans clic --------------------------------------------------------------------

def _lire_json(texte: str) -> list:
    debut, fin = texte.find("["), texte.rfind("]")
    if debut < 0 or fin < debut:
        raise ValueError("Claude n'a pas renvoyé de liste JSON.")
    return json.loads(texte[debut:fin + 1])


def juger_automatiquement(memoire: Memoire | None = None, reglages: Reglages | None = None,
                          lancer=None) -> jugement.BilanJugement | None:
    """Prépare le lot, le fait juger par Claude (Haiku), importe le résultat. None s'il n'y avait rien à juger."""
    memoire = memoire or Memoire()
    lancer = lancer or lancer_claude
    lot, nombre = jugement.preparer_jugement(memoire, reglages)
    if not nombre:
        return None
    consigne = (Path(jugement.__file__).parent / "consigne_jugement.md").read_text(encoding="utf-8")
    message = (f"{consigne}\n\nIci, tu n'as accès à aucun fichier : le lot est recopié ci-dessous. "
               f"Réponds UNIQUEMENT par la liste JSON.\n\n{lot.read_text(encoding='utf-8')}")
    reponse, consommation = lancer(message, modele=MODELE_JUGEMENT)
    (lot.parent / "jugement.json").write_text(json.dumps(_lire_json(reponse), ensure_ascii=False), encoding="utf-8")
    memoire.noter("tokens_jugement", consommation["entree"] + consommation["sortie"])
    return jugement.importer_jugement(memoire, reglages, dossier=lot.parent)


# --- Rédaction en arrière-plan ------------------------------------------------------------

def _rediger_tant_qu_il_y_en_a(lancer=None) -> None:
    from app.redaction import rediger_tous

    from app import adresses

    while True:
        _encore.clear()
        bilan = rediger_tous(lancer=lancer)
        if not bilan.erreurs:  # candidatures spontanées rédigées : on cherche leur adresse (vérifiée, plafond par jour)
            adresses.completer(lancer=lancer)
        if bilan.erreurs or not _encore.is_set():
            return


def rediger_en_arriere_plan(attendre: bool = False, lancer=None) -> None:
    """Lance la rédaction des dossiers en attente sans bloquer l'interface. Un seul tour à la fois."""
    _encore.set()
    if not _verrou.acquire(blocking=False):
        return  # déjà en cours : le tour suivant prendra les nouveaux dossiers

    def tache():
        try:
            _rediger_tant_qu_il_y_en_a(lancer)
        finally:
            _verrou.release()

    fil = threading.Thread(target=tache, daemon=True)
    fil.start()
    if attendre:
        fil.join()


# --- Offres pourvues entre-temps ----------------------------------------------------------

def reverifier_offres(memoire: Memoire | None = None, verifier=None, age_heures: int = 24, limite: int = 30) -> list[str]:
    """Revérifie (au plus une fois par jour) les offres encore utiles. Renvoie les identifiants passés en « fermée »."""
    memoire = memoire or Memoire()
    verifier = verifier or jugement._verifier_ouverte
    avant = (datetime.now() - timedelta(hours=age_heures)).isoformat(timespec="seconds")
    lignes = memoire.connexion.execute(
        "SELECT * FROM offres WHERE statut IN ('retenue', 'peut_etre', 'gardee') AND (verifie_le IS NULL OR verifie_le < ?)"
        " LIMIT ?", (avant, limite)).fetchall()
    fermees, maintenant = [], datetime.now().isoformat(timespec="seconds")
    for ligne in lignes:
        ouverte = verifier(ligne)
        memoire.modifier("offre", ligne["id"], verifie_le=maintenant)
        if ouverte is not False:
            continue
        fermees.append(ligne["id"])
        if ligne["statut"] == "gardee" and ligne["dossier"]:  # le dossier reste, avec un avertissement
            infos = fichier(ligne["dossier"], "infos.yaml")
            if infos.exists():
                donnees = yaml.safe_load(infos.read_text(encoding="utf-8")) | {"offre_fermee_le": maintenant[:10]}
                infos.write_text(yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False), encoding="utf-8")
        else:
            memoire.modifier("offre", ligne["id"], statut="fermee",
                             raison=f"offre pourvue ou retirée (vérifié le {maintenant[:10]})")
    return fermees


def apres_recherche(memoire: Memoire | None = None) -> list[str]:
    """À la fin d'une recherche : revérification, puis jugement automatique. Renvoie des messages d'erreur éventuels."""
    erreurs = []
    reverifier_offres(memoire)
    if mode_automatique():
        try:
            juger_automatiquement(memoire)
        except (ErreurIA, ValueError) as e:
            erreurs.append(f"Jugement automatique impossible : {e} Les offres restent à juger.")
    return erreurs


def remarquer_ouverture_mail(dossier: Path) -> None:
    """Le mail a été ouvert dans la messagerie : l'interface peut proposer « Envoyé ? »."""
    chemin = fichier(dossier, "infos.yaml")
    donnees = yaml.safe_load(chemin.read_text(encoding="utf-8")) | {"mail_ouvert_le": datetime.now().isoformat(timespec="minutes")}
    chemin.write_text(yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False), encoding="utf-8")
