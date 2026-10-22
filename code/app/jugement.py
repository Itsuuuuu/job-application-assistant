"""Niveau 1 : jugement en lot par Claude (Mode A), puis niveau 2 : vérification des offres retenues.

Un seul lot pour toutes les offres « à juger », au format le plus compact possible :
numéros courts au lieu des identifiants, descriptions déjà tronquées à 600 caractères.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.memoire import Memoire
from app.profil import DONNEES, DOSSIER_PROFIL
from app.masque import demasquer, masquer
from app.securite import ecrire_texte, lire_texte
from app.reglages import Reglages, charger_reglages

CHEMIN_LOT = DONNEES / "lot_a_juger.md"
CHEMIN_CORRESPONDANCE = DONNEES / "lot_correspondance.json"
CHEMIN_JUGEMENT = DONNEES / "jugement.json"
CHEMIN_RESUME = DOSSIER_PROFIL / "resume_court.md"
CONSIGNE = "code/app/consigne_jugement.md"


class Jugement(BaseModel):
    """Une ligne de jugement.json, vérifiée avant d'être prise en compte."""

    n: int
    score: float = Field(ge=0, le=20)  # note sur 20, décimales autorisées (ex. 12.5)
    raison: str = Field(min_length=1, max_length=150)
    niveau_requis: Literal["junior", "confirmé", "senior"]


def preparer_jugement(memoire: Memoire | None = None, reglages: Reglages | None = None,
                      chemin_resume: Path | None = None, dossier: Path | None = None) -> tuple[Path, int]:
    """Écrit le lot à juger. Renvoie (chemin du lot, nombre d'offres). 0 offre : aucun fichier écrit."""
    memoire = memoire or Memoire()
    reglages = reglages or charger_reglages()
    dossier = Path(dossier or DONNEES)
    restant = max(0, reglages.max_jugees_par_jour - memoire.compte_du_jour("jugees"))
    offres = list(memoire.offres("a_juger"))[:restant]
    lot, correspondance = dossier / CHEMIN_LOT.name, dossier / CHEMIN_CORRESPONDANCE.name
    if not offres:
        return lot, 0

    resume = lire_texte(Path(chemin_resume or CHEMIN_RESUME)).strip()
    lignes = [f"# Lot à juger ({datetime.now().date().isoformat()}) : {len(offres)} offres", f"Consigne : {CONSIGNE}",
              "", "## Profil", resume]
    vise = _ce_que_je_vise()
    if vise:
        lignes += ["", "## Ce que je vise", vise]
    lignes += ["", "## Offres"]
    for n, o in enumerate(offres, 1):
        distance = f"{o['distance_km']} km" if o["distance_km"] is not None else "distance ?"
        lignes += ["", f"{n} | {o['titre']} | {o['entreprise']} | {o['ville']} | {distance} | {o['contrat']}",
                   o["description_courte"]]
    dossier.mkdir(parents=True, exist_ok=True)
    ecrire_texte(lot, "\n".join(lignes) + "\n")
    ecrire_texte(correspondance, json.dumps({n: o["id"] for n, o in enumerate(offres, 1)}))
    return lot, len(offres)


def consigne_copier_coller(dossier: Path | None = None) -> str:
    """Mode A : le lot est chiffré sur le disque, il est donc recopié ici, masqué (aucune identité pour l'IA)."""
    lot = lire_texte(Path(dossier or DONNEES) / CHEMIN_LOT.name)
    return (f"Juge les nouvelles offres en suivant {CONSIGNE}. Le lot est recopié ci-dessous : ne cherche pas "
            "lot_a_juger.md sur le disque (il est chiffré). Les repères entre crochets ([CANDIDAT], [VILLE]…) "
            "remplacent des informations personnelles. Écris ta réponse dans code/donnees/jugement.json.\n\n"
            f"{masquer(lot)[0]}")


def _ce_que_je_vise() -> str:
    """Domaines de la dernière recherche + extrait des documents « objectif » (quelques dizaines de tokens)."""
    from app.documents import objectifs
    from app.recherche import charger_parametres

    parametres = charger_parametres()
    morceaux = [f"Domaines : {', '.join(parametres.domaines)}."] if parametres and parametres.domaines else []
    extrait = objectifs()
    return " ".join(morceaux + ([extrait] if extrait else []))


