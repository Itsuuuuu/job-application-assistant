"""Recherche d'offres : paramètres saisis juste avant, puis niveau 0 de l'entonnoir (0 token).

La disponibilité fait partie des paramètres : elle change d'une recherche à l'autre et sert
ensuite à toutes les candidatures issues de cette recherche.
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.memoire import Memoire
from app.offres import Entreprise, Offre, distance_km, prefiltrer
from app.profil import DONNEES
from app.securite import ecrire_texte, lire_texte

CHEMIN_PARAMETRES = DONNEES / "recherche.yaml"



class ParametresRecherche(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # « ␣␣ » compte comme vide

    types_contrat: list[str] = Field(min_length=1)
    disponibilite: str = Field(min_length=1)  # obligatoire : ex. « dès janvier 2027, 6 mois »
    domaines: list[str] = []  # ex. ["Réseaux", "Cybersécurité"] : donnés à Claude pour le jugement
    ville: str = Field(min_length=1)
    rayon_km: int = Field(default=30, ge=1, le=1000)
    mots_cles: str = ""  # séparés par des virgules ; vide = pas de filtre
    romes: str = ""  # codes métiers France Travail (ex. « M1805,M1810 ») ; vide = tous les métiers
    niveau_diplome: str = ""  # tel que saisi (Bac+2, Bac+3, Bac+5…) ; vide = pas de filtre
    age_max_jours: int = Field(default=45, gt=0)
    # Candidatures spontanées : entreprises d'au moins tant de salariés (haut de la tranche) ; 0 = toutes.
    # Taille inconnue : gardée (on ne sait pas). Plus petite : écartée avec sa raison, jamais en silence.
    taille_min_entreprise: int = Field(default=100, ge=0)

    @field_validator("romes")
    @classmethod
    def _romes(cls, valeur: str) -> str:
        """« m1810, M1805 » -> « M1810,M1805 »."""
        return ",".join(re.findall(r"[A-Z]\d{4}", valeur.upper()))

    @property
    def niveau_lba(self) -> str | None:
        """Niveau saisi -> code attendu par La Bonne Alternance (3 = CAP … 7 = Bac+5)."""
        texte = self.niveau_diplome.lower().replace(" ", "")
        for motifs, code in ((("bac+5", "master", "ingénieur", "rncp7", "7"), "7"),
                             (("bac+3", "bac+4", "licence", "bachelor", "6"), "6"),
                             (("bac+2", "bts", "but", "dut", "5"), "5"),
                             (("bac", "4"), "4"), (("cap", "bep", "3"), "3")):
            if any(m in texte for m in motifs):
                return code
        return None


def parametres_proposes() -> dict:
    """Formulaire pré-rempli : la dernière recherche, sinon ce que dit le profil (ville, contrats, codes métiers…)."""
    derniers = charger_parametres()
    if derniers:
        return derniers.model_dump()
    from app.profil import charger_profil

    try:
        profil = charger_profil()
        r, ville = profil.recherche, profil.recherche.lieu_par_defaut or profil.identite.ville
        types, romes, niveau = r.types_contrat, r.romes, r.niveau_diplome
    except (ValueError, OSError):  # pas encore de profil : formulaire vide
        ville, types, romes, niveau = "", ["alternance"], "", ""
    return {"types_contrat": types, "disponibilite": "", "domaines": [], "ville": ville, "rayon_km": 30, "mots_cles": "",
            "romes": romes, "niveau_diplome": niveau, "age_max_jours": 45}


def enregistrer_parametres(parametres: ParametresRecherche, chemin: Path | None = None) -> None:
    chemin = Path(chemin or CHEMIN_PARAMETRES)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ecrire_texte(chemin, yaml.safe_dump(parametres.model_dump(), allow_unicode=True, sort_keys=False))


def charger_parametres(chemin: Path | None = None) -> ParametresRecherche | None:
    """Les paramètres de la dernière recherche, ou None si aucune recherche n'a été lancée."""
    chemin = Path(chemin or CHEMIN_PARAMETRES)
    if not chemin.exists():
        return None
    return ParametresRecherche.model_validate(yaml.safe_load(lire_texte(chemin)))


