"""Suivi des candidatures envoyées : c'est toi qui le remplis et le mets à jour, jamais le programme seul.

Exception voulue : marquer un dossier « envoyé » ajoute sa ligne ici, pour t'éviter de la ressaisir.
"""

import uuid
from datetime import date, timedelta

from app.memoire import Memoire
from app.securite import lire_texte

ETATS = {"envoyee", "relancee", "entretien", "cloturee"}
REPONSES = {"aucune", "positive", "negative"}
CONTRATS = {"alternance", "stage", "cdi"}
TYPES = {"offre", "entreprise"}
CHAMPS = ("id", "entreprise", "poste", "date_envoi", "etat", "reponse", "contrat", "type")


def _dict(ligne) -> dict:
    return {k: ligne[k] for k in CHAMPS}


RELANCE_APRES_JOURS = 10  # sans réponse : « à relancer » (indicateur, rien n'est envoyé)
CLOTURE_APRES_JOURS = 42  # sans réponse : clôturée automatiquement


def lister(memoire: Memoire | None = None, aujourd_hui: date | None = None) -> list[dict]:
    """Le suivi, avec les statuts qui avancent seuls : clôture après 6 semaines sans réponse, « à relancer » après 10 jours."""
    memoire = memoire or Memoire()
    aujourd_hui = aujourd_hui or date.today()
    limite = (aujourd_hui - timedelta(days=CLOTURE_APRES_JOURS)).isoformat()
    with memoire.connexion:
        memoire.connexion.execute("UPDATE suivi SET etat = 'cloturee' WHERE reponse = 'aucune' "
                                  "AND etat IN ('envoyee', 'relancee') AND date_envoi < ?", (limite,))
    relance = (aujourd_hui - timedelta(days=RELANCE_APRES_JOURS)).isoformat()
    return [_dict(l) | {"a_relancer": l["etat"] == "envoyee" and l["reponse"] == "aucune" and l["date_envoi"] < relance}
            for l in memoire.connexion.execute("SELECT * FROM suivi ORDER BY date_envoi DESC")]


def ajouter(entreprise: str, poste: str = "", date_envoi: str = "", contrat: str = "alternance", type_: str = "offre",
            dossier: str = "", memoire: Memoire | None = None) -> dict:
    if contrat not in CONTRATS or type_ not in TYPES:
        raise ValueError("Contrat (alternance, stage, cdi) ou type (offre, entreprise) inconnu.")
    memoire = memoire or Memoire()
    id_ = "s" + uuid.uuid4().hex[:10]
    with memoire.connexion:
        memoire.connexion.execute(
            "INSERT INTO suivi (id, entreprise, poste, date_envoi, contrat, type, dossier) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (id_, entreprise.strip() or "Entreprise", poste.strip(), date_envoi or date.today().isoformat(), contrat,
             type_, dossier),
        )
    return _dict(memoire.connexion.execute("SELECT * FROM suivi WHERE id = ?", (id_,)).fetchone())


def mettre_a_jour(id_: str, etat: str | None = None, reponse: str | None = None, memoire: Memoire | None = None) -> dict:
    if (etat and etat not in ETATS) or (reponse and reponse not in REPONSES):
        raise ValueError("État ou réponse inconnu.")
    memoire = memoire or Memoire()
    ligne = memoire.connexion.execute("SELECT * FROM suivi WHERE id = ?", (id_,)).fetchone()
    if ligne is None:
        raise KeyError("Candidature introuvable.")
    with memoire.connexion:
        memoire.connexion.execute("UPDATE suivi SET etat = ?, reponse = ? WHERE id = ?",
                                  (etat or ligne["etat"], reponse or ligne["reponse"], id_))
    return _dict(memoire.connexion.execute("SELECT * FROM suivi WHERE id = ?", (id_,)).fetchone())


def supprimer(id_: str, memoire: Memoire | None = None) -> None:
    memoire = memoire or Memoire()
    with memoire.connexion:
        memoire.connexion.execute("DELETE FROM suivi WHERE id = ?", (id_,))


def ajouter_depuis_dossier(dossier, memoire: Memoire | None = None) -> None:
    """Ajoute la ligne de suivi d'un dossier envoyé (une seule fois), pour t'éviter de la saisir."""
    import yaml

    from app.dossier import A_IDENTIFIER, fichier

    if deja_suivi(dossier.name, memoire):
        return
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    spontanee = infos.get("type") == "candidature_spontanee"
    ajouter(infos["entreprise"] if infos["entreprise"] != A_IDENTIFIER else dossier.name,
            "" if spontanee else infos["poste"], contrat=infos.get("contrat", "alternance"),
            type_="entreprise" if spontanee else "offre", dossier=dossier.name, memoire=memoire)


def deja_suivi(dossier: str, memoire: Memoire | None = None) -> bool:
    memoire = memoire or Memoire()
    return memoire.connexion.execute("SELECT 1 FROM suivi WHERE dossier = ?", (dossier,)).fetchone() is not None
