"""Import de candidatures spontanées préparées à l'avance (argumentaires), par un fichier JSON.

Des entreprises repérées à l'avance, avec pour chacune un argumentaire (pourquoi cette entreprise, pôle visé,
accroche, trajectoire) : ce module les fait arriver au bon endroit : la liste « candidatures spontanées » du tri, statut a_trier, sans jugement IA (rien à juger,
c'est toi qui as choisi ces entreprises). Quand tu gardes une entreprise, le dossier créé reprend
l'argumentaire pré-écrit comme matière pour rédiger. Rien n'est envoyé.

Le fichier est une donnée, jamais du code : il est validé champ par champ, en entier, avant la première
écriture. Une entreprise invalide refuse tout le fichier, sans import partiel.

Format (UTF-8, 100 entreprises au plus, champs inconnus ignorés) :
    {"version": 1, "candidatures_spontanees": [{
        "nom": "…",               obligatoire ; avec la ville, sert à reconnaître les doublons
        "ville": "76600 Le Havre", site visé, code postal si connu (sert à la distance)
        "activite": "…", "taille": "…",
        "site": "https://…",      site de l'entreprise, https seulement
        "url": "https://…",       page carrières ou de candidature (lien « Voir la page » du tri), https seulement
        "poste_vise": "…",        devient le poste du dossier quand l'entreprise est gardée
        "argumentaire": "…",      10 000 caractères au plus : pourquoi cette entreprise, accroche, pôle visé
        "canal": "…",             comment candidater : formulaire, page étudiants, ou une adresse mail publiée
        "priorite": 1}]}          1 (d'abord), 2 ou 3 : ordre du tri, avant la distance
Aucune donnée personnelle dans ce fichier : seulement des entreprises publiques et des angles de candidature.
"""

import hashlib
import html
import json
import re

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.import_offres import ErreurImport, _ZONE_REGLEE, lien_canonique, situer, zone_de_recherche
from app.memoire import Memoire
from app.offres import Entreprise, distance_km, nettoyer, nom_entreprise, normaliser

MAX_ENTREPRISES = 100
SOURCE = "argumentaire"


def _texte(valeur, maximum: int) -> str:
    return nettoyer(valeur if isinstance(valeur, str) else "")[:maximum].strip()


