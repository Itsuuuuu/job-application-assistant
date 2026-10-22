"""Importer ses propres données dans le brouillon du profil : archive LinkedIn (téléchargée à la main) et dépôts GitHub.

Rien n'est enregistré directement : tout va dans profil.brouillon.yaml, que tu relis dans « Mon profil » avant
d'enregistrer (comme le brouillon préparé depuis ton CV). Rien n'est inventé : ce qui manque vaut « A_COMPLETER ».
Ce qui est déjà dans ton profil n'est pas dupliqué. 0 token : tout est fait par le code.

- LinkedIn : « Paramètres et confidentialité > Confidentialité des données > Obtenir une copie de vos données ».
  Pas de scraping (règle n°4) : seulement l'archive que LinkedIn te donne.
- GitHub : API publique officielle (api.github.com, sans clé, 60 requêtes par heure), dépôts publics non copiés (forks exclus).
"""

import csv
import io
import re
import zipfile
from pathlib import Path

import requests
import yaml

from app import profil as _profil
from app.offres import normaliser
from app.securite import ecrire_texte, lire_texte

A_COMPLETER = "A_COMPLETER"
MOIS = {"jan": "janv.", "feb": "févr.", "mar": "mars", "apr": "avr.", "may": "mai", "jun": "juin", "jul": "juil.",
        "aug": "août", "sep": "sept.", "oct": "oct.", "nov": "nov.", "dec": "déc."}
NIVEAUX = {"native or bilingual proficiency": "langue maternelle ou bilingue", "full professional proficiency": "courant",
           "professional working proficiency": "professionnel", "limited working proficiency": "intermédiaire",
           "elementary proficiency": "notions"}


# --- Brouillon : base, fusion, enregistrement -------------------------------------------------

def _brouillon_chemin() -> Path:
    return _profil.CHEMIN_PROFIL.parent / "profil.brouillon.yaml"


def base() -> dict:
    """Le brouillon en cours, sinon le profil actuel, sinon le modèle vierge."""
    for chemin in (_brouillon_chemin(), _profil.CHEMIN_PROFIL, _profil.MODELES / "profil.exemple.yaml"):
        if chemin.exists():
            return yaml.safe_load(lire_texte(chemin)) or {}  # le modèle vierge est en clair : lu tel quel
    return {}


def _vide(valeur) -> bool:
    return valeur in (None, "", A_COMPLETER, "Prénom Nom") or (isinstance(valeur, str) and valeur.startswith("A_COMPLETER"))


def _identifiant(texte: str, prefixe: str, existants: set[str]) -> str:
    racine = f"{prefixe}_{'_'.join(normaliser(texte).split()[:4]) or 'element'}"
    identifiant, i = racine, 2
    while identifiant in existants:
        identifiant, i = f"{racine}_{i}", i + 1
    return identifiant


def fusionner(donnees: dict, ajouts: dict) -> tuple[dict, dict]:
    """Ajoute au profil ce qui n'y est pas encore. Renvoie (profil fusionné, nombre d'éléments ajoutés par rubrique)."""
    donnees = dict(donnees)
    compte = {}
    identite = dict(donnees.get("identite") or {})
    for cle, valeur in (ajouts.get("identite") or {}).items():
        if valeur and _vide(identite.get(cle)):
            identite[cle] = valeur
            compte["identité"] = compte.get("identité", 0) + 1
    donnees["identite"] = identite

    def ajouter(rubrique: str, cle_de, libelle: str):
        actuels = [e for e in (donnees.get(rubrique) or []) if not _modele(e)]
        vus = {cle_de(e) for e in actuels}
        nouveaux = [e for e in ajouts.get(rubrique) or [] if cle_de(e) not in vus]
        ids = {e.get("id") for e in actuels if isinstance(e, dict)}
        for e in nouveaux:
            if "id" in e:
                e["id"] = _identifiant(e.get("titre") or e.get("nom") or "", e["id"], ids)
                ids.add(e["id"])
        donnees[rubrique] = actuels + nouveaux
        if nouveaux:
            compte[libelle] = len(nouveaux)

    ajouter("formation", lambda e: (normaliser(e.get("ecole", "")), normaliser(e.get("diplome", ""))), "formations")
    ajouter("experiences", lambda e: normaliser(e.get("titre", "")), "expériences")
    ajouter("projets", lambda e: normaliser(e.get("nom", "")), "projets")
    ajouter("langues", lambda e: normaliser(e.get("langue", "")), "langues")

    competences = dict(donnees.get("competences") or {})
    connues = {normaliser(c) for liste in competences.values() if isinstance(liste, list) for c in liste}
    for categorie, liste in (ajouts.get("competences") or {}).items():
        nouvelles = [c for c in liste if normaliser(c) not in connues]
        if nouvelles:
            competences[categorie] = list(competences.get(categorie) or []) + nouvelles
            connues |= {normaliser(c) for c in nouvelles}
            compte["compétences"] = compte.get("compétences", 0) + len(nouvelles)
    donnees["competences"] = competences
    return donnees, compte