@dataclass
class Bilan:
    """Ce que la recherche a donné : affiché à l'écran et journalisé."""

    vues: int = 0
    deja_connues: int = 0
    ecartees: list[tuple[Offre, str]] = field(default_factory=list)
    nouvelles: list[Offre] = field(default_factory=list)
    # Catégorie à part : candidatures spontanées, directement au tri (pas de jugement Claude)
    entreprises: list[Entreprise] = field(default_factory=list)
    entreprises_deja_connues: int = 0
    doublons: int = 0  # même offre déjà vue sur un autre site : ignorée
    erreurs: list[str] = field(default_factory=list)


def lancer_recherche(parametres: ParametresRecherche, sources=None, geocoder=None, memoire: Memoire | None = None
                     ) -> Bilan:
    """Cherche dans les sources, pré-filtre et mémorise.

    Renvoie les nouvelles offres (prêtes à être jugées, étape 5) et, à part,
    les nouvelles entreprises pour candidatures spontanées (directement à trier).
    """
    from app.reglages import charger_reglages
    from app.sources import ErreurSource, a_utiliser
    from app.sources import geocoder as geocoder_officiel

    enregistrer_parametres(parametres)
    bilan = Bilan()
    if sources is None:  # les sources actives et configurées qui couvrent les contrats cherchés
        sources, bilan.erreurs = a_utiliser(parametres.types_contrat, charger_reglages().sources_desactivees)
    try:
        lat, lon = (geocoder or geocoder_officiel)(parametres.ville)
    except Exception as e:  # sans centre, aucune recherche possible
        bilan.erreurs.append(f"Géocodage impossible pour « {parametres.ville} » : {e}")
        return bilan

    brutes, entreprises = [], []
    for source in sources:
        try:
            offres_source, entreprises_source = source.chercher(parametres, lat, lon)
        except ErreurSource as e:
            bilan.erreurs.append(str(e))
            continue
        brutes += offres_source
        entreprises += entreprises_source
        bilan.erreurs += getattr(source, "AVERTISSEMENTS", [])
    bilan.vues = len(brutes)

    memoire = memoire or Memoire()
    inconnues = [o for o in brutes if not memoire.deja_vue(o)]
    bilan.deja_connues = bilan.vues - len(inconnues)
    nouvelles_vraiment = [o for o in inconnues if not memoire.doublon(o)]  # déjà vue ailleurs, sous un autre nom
    bilan.doublons = len(inconnues) - len(nouvelles_vraiment)
    inconnues = nouvelles_vraiment
    gardees, bilan.ecartees = prefiltrer(
        inconnues, parametres.types_contrat, (lat, lon), parametres.rayon_km, parametres.age_max_jours,
        parametres.mots_cles,
    )
    # Les gardées d'abord : une copie écartée (ex. même texte sur un site lointain) ne doit pas masquer la bonne.
    for offre in gardees:
        if memoire.deja_vue(offre):  # même texte publié deux fois dans ce lot
            bilan.deja_connues += 1
            continue
        memoire.enregistrer(offre, "a_juger")
        bilan.nouvelles.append(offre)
    for offre, raison in bilan.ecartees:
        memoire.enregistrer(offre, "ecartee_prefiltre", raison)

    for e in entreprises:
        if memoire.entreprise_deja_vue(e):
            bilan.entreprises_deja_connues += 1
            continue
        if e.lat is not None and e.lon is not None:
            e.distance_km = round(distance_km(lat, lon, e.lat, e.lon), 1)
        if e.distance_km is not None and e.distance_km > parametres.rayon_km:
            memoire.enregistrer_entreprise(e, "ecartee_prefiltre", f"hors rayon ({e.distance_km} km)")
            continue
        if e.effectif_max is not None and e.effectif_max < parametres.taille_min_entreprise:
            memoire.enregistrer_entreprise(e, "ecartee_prefiltre", f"moins de {parametres.taille_min_entreprise} "
                                                                   f"salariés ({e.taille})")
            continue
        memoire.enregistrer_entreprise(e, "a_trier")
        bilan.entreprises.append(e)
    bilan.entreprises.sort(key=lambda e: e.distance_km if e.distance_km is not None else float("inf"))

    memoire.journaliser(parametres.model_dump(), bilan.vues, bilan.deja_connues, len(bilan.ecartees),
                        len(bilan.nouvelles), bilan.erreurs, len(bilan.entreprises))
    return bilan
