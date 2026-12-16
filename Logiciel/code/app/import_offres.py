"""Import d'offres trouvées dans un navigateur, par un fichier JSON.

Le logiciel ne lit toujours pas Indeed, Welcome to the Jungle ou LinkedIn lui-même : les offres consultées dans
un navigateur sont copiées dans un fichier JSON, puis ce module les fait entrer dans le circuit normal. Elles sont dédoublonnées,
puis jugées en lot comme celles de la recherche, triées par toi, et seulement ensuite un dossier de candidature
(CV, lettre, mail, fiche) est préparé pour celles que tu gardes. Rien n'est envoyé.

Le fichier est une donnée, jamais du code : il est validé champ par champ, en entier, avant la première
écriture. Une offre invalide refuse tout le fichier, sans import partiel.

Format (version 1) : {"version": 1, "source": "Indeed", "offres": [ {...}, ... ]}, ou une simple liste d'offres,
ou une offre seule ; 100 offres au plus. Par offre : `titre` (2 à 200 caractères), `description` (texte complet,
50 caractères au moins) et `url` (https) obligatoires ; `entreprise`, `ville`, `contrat` (alternance,
apprentissage, stage, cdi, cdd…), `source`, `id_externe`, `date_publication` (AAAA-MM-JJ), `debut` et
`ouverte` (false si close) facultatifs. Les modèles pydantic ci-dessous font foi.
"""

import hashlib
import json
import re
from datetime import date, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from app.memoire import Memoire
from app.offres import SENIOR, Offre, distance_km, lien_web, nettoyer, normaliser, residence_hors_france

MAX_OFFRES = 100
PREFIXE_SOURCE = "navigateur:"

# Libellés affichés dans le tri, par identifiant de site normalisé.
LIBELLES = {
    "indeed": "Indeed",
    "welcome_to_the_jungle": "Welcome to the Jungle",
    "wttj": "Welcome to the Jungle",
    "linkedin": "LinkedIn",
    "hellowork": "HelloWork",
    "apec": "APEC",
    "jobteaser": "JobTeaser",
    "france_travail": "France Travail",
    "meteojob": "Meteojob",
    "cadremploi": "Cadremploi",
    "navigateur": "Navigateur",
}

CONTRATS = {
    "alternance": "alternance", "apprentissage": "alternance", "apprenti": "alternance",
    "contrat d'apprentissage": "alternance", "contrat de professionnalisation": "alternance",
    "stage": "stage", "stagiaire": "stage", "internship": "stage",
    "cdi": "cdi", "cdd": "cdd",
}

# Paramètres de suivi retirés des liens : la même offre partagée deux fois doit rester la même offre.
SUIVI = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid", "ref", "referrer", "source"}


class ErreurImport(ValueError):
    """Message lisible, affiché tel quel par l'interface."""


def _texte(valeur, maximum: int) -> str:
    return nettoyer(valeur if isinstance(valeur, str) else "")[:maximum].strip()


def identifiant_source(source: str) -> str:
    """« Welcome to the Jungle » -> « welcome_to_the_jungle » ; vide ou inconnu -> « navigateur »."""
    slug = "_".join(normaliser(source).split())[:40].strip("_")
    return slug or "navigateur"


def libelle_source(source: str) -> str:
    """« navigateur:indeed » -> « Indeed (trouvée dans le navigateur) »."""
    if not source.startswith(PREFIXE_SOURCE):
        return source
    slug = source[len(PREFIXE_SOURCE):]
    nom = LIBELLES.get(slug, slug.replace("_", " ").strip().title() or "Navigateur")
    return f"{nom} (trouvée dans le navigateur)"


def lien_canonique(lien: str) -> str:
    """Lien web nettoyé de ses paramètres de suivi, ou "" si ce n'est pas un lien http(s)."""
    lien = lien_web(lien)
    if not lien:
        return ""
    morceaux = urlsplit(lien)
    parametres = [(k, v) for k, v in parse_qsl(morceaux.query, keep_blank_values=True)
                  if not k.lower().startswith("utm_") and k.lower() not in SUIVI]
    chemin = morceaux.path.rstrip("/") or "/"
    return urlunsplit((morceaux.scheme.lower(), morceaux.netloc.lower(), chemin, urlencode(parametres), ""))