def _modele(element) -> bool:
    """Les lignes d'exemple du profil vierge (« Intitulé - Entreprise », « Nom du projet »…) sont remplacées."""
    texte = " ".join(str(v) for v in element.values()) if isinstance(element, dict) else str(element)
    return any(m in texte for m in ("Intitulé - Entreprise", "Nom du projet", "Nom de l'école", "Ce que tu as fait"))


def enregistrer_brouillon(ajouts: dict) -> dict:
    donnees, compte = fusionner(base(), ajouts)
    chemin = _brouillon_chemin()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ecrire_texte(chemin, yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120))
    return compte


# --- LinkedIn --------------------------------------------------------------------------------------

def _date_linkedin(texte: str) -> str:
    """« Feb 2023 » -> « févr. 2023 » ; « 2021 » reste « 2021 »."""
    texte = (texte or "").strip()
    trouve = re.match(r"([A-Za-z]{3})[a-z]* (\d{4})", texte)
    return f"{MOIS.get(trouve.group(1).lower(), trouve.group(1))} {trouve.group(2)}" if trouve else texte


def _periode(debut: str, fin: str) -> str:
    debut, fin = _date_linkedin(debut), _date_linkedin(fin)
    if not debut:
        return A_COMPLETER
    return f"{debut} - {fin or 'aujourd’hui'}"


def _lignes(texte: str) -> list[str]:
    """Une description LinkedIn -> une mission ou un fait par ligne (puces et phrases)."""
    morceaux = re.split(r"\n+|\s*[•·▪-]\s+(?=[A-ZÀ-Ý])", (texte or "").strip())
    return [m.strip(" .;-•") for m in morceaux if len(m.strip(" .;-•")) > 3]


def _lire_csv(archive: zipfile.ZipFile, nom: str, colonne: str) -> list[dict]:
    """Un fichier de l'archive (n'importe quel dossier), en sautant les notes que LinkedIn met parfois avant l'en-tête."""
    chemin = next((n for n in archive.namelist() if n.lower().endswith(nom.lower())), None)
    if not chemin:
        return []
    texte = archive.read(chemin).decode("utf-8-sig", errors="replace")
    lignes = texte.splitlines()
    debut = next((i for i, l in enumerate(lignes) if colonne in l), None)
    if debut is None:
        return []
    return list(csv.DictReader(io.StringIO("\n".join(lignes[debut:]))))