def estimer(memoire: Memoire | None = None, reglages: Reglages | None = None,
            chemin_resume: Path | None = None) -> dict:
    """Coût estimé du prochain lot (calcul local, 0 token). En copier-coller, Claude Code ajoute ses propres
    instructions par-dessus : le coût réel dans ta session est donc un peu plus élevé."""
    from app import usage

    memoire = memoire or Memoire()
    reglages = reglages or charger_reglages()
    restant = max(0, reglages.max_jugees_par_jour - memoire.compte_du_jour("jugees"))
    offres = list(memoire.offres("a_juger"))[:restant]
    if not offres:
        return {"offres": 0, "tokens": 0, "pct_session": None}
    chemin = Path(chemin_resume or CHEMIN_RESUME)
    texte = (lire_texte(chemin) if chemin.exists() else "") + _ce_que_je_vise()
    texte += "".join(f"{o['titre']}{o['entreprise']}{o['ville']}{o['description_courte']}{' ' * 30}" for o in offres)
    tokens = usage.estimer_tokens(texte, usage.SORTIE_JUGEMENT_PAR_OFFRE * len(offres))
    return {"offres": len(offres), "tokens": tokens, "pct_session": usage.en_pourcentage(tokens)}


@dataclass
class BilanJugement:
    retenues: list[str] = field(default_factory=list)
    ecartees: list[str] = field(default_factory=list)
    fermees: list[str] = field(default_factory=list)
    oubliees: list[str] = field(default_factory=list)  # restent « à juger » pour le prochain lot
    erreurs: list[str] = field(default_factory=list)


def _verifier_ouverte(ligne) -> bool | None:
    """Niveau 2 selon la source de l'offre. None : pas de vérification possible pour cette source."""
    from app.sources import SOURCES

    source = SOURCES.get(ligne["source"])
    return source.offre_ouverte(ligne["id"]) if hasattr(source, "offre_ouverte") else None


def importer_jugement(memoire: Memoire | None = None, reglages: Reglages | None = None,
                      dossier: Path | None = None, verifier=_verifier_ouverte) -> BilanJugement:
    """Lit jugement.json, applique le seuil, vérifie que les offres retenues sont encore ouvertes."""
    memoire = memoire or Memoire()
    reglages = reglages or charger_reglages()
    dossier = Path(dossier or DONNEES)
    correspondance = json.loads(lire_texte(dossier / CHEMIN_CORRESPONDANCE.name))
    bilan = BilanJugement()
    try:
        brut = json.loads(lire_texte(dossier / CHEMIN_JUGEMENT.name))
    except json.JSONDecodeError as e:
        bilan.erreurs.append(f"jugement.json n'est pas du JSON valide : {e}")
        return bilan

    vus = set()
    maintenant = datetime.now().isoformat(timespec="seconds")
    table = masquer(lire_texte(dossier / CHEMIN_LOT.name))[1] if (dossier / CHEMIN_LOT.name).exists() else {}
    for element in brut if isinstance(brut, list) else []:
        try:
            j = Jugement.model_validate(element)
        except ValidationError as e:
            bilan.erreurs.append(f"Ligne refusée {element} : {e.errors()[0]['msg']}")
            continue
        j.raison = demasquer(j.raison, table)  # réponse en copier-coller : repères remis en clair
        id_ = correspondance.get(str(j.n))
        if id_ is None:
            bilan.erreurs.append(f"Numéro {j.n} inconnu dans ce lot : ignoré.")
            continue
        ligne = memoire.ligne("offre", id_)
        if ligne is None or ligne["statut"] != "a_juger":
            continue  # déjà jugée : jamais deux fois
        vus.add(str(j.n))
        statut = "retenue" if j.score >= reglages.seuil else "ecartee"
        memoire.modifier("offre", id_, statut=statut, score=j.score, raison=j.raison, niveau_requis=j.niveau_requis,
                         juge_le=maintenant)
        (bilan.retenues if statut == "retenue" else bilan.ecartees).append(id_)

    bilan.oubliees = [id_ for n, id_ in correspondance.items() if n not in vus
                      and (memoire.ligne("offre", id_) or {"statut": ""})["statut"] == "a_juger"]
    for id_ in list(bilan.retenues):
        if verifier(memoire.ligne("offre", id_)) is False:
            memoire.modifier("offre", id_, statut="fermee", raison=f"offre pourvue ou retirée (vérifié le {maintenant[:10]})")
            bilan.retenues.remove(id_)
            bilan.fermees.append(id_)

    memoire.noter("jugees", len(vus))
    memoire.noter("retenues", len(bilan.retenues))
    memoire.noter("ecartees_claude", len(bilan.ecartees))
    return bilan