class OffreImportee(BaseModel):
    """Une offre du fichier. Seuls le titre, la description et le lien d'origine sont obligatoires :
    ce sont eux qui permettent de juger l'offre et de la retrouver. Le reste est repris tel quel,
    jamais deviné."""

    titre: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=50, max_length=50_000)
    url: str = Field(min_length=8, max_length=2_048)
    entreprise: str = Field(default="", max_length=200)
    ville: str = Field(default="", max_length=120)
    contrat: str = Field(default="", max_length=60)
    source: str = Field(default="", max_length=80)
    id_externe: str = Field(default="", max_length=200)
    date_publication: date | None = None
    debut: str = Field(default="", max_length=80)
    ouverte: bool = True

    @field_validator("titre", "entreprise", "ville", "debut", "id_externe", mode="before")
    @classmethod
    def _nettoyer_court(cls, valeur):
        return _texte(valeur, 200)

    @field_validator("description", mode="before")
    @classmethod
    def _nettoyer_description(cls, valeur):
        return nettoyer(valeur if isinstance(valeur, str) else "")

    @field_validator("url", mode="before")
    @classmethod
    def _lien(cls, valeur):
        lien = lien_canonique(valeur if isinstance(valeur, str) else "")
        if not lien:
            raise ValueError("le lien doit être une adresse https:// de l'offre d'origine")
        return lien

    @field_validator("contrat", mode="before")
    @classmethod
    def _contrat(cls, valeur):
        # Un contrat inconnu reste vide : Claude en juge, comme pour une alerte mail sans précision.
        return CONTRATS.get(normaliser(valeur if isinstance(valeur, str) else ""), "")

    @field_validator("date_publication", mode="before")
    @classmethod
    def _date(cls, valeur):
        if isinstance(valeur, str) and valeur.strip():
            try:
                return datetime.fromisoformat(valeur.strip().replace("Z", "+00:00")).date()
            except ValueError:
                raise ValueError("la date de publication doit être au format 2026-12-15") from None
        return valeur or None

    def vers_offre(self, source_par_defaut: str = "") -> Offre:
        slug = identifiant_source(self.source or source_par_defaut)
        # L'identifiant stable vient du lien canonique (ou de l'identifiant du site s'il est fourni) :
        # réimporter le même fichier, ou la même offre avec un lien de suivi différent, ne crée rien.
        graine = f"{slug}|{self.id_externe or self.url}"
        return Offre(
            id=f"{PREFIXE_SOURCE}{slug}:" + hashlib.sha256(graine.encode()).hexdigest()[:20],
            source=f"{PREFIXE_SOURCE}{slug}",
            titre=self.titre,
            entreprise=self.entreprise or "À identifier",
            ville=self.ville,
            contrat=self.contrat,
            url=self.url,
            description=self.description,
            date_publication=self.date_publication,
            debut=self.debut,
            ouverte=self.ouverte,
        )


class FichierOffres(BaseModel):
    version: int = 1
    source: str = Field(default="", max_length=80)
    offres: list[OffreImportee] = Field(min_length=1, max_length=MAX_OFFRES)

    @model_validator(mode="before")
    @classmethod
    def _formes_acceptees(cls, donnees):
        """Le format documenté, mais aussi une simple liste d'offres ou une offre seule."""
        if isinstance(donnees, list):
            return {"offres": donnees}
        if isinstance(donnees, dict) and "offres" not in donnees:
            return {"offres": [donnees]}
        return donnees

    @field_validator("version")
    @classmethod
    def _version_connue(cls, valeur):
        if valeur != 1:
            raise ValueError(f"version {valeur} inconnue (ce logiciel lit la version 1)")
        return valeur


def lire_fichier_offres(contenu: str | bytes | dict | list) -> FichierOffres:
    """Valide tout le fichier avant la moindre écriture. Lève ErreurImport avec un message lisible."""
    if isinstance(contenu, (str, bytes)):
        try:
            contenu = json.loads(contenu)
        except (ValueError, UnicodeDecodeError):
            raise ErreurImport("Ce fichier n'est pas un JSON lisible : vérifie les guillemets et les virgules, "
                               "ou redemande-le.") from None
    try:
        return FichierOffres.model_validate(contenu)
    except ValidationError as e:
        premiere = e.errors()[0]
        endroit = ".".join(str(x) for x in premiere["loc"])
        # « offres.2.url » -> « offre n° 3, champ url », pour retrouver la fautive dans le fichier.
        m = re.match(r"offres\.(\d+)\.(.+)", endroit)
        if m:
            endroit = f"offre n° {int(m.group(1)) + 1}, champ « {m.group(2)} »"
        raise ErreurImport(f"Fichier refusé, rien n'a été importé : {endroit} : {premiere['msg']}.") from None


