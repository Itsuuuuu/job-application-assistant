"""Pages carrières d'entreprises choisies par toi, lues par les API publiques officielles des outils de recrutement.

Aucun scraping : ces adresses sont publiées par l'éditeur de l'outil exactement pour afficher les offres ailleurs
(sans clé, vérifié le 2026-10-17) :
- Greenhouse : boards-api.greenhouse.io/v1/boards/{entreprise}/jobs   (doc officielle « Job Board API »)
- Lever      : api.lever.co/v0/postings/{entreprise}                   (doc officielle « postings-api »)
- Ashby      : api.ashbyhq.com/posting-api/job-board/{entreprise}      (doc officielle « Job Postings API »)
- Recruitee  : {entreprise}.recruitee.com/api/offers/                  (doc officielle « Careers Site API »)
- Personio   : {entreprise}.jobs.personio.de/xml                       (flux officiel, si l'entreprise l'a activé)

La liste des entreprises suivies est dans code/donnees/carrieres.yaml (hors git). Les offres hors de France ou trop
loin sont écartées au pré-filtre, avec leur raison, avant tout passage par Claude (0 token).
"""

import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
import yaml

from app.offres import Offre, nettoyer, normaliser
from app.profil import DONNEES
from app.sources.commun import ErreurSource, appeler, commune_exacte, contrat_du_texte

NOM = "carrieres"
LIBELLE = "Pages carrières d'entreprises"
DESCRIPTION = ("Les offres publiées sur le site des entreprises que tu choisis (si elles utilisent Greenhouse, Lever, "
               "Ashby, Recruitee ou Personio).")
CONTRATS = {"stage", "alternance", "cdi"}
CLES: dict = {}
INSCRIPTION = None
ESSENTIELLE = False
CHEMIN = DONNEES / "carrieres.yaml"
OUTILS = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "recruitee": "Recruitee", "personio": "Personio"}
AVERTISSEMENTS: list[str] = []  # entreprises injoignables lors de la dernière recherche (les autres continuent)

# Adresse vue dans le lien collé (ou dans la page carrières) -> (outil, identifiant de l'entreprise chez l'outil)
MOTIFS = [
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)"),
    ("greenhouse", r"greenhouse\.io/embed/job_board(?:/js)?\?for=([\w-]+)"),
    ("greenhouse", r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?!embed)([\w-]+)"),
    ("lever", r"(?:jobs|api)\.(eu\.)?lever\.co/(?:v0/postings/)?([\w.-]+)"),
    ("ashby", r"(?:jobs\.ashbyhq\.com|api\.ashbyhq\.com/posting-api/job-board)/([\w.%-]+)"),
    ("recruitee", r"([\w-]+)\.recruitee\.com"),
    ("personio", r"([\w-]+)\.jobs\.personio\.(?:de|com)"),
]


# --- Liste des entreprises suivies ---------------------------------------------------------

def lister(chemin: Path | None = None) -> list[dict]:
    chemin = Path(chemin or CHEMIN)
    return (yaml.safe_load(chemin.read_text(encoding="utf-8")) or []) if chemin.exists() else []


def _ecrire(entreprises: list[dict], chemin: Path | None = None) -> None:
    chemin = Path(chemin or CHEMIN)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(yaml.safe_dump(entreprises, allow_unicode=True, sort_keys=False), encoding="utf-8")


def configuree() -> bool:
    return bool(lister())


def reconnaitre(texte: str) -> tuple[str, str] | None:
    """(outil, identifiant) d'après un lien ou le code d'une page, ou None."""
    for outil, motif in MOTIFS:
        trouve = re.search(motif, texte, flags=re.I)
        if trouve:
            if outil == "lever":
                return outil, ("eu:" if trouve.group(1) else "") + trouve.group(2)
            return outil, trouve.group(1)
    return None