def lire_linkedin(contenu: bytes) -> dict:
    """L'archive .zip de LinkedIn -> éléments de profil (même forme que profil.yaml)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(contenu))
    except zipfile.BadZipFile as e:
        raise ValueError("Ce n'est pas l'archive .zip téléchargée depuis LinkedIn.") from e
    with archive:
        profil = (_lire_csv(archive, "Profile.csv", "First Name") or [{}])[0]
        emails = _lire_csv(archive, "Email Addresses.csv", "Email Address")
        telephones = _lire_csv(archive, "PhoneNumbers.csv", "Number")
        postes = _lire_csv(archive, "Positions.csv", "Company Name")
        ecoles = _lire_csv(archive, "Education.csv", "School Name")
        competences = _lire_csv(archive, "Skills.csv", "Name")
        langues = _lire_csv(archive, "Languages.csv", "Name")
        projets = _lire_csv(archive, "Projects.csv", "Title")
    if not any((profil, postes, ecoles, competences)):
        raise ValueError("Je ne trouve ni profil, ni postes, ni formations dans cette archive : vérifie que c'est bien "
                         "celle de LinkedIn (« Obtenir une copie de vos données »).")
    nom = f"{profil.get('First Name', '')} {profil.get('Last Name', '')}".strip()
    principal = next((e for e in emails if (e.get("Primary") or "").lower() == "yes"), emails[0] if emails else {})
    return {
        "identite": {"nom": nom, "email": principal.get("Email Address", ""),
                     "telephone": (telephones[0].get("Number", "") if telephones else "")},
        "experiences": [{"id": "linkedin", "titre": f"{p.get('Title', '').strip()} - {p.get('Company Name', '').strip()}",
                         "periode": _periode(p.get("Started On", ""), p.get("Finished On", "")),
                         "missions": _lignes(p.get("Description", "")) or A_COMPLETER}
                        for p in postes if p.get("Title") or p.get("Company Name")],
        "formation": [{"ecole": e.get("School Name", "").strip() or A_COMPLETER,
                       "diplome": e.get("Degree Name", "").strip() or A_COMPLETER,
                       "periode": _periode(e.get("Start Date", ""), e.get("End Date", "")),
                       **({"specialite": e["Notes"].strip()} if (e.get("Notes") or "").strip() else {})}
                      for e in ecoles if e.get("School Name")],
        "projets": [{"id": "linkedin", "nom": p.get("Title", "").strip(), "angles": [],
                     "faits": _lignes(p.get("Description", "")) or [A_COMPLETER],
                     **({"lien": p["Url"].strip()} if (p.get("Url") or "").strip() else {})}
                    for p in projets if p.get("Title")],
        "competences": {"linkedin": [c["Name"].strip() for c in competences if (c.get("Name") or "").strip()]},
        "langues": [{"langue": l.get("Name", "").strip(),
                     "niveau": NIVEAUX.get((l.get("Proficiency") or "").strip().lower(), A_COMPLETER)}
                    for l in langues if l.get("Name")],
    }


def importer_linkedin(contenu: bytes) -> dict:
    return enregistrer_brouillon(lire_linkedin(contenu))


# --- GitHub ------------------------------------------------------------------------------------------

def lire_github(utilisateur: str) -> dict:
    utilisateur = utilisateur.strip().rstrip("/").split("/")[-1].lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", utilisateur):
        raise ValueError("Nom d'utilisateur GitHub invalide (ex. « octocat » ou https://github.com/octocat).")
    try:
        reponse = requests.get(f"https://api.github.com/users/{utilisateur}/repos",
                               params={"per_page": 100, "sort": "updated", "type": "owner"},
                               headers={"Accept": "application/vnd.github+json"}, timeout=20)
    except requests.RequestException as e:
        raise ValueError(f"GitHub injoignable : {e}") from e
    if reponse.status_code == 404:
        raise ValueError(f"Utilisateur GitHub introuvable : {utilisateur}")
    if reponse.status_code == 403:
        raise ValueError("GitHub limite les demandes sans compte (60 par heure) : réessaie dans une heure.")
    reponse.raise_for_status()
    depots = [d for d in reponse.json() if not d.get("fork") and not d.get("archived")]
    langages = list(dict.fromkeys(d["language"] for d in depots if d.get("language")))
    return {
        "identite": {"github": f"https://github.com/{utilisateur}"},
        "projets": [{"id": "github", "nom": d["name"], "angles": [],
                     "faits": [d["description"].strip()] if (d.get("description") or "").strip() else [A_COMPLETER],
                     "lien": d.get("html_url", "")} for d in depots],
        "competences": {"langages": langages} if langages else {},
    }


def importer_github(utilisateur: str) -> dict:
    return enregistrer_brouillon(lire_github(utilisateur))


# --- Première utilisation ------------------------------------------------------------------------------

MARQUE = _profil.DONNEES / "accueil_fait"


def accueil_a_afficher() -> bool:
    """Vrai à la première utilisation, jusqu'à ce que tu cliques « Terminé » ou « Plus tard »."""
    return not MARQUE.exists()


def accueil_fini() -> None:
    MARQUE.parent.mkdir(parents=True, exist_ok=True)
    MARQUE.write_text("ok\n", encoding="utf-8")