def situer(ville: str) -> tuple[float, float] | None:
    """Coordonnées d'une ville écrite dans une offre (« 76600 Le Havre », « Le Havre (76) », « Rouen, France »).

    Liste officielle des communes (geo.api.gouv.fr, 0 token). None si introuvable (télétravail, ville étrangère…) :
    l'offre est gardée sans distance, Claude en juge.
    """
    from app.sources.commun import commune_exacte, commune_par_code_postal

    ville = (ville or "").strip()
    if not ville:
        return None
    if (code := re.search(r"\b(\d{2}) ?(\d{3})\b", ville)) and (lieu := commune_par_code_postal("".join(code.groups()))):
        return lieu
    nom = re.sub(r"\(.*?\)|\b\d{2} ?\d{3}\b", " ", ville).split(",")[0].split(" - ")[0]
    nom = re.sub(r"\bcedex\b.*", "", " ".join(nom.split()), flags=re.I).strip()
    return commune_exacte(nom) if nom and len(nom) < 40 else None


def zone_de_recherche() -> tuple[tuple[float, float], int] | None:
    """(centre, rayon en km) réglés dans « Rechercher des offres » : les offres importées suivent le même rayon."""
    from app.recherche import charger_parametres

    parametres = charger_parametres()
    if parametres is None:  # aucune recherche lancée : pas de rayon connu, distance non calculée
        return None
    centre = situer(parametres.ville)
    return (centre, parametres.rayon_km) if centre else None


def _raison_ecart(offre: Offre, rayon_km: int | None = None) -> str:
    """Les évidences écartées avant le jugement, comme dans la recherche (0 token), toujours avec leur raison."""
    if not offre.ouverte:
        return "offre fermée"
    if SENIOR.search(normaliser(offre.titre)):
        return "poste senior ou de direction"
    if pays := residence_hors_france(f"{offre.titre} {offre.description}"):
        return f"résidence exigée hors de France ({pays})"
    if rayon_km is not None and offre.distance_km is not None and offre.distance_km > rayon_km:
        return f"hors rayon ({offre.distance_km} km)"
    return ""


_ZONE_REGLEE = object()


def importer_offres(contenu: str | bytes | dict | list, memoire: Memoire | None = None, zone=_ZONE_REGLEE) -> dict:
    """Fait entrer les offres du fichier dans le circuit : « à juger », sauf doublons et évidences écartées.

    Renvoie le bilan et l'état de chaque offre, pour que l'interface dise exactement ce qui s'est passé.
    """
    fichier = lire_fichier_offres(contenu)
    memoire = memoire or Memoire()
    zone = zone_de_recherche() if zone is _ZONE_REGLEE else zone  # ((lat, lon), rayon) ou None : distance inconnue
    bilan = {"recues": len(fichier.offres), "nouvelles": 0, "deja_vues": 0, "doublons": 0, "ecartees": 0}
    resultats, vues_du_fichier = [], set()
    for importee in fichier.offres:
        offre = importee.vers_offre(fichier.source)
        if offre.id in vues_du_fichier or offre.empreinte in vues_du_fichier:
            bilan["doublons"] += 1
            resultats.append({"id": offre.id, "titre": offre.titre, "entreprise": offre.entreprise,
                              "statut": "doublon", "raison": "déjà dans ce fichier", "source": offre.source})
            continue
        vues_du_fichier |= {offre.id, offre.empreinte}
        if memoire.deja_vue(offre):
            bilan["deja_vues"] += 1
            ligne = memoire.connexion.execute(
                "SELECT * FROM offres WHERE id = ? OR empreinte = ? LIMIT 1", (offre.id, offre.empreinte)).fetchone()
            resultats.append({"id": ligne["id"], "titre": ligne["titre"], "entreprise": ligne["entreprise"],
                              "statut": ligne["statut"], "raison": ligne["raison"] or "déjà vue, jamais jugée deux fois",
                              "source": ligne["source"]})
            continue
        if (autre := memoire.doublon(offre)) is not None:
            bilan["doublons"] += 1
            resultats.append({"id": offre.id, "titre": offre.titre, "entreprise": offre.entreprise,
                              "statut": "doublon", "raison": f"même offre déjà vue via {libelle_source(autre)}",
                              "source": offre.source})
            continue
        if zone and (lieu := situer(offre.ville)):
            offre.lat, offre.lon = lieu
            offre.distance_km = round(distance_km(*zone[0], *lieu), 1)
        raison = _raison_ecart(offre, zone[1] if zone else None)
        statut = "ecartee_prefiltre" if raison else "a_juger"
        memoire.enregistrer(offre, statut, raison)
        bilan["ecartees" if raison else "nouvelles"] += 1
        resultats.append({"id": offre.id, "titre": offre.titre, "entreprise": offre.entreprise,
                          "statut": statut, "raison": raison, "source": offre.source, "distance_km": offre.distance_km})
    return bilan | {"offres": resultats}