def ajouter(lien: str, nom: str = "") -> dict:
    """Ajoute une entreprise à suivre. Le lien peut être sa page chez l'outil ou sa propre page carrières."""
    lien = lien.strip()
    if not re.match(r"https?://", lien):
        raise ValueError("Colle l'adresse complète de la page carrières (elle commence par https://).")
    trouve = reconnaitre(lien)
    if trouve is None:  # page carrières sur le site de l'entreprise : on cherche l'outil intégré, une seule lecture
        try:
            page = requests.get(lien, timeout=20, headers={"User-Agent": "assistant-candidature (usage personnel)"})
            trouve = reconnaitre(page.text)
        except requests.RequestException as e:
            raise ValueError(f"Page injoignable : {e}") from e
    if trouve is None:
        raise ValueError("Je ne reconnais pas l'outil de recrutement de cette page (seuls Greenhouse, Lever, Ashby, "
                         "Recruitee et Personio ont une API publique). Ajoute plutôt ses offres à la main.")
    outil, identifiant = trouve
    annonces = lire_annonces(outil, identifiant)  # vérifie que l'adresse répond vraiment
    entree = {"id": f"{outil}:{identifiant}", "nom": nom.strip() or _nom_par_defaut(outil, identifiant),
              "outil": outil, "identifiant": identifiant, "lien": lien}
    entreprises = [e for e in lister() if e["id"] != entree["id"]] + [entree]
    _ecrire(entreprises)
    return dict(entree, offres=len(annonces))


def supprimer(id_: str) -> None:
    _ecrire([e for e in lister() if e["id"] != id_])


def _nom_par_defaut(outil: str, identifiant: str) -> str:
    if outil == "greenhouse":
        try:
            return requests.get(f"https://boards-api.greenhouse.io/v1/boards/{identifiant}", timeout=20).json()["name"]
        except (requests.RequestException, ValueError, KeyError):
            pass
    return re.sub(r"[-_.]+", " ", identifiant.removeprefix("eu:")).strip().title()


# --- Lecture des annonces, outil par outil -> une forme commune -------------------------------

def lire_annonces(outil: str, identifiant: str) -> list[dict]:
    """[{id, titre, lieu, pays, distanciel, type, description, url}] ; ErreurSource si l'adresse ne répond pas."""
    libelle = f"{OUTILS[outil]} ({identifiant})"
    if outil == "greenhouse":
        donnees = appeler("GET", f"https://boards-api.greenhouse.io/v1/boards/{identifiant}/jobs", libelle,
                          params={"content": "true"}).json()
        return [{"id": j["id"], "titre": j.get("title", ""), "lieu": (j.get("location") or {}).get("name", ""),
                 "pays": "", "distanciel": False, "type": "", "url": j.get("absolute_url", ""),
                 "description": html.unescape(j.get("content") or "")} for j in donnees.get("jobs", [])]
    if outil == "lever":
        hote = "api.eu.lever.co" if identifiant.startswith("eu:") else "api.lever.co"
        donnees = appeler("GET", f"https://{hote}/v0/postings/{identifiant.removeprefix('eu:')}", libelle,
                          params={"mode": "json"}).json()
        return [{"id": j["id"], "titre": j.get("text", ""), "lieu": (j.get("categories") or {}).get("location", ""),
                 "pays": j.get("country") or "", "distanciel": j.get("workplaceType") == "remote",
                 "type": (j.get("categories") or {}).get("commitment", ""), "url": j.get("hostedUrl", ""),
                 "description": j.get("descriptionPlain") or j.get("description") or ""} for j in donnees]
    if outil == "ashby":
        donnees = appeler("GET", f"https://api.ashbyhq.com/posting-api/job-board/{identifiant}", libelle).json()
        return [{"id": j.get("id") or j.get("jobUrl"), "titre": j.get("title", ""), "lieu": j.get("location", ""),
                 "pays": ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry", ""),
                 "distanciel": bool(j.get("isRemote")), "type": j.get("employmentType", ""),
                 "url": j.get("jobUrl") or j.get("applyUrl", ""), "description": j.get("descriptionPlain", "")}
                for j in donnees.get("jobs", []) if j.get("isListed", True)]
    if outil == "recruitee":
        donnees = appeler("GET", f"https://{identifiant}.recruitee.com/api/offers/", libelle).json()
        return [{"id": j["id"], "titre": j.get("title", ""), "lieu": j.get("city") or j.get("location", ""),
                 "pays": j.get("country_code") or "", "distanciel": bool(j.get("remote")),
                 "type": j.get("employment_type_code", ""), "url": j.get("careers_url", ""),
                 "description": j.get("description", "")} for j in donnees.get("offers", [])]
    if outil == "personio":
        texte = appeler("GET", f"https://{identifiant}.jobs.personio.de/xml", libelle, params={"language": "fr"}).text
        try:
            racine = ET.fromstring(texte)
        except ET.ParseError as e:
            raise ErreurSource(f"{libelle} : flux illisible ({e}).") from e
        annonces = []
        for p in racine.iter("position"):
            description = " ".join(v.text or "" for v in p.iter("value"))
            annonces.append({"id": p.findtext("id", ""), "titre": p.findtext("name", ""),
                             "lieu": p.findtext("office", ""), "pays": "", "distanciel": False,
                             "type": p.findtext("employmentType", ""), "description": description,
                             "url": f"https://{identifiant}.jobs.personio.de/job/{p.findtext('id', '')}"})
        return annonces
    raise ErreurSource(f"Outil inconnu : {outil}")