def _texte_long(valeur, maximum: int) -> str:
    """Comme nettoyer, mais les paragraphes de l'argumentaire sont conservés."""
    texte = re.sub(r"<(br|/p|/li|/div)\s*/?>", "\n", valeur if isinstance(valeur, str) else "", flags=re.I)
    texte = html.unescape(re.sub(r"<[^>]+>", " ", texte))
    lignes = [re.sub(r"\s+", " ", ligne).strip() for ligne in texte.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()[:maximum].strip()


class EntrepriseImportee(BaseModel):
    """Une entreprise du fichier. Seul le nom est obligatoire ; le reste est repris tel quel, jamais deviné."""

    nom: str = Field(min_length=2, max_length=200)
    ville: str = Field(default="", max_length=120)
    activite: str = Field(default="", max_length=200)
    taille: str = Field(default="", max_length=80)
    site: str = Field(default="", max_length=2_048)
    url: str = Field(default="", max_length=2_048)  # page carrières / candidature spontanée
    poste_vise: str = Field(default="", max_length=200)
    argumentaire: str = Field(default="", max_length=10_000)
    canal: str = Field(default="", max_length=200)
    priorite: int | None = Field(default=None, ge=1, le=3)

    @field_validator("nom", "ville", "activite", "taille", "poste_vise", "canal", mode="before")
    @classmethod
    def _nettoyer_court(cls, valeur):
        return _texte(valeur, 200)

    @field_validator("argumentaire", mode="before")
    @classmethod
    def _nettoyer_argumentaire(cls, valeur):
        return _texte_long(valeur, 10_000)

    @field_validator("site", "url", mode="before")
    @classmethod
    def _lien(cls, valeur):
        if not (isinstance(valeur, str) and valeur.strip()):
            return ""
        lien = lien_canonique(valeur)
        if not lien or not lien.lower().startswith("https://"):
            raise ValueError("le lien doit être une adresse https://")
        return lien

    @property
    def cle(self) -> str:
        """Même nom normalisé + même ville = même entreprise, quel que soit le fichier."""
        return f"{nom_entreprise(self.nom)}|{normaliser(self.ville)}"

    def vers_entreprise(self) -> Entreprise:
        return Entreprise(
            id="spontanee:" + hashlib.sha256(self.cle.encode()).hexdigest()[:20],
            source=SOURCE, nom=self.nom, adresse=self.ville, url=self.url or self.site,
            activite=self.activite, taille=self.taille, site=self.site,
            argumentaire=self.argumentaire, poste_vise=self.poste_vise, canal=self.canal,
            priorite=self.priorite,
        )


class FichierSpontanees(BaseModel):
    version: int = 1
    candidatures_spontanees: list[EntrepriseImportee] = Field(min_length=1, max_length=MAX_ENTREPRISES)

    @field_validator("version")
    @classmethod
    def _version_connue(cls, valeur):
        if valeur != 1:
            raise ValueError(f"version {valeur} inconnue (ce logiciel lit la version 1)")
        return valeur


def lire_fichier_spontanees(contenu: str | bytes | dict) -> FichierSpontanees:
    """Valide tout le fichier avant la moindre écriture. Lève ErreurImport avec un message lisible."""
    if isinstance(contenu, (str, bytes)):
        try:
            contenu = json.loads(contenu)
        except (ValueError, UnicodeDecodeError):
            raise ErreurImport("Ce fichier n'est pas un JSON lisible : vérifie les guillemets et les virgules, "
                               "ou redemande-le.") from None
    try:
        return FichierSpontanees.model_validate(contenu)
    except ValidationError as e:
        premiere = e.errors()[0]
        endroit = ".".join(str(x) for x in premiere["loc"])
        m = re.match(r"candidatures_spontanees\.(\d+)\.(.+)", endroit)
        if m:
            endroit = f"entreprise n° {int(m.group(1)) + 1}, champ « {m.group(2)} »"
        raise ErreurImport(f"Fichier refusé, rien n'a été importé : {endroit} : {premiere['msg']}.") from None


def _meme_entreprise(ligne, importee: EntrepriseImportee) -> bool:
    """Reconnaît une entreprise déjà connue (recherche, La Bonne Alternance…) : même nom normalisé,
    et ville compatible (absente d'un côté, ou présente dans l'adresse connue)."""
    if nom_entreprise(ligne["nom"]) != nom_entreprise(importee.nom):
        return False
    ville = normaliser(importee.ville)
    adresse = normaliser(ligne["adresse"] or "")
    return not ville or not adresse or ville in adresse or adresse in ville


def _completer(memoire: Memoire, ligne, importee: EntrepriseImportee) -> bool:
    """Remplit les champs encore vides d'une entreprise déjà connue (argumentaire d'abord), sans écraser
    ce qui existe ni changer son statut : une entreprise rejetée reste rejetée."""
    ajouts = {}
    for champ, valeur in (("argumentaire", importee.argumentaire), ("poste_vise", importee.poste_vise),
                          ("canal", importee.canal), ("priorite", importee.priorite),
                          ("activite", importee.activite), ("taille", importee.taille),
                          ("site", importee.site), ("url", importee.url)):
        if valeur and not ligne[champ]:
            ajouts[champ] = valeur
    if ajouts:
        memoire.modifier("entreprise", ligne["id"], **ajouts)
    return bool(ajouts)


def importer_spontanees(contenu: str | bytes | dict, memoire: Memoire | None = None, zone=_ZONE_REGLEE) -> dict:
    """Fait entrer les entreprises du fichier dans le tri « candidatures spontanées » (statut a_trier).

    Réimporter le même fichier ne crée rien ; une entreprise déjà connue sans argumentaire est complétée.
    Renvoie le bilan et l'état de chaque entreprise, pour que l'interface dise exactement ce qui s'est passé.
    """
    fichier = lire_fichier_spontanees(contenu)
    memoire = memoire or Memoire()
    zone = zone_de_recherche() if zone is _ZONE_REGLEE else zone  # ((lat, lon), rayon) ou None
    bilan = {"recues": len(fichier.candidatures_spontanees), "nouvelles": 0, "deja_connues": 0, "completees": 0}
    resultats, vues_du_fichier = [], set()
    connues = memoire.connexion.execute("SELECT * FROM entreprises").fetchall()
    for importee in fichier.candidatures_spontanees:
        if importee.cle in vues_du_fichier:
            bilan["deja_connues"] += 1
            resultats.append({"nom": importee.nom, "statut": "deja_connue", "raison": "déjà dans ce fichier"})
            continue
        vues_du_fichier.add(importee.cle)
        existante = next((ligne for ligne in connues if _meme_entreprise(ligne, importee)), None)
        if existante is not None:
            completee = _completer(memoire, existante, importee)
            bilan["completees" if completee else "deja_connues"] += 1
            resultats.append({"id": existante["id"], "nom": existante["nom"], "statut": existante["statut"],
                              "raison": "argumentaire complété" if completee else "déjà connue, rien à compléter"})
            continue
        entreprise = importee.vers_entreprise()
        if zone and (lieu := situer(importee.ville)):
            entreprise.lat, entreprise.lon = lieu
            entreprise.distance_km = round(distance_km(*zone[0], *lieu), 1)
        memoire.enregistrer_entreprise(entreprise, "a_trier", "Candidature spontanée préparée (argumentaire importé)"
                                       if importee.argumentaire else "Candidature spontanée importée")
        bilan["nouvelles"] += 1
        resultats.append({"id": entreprise.id, "nom": entreprise.nom, "statut": "a_trier",
                          "raison": "nouvelle, dans le tri des candidatures spontanées",
                          "distance_km": entreprise.distance_km, "priorite": entreprise.priorite})
        connues.append(memoire.entreprise(entreprise.id))
    return bilan | {"entreprises": resultats}
