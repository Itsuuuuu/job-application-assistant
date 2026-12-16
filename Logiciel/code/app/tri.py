"""Niveau humain : ton tri. Garder / rejeter / peut-être, avec annulation du dernier choix.

« Garder » crée tout de suite le dossier de candidature (0 token), dans la limite du plafond par jour.
"""

import hashlib
import shutil
from datetime import datetime
from pathlib import Path

import yaml

from app import dossier as _dossier
from app.dossier import OFFRES, SPONTANEES, TRAVAIL, fichier, preparer_candidature_spontanee, preparer_dossier
from app.memoire import Memoire
from app.offres import Offre, nettoyer
from app.reglages import Reglages, charger_reglages
from app.securite import ecrire_texte, lire_texte

DECISIONS = {"garder": "gardee", "rejeter": "rejetee", "peut_etre": "peut_etre"}
REJET_EN_LOT = "rejetee_en_lot"  # marque, dans `decisions`, les rejets faits d'un seul clic (annulés ensemble)
FICHIERS_AUTOMATIQUES = {"offre.txt", "infos.yaml", "extraits_profil.yaml"}


def a_trier(memoire: Memoire | None = None) -> list[dict]:
    """Fiches courtes des offres retenues par Claude, de la meilleure note à la moins bonne."""
    memoire = memoire or Memoire()
    lignes = memoire.connexion.execute(
        "SELECT * FROM offres WHERE statut IN ('retenue', 'peut_etre') ORDER BY statut = 'peut_etre', score DESC"
    ).fetchall()
    return [{
        "id": o["id"], "titre": o["titre"], "entreprise": o["entreprise"], "ville": o["ville"],
        "distance_km": o["distance_km"], "contrat": o["contrat"], "resume": o["description_courte"][:300],
        "score": o["score"],
        "raison": o["raison"], "lien": o["url"], "statut": o["statut"], "source": o["source"],
    } for o in lignes]


def entreprises_a_trier(memoire: Memoire | None = None) -> list[dict]:
    """La liste à part « candidatures spontanées », de la plus proche à la plus lointaine."""
    memoire = memoire or Memoire()
    lignes = memoire.connexion.execute(
        "SELECT * FROM entreprises WHERE statut IN ('a_trier', 'peut_etre') ORDER BY statut = 'peut_etre', priorite IS NULL, priorite, distance_km"
    ).fetchall()
    return [dict(e) for e in lignes]


def _categorie(memoire: Memoire, id_: str) -> str:
    for categorie in ("offre", "entreprise"):
        if memoire.ligne(categorie, id_):
            return categorie
    raise KeyError(f"Identifiant inconnu : {id_}")


def decider(id_: str, decision: str, memoire: Memoire | None = None, **options) -> list[str]:
    """Enregistre ton choix. Renvoie des messages (dossier créé, plafond atteint...)."""
    if decision not in DECISIONS:
        raise ValueError(f"Décision inconnue : {decision} (garder, rejeter ou peut_etre)")
    memoire = memoire or Memoire()
    categorie = _categorie(memoire, id_)
    ancien = memoire.ligne(categorie, id_)["statut"]
    nouveau = DECISIONS[decision]
    memoire.modifier(categorie, id_, statut=nouveau)
    with memoire.connexion:
        memoire.connexion.execute(
            "INSERT INTO decisions (cible, categorie, ancien_statut, nouveau_statut, date) VALUES (?, ?, ?, ?, ?)",
            (id_, categorie, ancien, nouveau, datetime.now().isoformat(timespec="seconds")),
        )
    if nouveau == "gardee":
        memoire.noter("gardees", 1)
        return creer_dossiers_gardes(memoire, **options)
    return []


def rejeter_toutes_entreprises(memoire: Memoire | None = None) -> int:
    """Écarte d'un coup les candidatures spontanées pas encore triées ; celles mises de côté (« peut-être ») restent.
    Elles restent en mémoire (statut « rejetee »), donc une prochaine recherche ne les repropose pas ;
    « Annuler le dernier choix » les remet toutes."""
    memoire = memoire or Memoire()
    lignes = memoire.connexion.execute("SELECT id, statut FROM entreprises WHERE statut = 'a_trier'").fetchall()
    date = datetime.now().isoformat(timespec="seconds")
    with memoire.connexion:
        for ligne in lignes:
            memoire.connexion.execute("UPDATE entreprises SET statut = 'rejetee' WHERE id = ?", (ligne["id"],))
            memoire.connexion.execute(
                "INSERT INTO decisions (cible, categorie, ancien_statut, nouveau_statut, date) VALUES (?, 'entreprise', ?, ?, ?)",
                (ligne["id"], ligne["statut"], REJET_EN_LOT, date),
            )
    return len(lignes)


def offre_donnee(titre: str, texte: str, lien: str = "", memoire: Memoire | None = None) -> dict:
    """Une offre que tu donnes (fichier ou lien) entre dans le circuit normal : « à juger » par Claude (le même
    jugement en lot que pour la recherche, modèle léger), puis le tri. Pas de pré-filtre : c'est toi qui l'as choisie.
    Jamais jugée deux fois : une offre déjà vue renvoie son état actuel."""
    from app.dossier import A_IDENTIFIER, deviner_contrat
    from app.lecture import identifier

    memoire = memoire or Memoire()
    entreprise, poste = identifier(titre, texte)
    poste = (poste or titre or "Offre").strip()[:120]
    offre = Offre(id="manuelle:" + hashlib.sha256(nettoyer(texte).encode()).hexdigest()[:16], source="manuelle",
                  titre=poste, entreprise=entreprise or A_IDENTIFIER, ville="", contrat=deviner_contrat(texte, poste),
                  url=lien.strip(), description=nettoyer(texte))
    deja = memoire.deja_vue(offre)
    if not deja:
        memoire.enregistrer(offre, "a_juger")
    ligne = memoire.connexion.execute("SELECT * FROM offres WHERE id = ? OR empreinte = ? LIMIT 1",
                                      (offre.id, offre.empreinte)).fetchone()
    return avis(ligne["id"], memoire) | {"deja_vue": deja}