# --- Annonce -> offre au format commun --------------------------------------------------------

TYPES = [  # type d'emploi déclaré par l'outil -> contrat (l'intitulé passe avant, voir contrat_du_texte)
    (r"intern|stage", "stage"),
    (r"apprenti|trainee|work.?study|alternance", "alternance"),
    (r"contract|temporary|fixed|cdd|freelance|interim|part.?time", "cdd"),
]
SANS_LIEU = {"france", "remote", "hybrid", "hybride", "teletravail", "full remote", "anywhere"}
DISTANCIEL = re.compile(r"\b(remote|t[ée]l[ée]travail|full.?remote|distanciel|anywhere)\b", re.I)


def contrat(titre: str, type_emploi: str) -> str:
    par_type = next((c for motif, c in TYPES if re.search(motif, type_emploi or "", re.I)), "cdi")
    return contrat_du_texte(titre, par_type)


def situer(lieu: str, pays: str, distanciel: bool) -> tuple[float | None, float | None, str]:
    """(lat, lon, raison d'écarter). La ville est cherchée parmi les communes françaises (nom exact).

    Le télétravail ne suffit pas : « Remote », « France » ou rien sont gardés (distance inconnue, Claude en jugera),
    mais un télétravail rattaché à un lieu étranger (« Abu Dhabi, UAE ») est écarté.
    """
    pays = (pays or "").strip().lower()
    if pays and pays not in ("fr", "fra", "france"):
        return None, None, f"lieu hors de France ({lieu or pays})"
    morceaux = [m.strip() for m in re.split(r"[,;/|()]| - ", lieu or "") if m.strip()]
    for morceau in morceaux:
        if normaliser(morceau) not in SANS_LIEU and not DISTANCIEL.search(morceau):
            coordonnees = commune_exacte(morceau)
            if coordonnees:
                return coordonnees[0], coordonnees[1], ""
    if all(normaliser(m) in SANS_LIEU or DISTANCIEL.search(m) for m in morceaux) or "france" in normaliser(lieu).split():
        return None, None, ""
    return None, None, f"lieu hors de France ou inconnu ({lieu})"


def convertir(annonce: dict, entreprise: dict) -> Offre:
    lat, lon, ecart = situer(annonce["lieu"], annonce["pays"], annonce["distanciel"])
    titre = nettoyer(annonce["titre"])
    return Offre(
        id=f"{entreprise['id']}:{annonce['id']}",
        source=NOM,
        titre=titre,
        entreprise=entreprise["nom"],
        ville=nettoyer(annonce["lieu"]) + (" (télétravail)" if annonce["distanciel"] else ""),
        contrat=contrat(titre, annonce["type"]),
        url=annonce["url"],
        description=nettoyer(annonce["description"]),
        lat=lat,
        lon=lon,
        ecart=ecart,  # date non utilisée : une offre encore publiée sur la page carrières est ouverte
    )


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list]:
    AVERTISSEMENTS.clear()
    offres = []
    for entreprise in lister():
        try:
            annonces = lire_annonces(entreprise["outil"], entreprise["identifiant"])
        except ErreurSource as e:  # une page en panne n'arrête pas les autres
            AVERTISSEMENTS.append(f"Page carrières {entreprise['nom']} : {e}")
            continue
        offres += [convertir(a, entreprise) for a in annonces]
    return offres, []