def avis(id_: str, memoire: Memoire | None = None) -> dict:
    """L'état d'une offre pour l'interface : à juger, retenue (dans le tri), écartée (avec la raison)…"""
    o = (memoire or Memoire()).ligne("offre", id_)
    return {"id": o["id"], "titre": o["titre"], "entreprise": o["entreprise"], "statut": o["statut"],
            "score": o["score"], "raison": o["raison"] or ""}


def creer_dossiers_gardes(memoire: Memoire | None = None, reglages: Reglages | None = None,
                          racine: Path | None = None, **options) -> list[str]:
    """Crée les dossiers des offres et entreprises gardées qui n'en ont pas encore, dans la limite du jour."""
    memoire = memoire or Memoire()
    reglages = reglages or charger_reglages()
    racine = Path(racine or _dossier.RACINE_CANDIDATURES)
    messages = []
    for categorie, table in (("offre", "offres"), ("entreprise", "entreprises")):
        for ligne in memoire.connexion.execute(f"SELECT * FROM {table} WHERE statut = 'gardee' AND dossier IS NULL"):
            if memoire.compte_du_jour("dossiers_crees") >= reglages.max_dossiers_par_jour:
                messages.append(f"Plafond de {reglages.max_dossiers_par_jour} dossiers par jour atteint : "
                                f"« {ligne['titre'] if categorie == 'offre' else ligne['nom']} » sera préparé demain.")
                continue
            if categorie == "offre":
                texte = (f"{ligne['titre']}\n{ligne['entreprise']} - {ligne['ville']}\nLien : {ligne['url']}\n\n"
                         f"{ligne['description']}")
                try:
                    dossier = preparer_dossier(texte, ligne["entreprise"], ligne["titre"], ligne["url"],
                                               racine=racine / OFFRES, **options)
                except FileExistsError:  # même entreprise et même intitulé le même jour
                    dossier = preparer_dossier(texte, ligne["entreprise"], f"{ligne['titre']} {ligne['id'][-6:]}",
                                               ligne["url"], racine=racine / OFFRES, **options)
            else:
                dossier = preparer_candidature_spontanee(ligne["id"], racine=racine / SPONTANEES,
                                                         memoire=memoire, **options)
            infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
            contrat = ligne["contrat"] if categorie == "offre" else "alternance"
            infos |= {"contrat": contrat, "id_source": ligne["id"]}
            if categorie == "offre" and ligne["entreprise"] == _dossier.A_IDENTIFIER:
                infos["a_identifier"] = True  # offre donnée à la main : l'IA trouve l'entreprise en rédigeant
            ecrire_texte(fichier(dossier, "infos.yaml"), yaml.safe_dump(infos, allow_unicode=True, sort_keys=False))
            memoire.modifier(categorie, ligne["id"], dossier=str(dossier))
            memoire.noter("dossiers_crees", 1)
            messages.append(f"Dossier créé : {dossier.name}")
    return messages


def annuler(memoire: Memoire | None = None) -> str:
    """Annule ton dernier choix de tri. Un dossier créé par ce choix est retiré s'il n'a pas encore été rédigé."""
    memoire = memoire or Memoire()
    derniere = memoire.connexion.execute("SELECT * FROM decisions ORDER BY id DESC LIMIT 1").fetchone()
    if derniere is None:
        return "Rien à annuler."
    if derniere["nouveau_statut"] == REJET_EN_LOT:
        lot = memoire.connexion.execute("SELECT * FROM decisions WHERE nouveau_statut = ? AND date = ?",
                                        (REJET_EN_LOT, derniere["date"])).fetchall()
        with memoire.connexion:
            for d in lot:
                memoire.connexion.execute("UPDATE entreprises SET statut = ? WHERE id = ?", (d["ancien_statut"], d["cible"]))
                memoire.connexion.execute("DELETE FROM decisions WHERE id = ?", (d["id"],))
        return f"{len(lot)} candidature(s) spontanée(s) remise(s) à trier."
    categorie, id_ = derniere["categorie"], derniere["cible"]
    message = f"Choix annulé : {id_} revient à « {derniere['ancien_statut']} »."
    dossier = memoire.ligne(categorie, id_)["dossier"]
    if derniere["nouveau_statut"] == "gardee" and dossier:
        chemin = Path(dossier)
        intact = chemin.exists() and {f.name for f in chemin.iterdir()} <= {TRAVAIL, ".DS_Store"} \
            and {f.name for f in (chemin / TRAVAIL).iterdir()} <= FICHIERS_AUTOMATIQUES
        if intact:
            shutil.rmtree(chemin)  # seulement les 3 fichiers créés automatiquement, rien de rédigé
            memoire.noter("dossiers_crees", -1)
            memoire.modifier(categorie, id_, dossier=None)
            message += " Dossier retiré (il n'était pas encore rédigé)."
        else:
            message += f" Le dossier {chemin.name} est conservé : il contient déjà des documents."
    if derniere["nouveau_statut"] == "gardee":
        memoire.noter("gardees", -1)
    memoire.modifier(categorie, id_, statut=derniere["ancien_statut"])
    with memoire.connexion:
        memoire.connexion.execute("DELETE FROM decisions WHERE id = ?", (derniere["id"],))
    return message
