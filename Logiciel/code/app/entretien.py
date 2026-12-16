"""Préparer l'entretien : une fiche sur l'entreprise, rangée avec la candidature (onglet « Entretien »).

Deux sources, de la moins chère à la plus chère :
1. L'annuaire officiel des entreprises (API Recherche d'entreprises, data.gouv.fr, gratuite, sans clé) : identité
   légale, activité, effectif, siège, dirigeants. Code seul, 0 token.
2. Sur ton clic seulement : une recherche web faite par l'IA (≈ 30 000 tokens, comme la recherche d'adresses),
   qui doit citer la page de chaque chiffre et de chaque actualité. Rien n'est inventé : ce qu'elle ne trouve pas
   reste vide. Ton identité est masquée (ia.lancer_claude) ; seuls les éléments utiles de ton profil sont envoyés.
La fiche est chiffrée dans le dossier de la candidature (.travail/entretien.json).
"""

import json
import re
from datetime import date
from pathlib import Path

import requests
import yaml
from pydantic import BaseModel, ValidationError

from app.charte import est_site_valide
from app.dossier import entrees_pour_ia, fichier
from app.ia import lancer_claude
from app.securite import ecrire_texte, lire_texte

CONSIGNE = Path(__file__).parent / "consigne_entretien.md"
FICHE = "entretien.json"
API = "https://recherche-entreprises.api.gouv.fr/search"
ANNUAIRE = "https://annuaire-entreprises.data.gouv.fr/entreprise/"
MODELE = "sonnet"  # recherche et synthèse : un modèle plus capable que pour juger

EFFECTIFS = {"NN": "non employeuse", "00": "0 salarié", "01": "1 ou 2 salariés", "02": "3 à 5 salariés",
             "03": "6 à 9 salariés", "11": "10 à 19 salariés", "12": "20 à 49 salariés", "21": "50 à 99 salariés",
             "22": "100 à 199 salariés", "31": "200 à 249 salariés", "32": "250 à 499 salariés",
             "41": "500 à 999 salariés", "42": "1 000 à 1 999 salariés", "51": "2 000 à 4 999 salariés",
             "52": "5 000 à 9 999 salariés", "53": "10 000 salariés et plus"}
SECTIONS = {"A": "Agriculture, sylviculture et pêche", "B": "Industries extractives", "C": "Industrie manufacturière",
            "D": "Énergie (électricité, gaz)", "E": "Eau, assainissement, déchets", "F": "Construction",
            "G": "Commerce, réparation automobile", "H": "Transports et entreposage", "I": "Hébergement et restauration",
            "J": "Information et communication", "K": "Finance et assurance", "L": "Immobilier",
            "M": "Activités spécialisées, scientifiques et techniques", "N": "Services administratifs et de soutien",
            "O": "Administration publique", "P": "Enseignement", "Q": "Santé et action sociale",
            "R": "Arts, spectacles et loisirs", "S": "Autres services", "T": "Ménages employeurs",
            "U": "Organisations extraterritoriales"}
CATEGORIES = {"PME": "PME", "ETI": "Entreprise de taille intermédiaire", "GE": "Grande entreprise"}


class Source(BaseModel):
    texte: str
    source: str = ""


class Actualite(Source):
    date: str = ""


class Question(BaseModel):
    question: str
    piste: str = ""


class Fiche(BaseModel):
    """La réponse de l'IA, vérifiée avant d'être gardée."""

    site_officiel: str = ""
    en_bref: str = ""
    activite: list[str] = []
    chiffres: list[Source] = []
    actualites: list[Actualite] = []
    culture: list[str] = []
    concurrents: list[str] = []
    poste: list[str] = []
    ce_qu_elle_m_apporte: str = ""  # un paragraphe : ce que l'entreprise et le poste apportent au candidat
    ce_que_je_lui_apporte: str = ""  # un paragraphe : ce que le candidat apporte, d'après son profil seulement
    questions_probables: list[Question] = []
    questions_a_poser: list[str] = []
    sources: list[str] = []


# --- 1. Annuaire officiel (0 token) ----------------------------------------------------------------

def donnees_officielles(entreprise: str, siren: str = "", get=requests.get) -> dict | None:
    """La fiche de l'annuaire des entreprises (data.gouv.fr). None si introuvable ou injoignable."""
    requete = re.sub(r"\D", "", siren)[:9] or re.sub(r"\b(SAS|SASU|SARL|SA|EURL|SNC|SCOP)\b", "", entreprise, flags=re.I)
    if not requete.strip():
        return None
    try:
        reponse = get(API, params={"q": requete.strip(), "per_page": 1}, timeout=15)
        resultats = reponse.json().get("results") or [] if reponse.ok else []
    except (requests.RequestException, ValueError):
        return None
    if not resultats:
        return None
    r = resultats[0]
    siege = r.get("siege") or {}
    dirigeants = [" ".join(x for x in (d.get("prenoms", "").title(), d.get("nom", "").title(), d.get("denomination", ""))
                           if x) + (f" ({d['qualite']})" if d.get("qualite") else "")
                  for d in (r.get("dirigeants") or [])[:4]]
    return {
        "nom": r.get("nom_complet", ""),
        "siren": r.get("siren", ""),
        "activite": " – ".join(x for x in (SECTIONS.get(r.get("section_activite_principale", ""), ""),
                                          f"code NAF {r['activite_principale']}" if r.get("activite_principale") else "") if x),
        "effectif": EFFECTIFS.get(r.get("tranche_effectif_salarie") or "", "non communiqué")
        + (f" ({r['annee_tranche_effectif_salarie']})" if r.get("annee_tranche_effectif_salarie") else ""),
        "categorie": CATEGORIES.get(r.get("categorie_entreprise") or "", ""),
        "creation": r.get("date_creation", ""),
        "siege": siege.get("adresse", ""),
        "etablissements": r.get("nombre_etablissements_ouverts"),
        "dirigeants": dirigeants,
        "lien": ANNUAIRE + r.get("siren", ""),
        "en_activite": r.get("etat_administratif", "A") == "A",
    }


# --- 2. Recherche web par l'IA (sur ton clic) ----------------------------------------------------------

def _infos(dossier: Path) -> dict:
    return yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))


def entrees(dossier: Path, officielles: dict | None) -> str:
    """Tout ce que l'IA reçoit : l'entreprise, le poste, l'offre et les extraits du profil (jamais le profil entier)."""
    infos = _infos(dossier)
    return (f"=== Entreprise ===\n{infos.get('entreprise', '')}\n\n=== Poste ===\n{infos.get('poste', '')}\n\n"
            f"=== Données officielles (annuaire des entreprises) ===\n"
            f"{json.dumps(officielles, ensure_ascii=False) if officielles else 'introuvables'}\n\n{entrees_pour_ia(dossier)}")


def consigne(dossier: Path, officielles: dict | None) -> str:
    return f"{CONSIGNE.read_text(encoding='utf-8')}\n\n{entrees(dossier, officielles)}"


def lire_fiche(texte: str) -> Fiche:
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut < 0 or fin < debut:
        raise ValueError("L'IA n'a pas renvoyé de fiche (JSON) : réessaie.")
    try:
        fiche = Fiche.model_validate(json.loads(texte[debut:fin + 1]))
    except (json.JSONDecodeError, ValidationError) as e:
        raise ValueError(f"Fiche illisible : {str(e).splitlines()[0][:150]}") from e
    if fiche.site_officiel and not est_site_valide(fiche.site_officiel):
        fiche.site_officiel = ""  # un site d'annonces n'est pas le site de l'entreprise
    # Règle n°1 : un chiffre ou une actualité sans page source n'est pas gardé. Seuls les liens web sont gardés
    # (jamais « javascript: » ni autre : ils sont affichés comme liens dans l'interface).
    web = ("https://", "http://")
    fiche.chiffres = [c for c in fiche.chiffres if c.source.startswith(web)]
    fiche.actualites = [a for a in fiche.actualites if a.source.startswith(web)]
    fiche.sources = [s for s in fiche.sources if s.startswith(web)]
    return fiche


def _enregistrer(dossier: Path, fiche: Fiche, officielles: dict | None) -> dict:
    donnees = {"prepare_le": date.today().isoformat(), "officielles": officielles, "fiche": fiche.model_dump()}
    ecrire_texte(fichier(dossier, FICHE), json.dumps(donnees, ensure_ascii=False, indent=1))
    return donnees


def preparer(dossier: Path, lancer=None, get=requests.get) -> dict:
    """Mode automatique : annuaire (0 token) puis recherche web de l'IA. Renvoie la fiche enregistrée."""
    infos = _infos(dossier)
    officielles = donnees_officielles(infos.get("entreprise", ""), str(infos.get("siren") or ""), get=get)
    reponse, _ = (lancer or lancer_claude)(consigne(dossier, officielles), modele=MODELE, delai=600,
                                           outils="WebSearch,WebFetch")
    return _enregistrer(dossier, lire_fiche(reponse), officielles)


def consigne_copier_coller(dossier: Path, get=requests.get) -> str:
    """Mode copier-coller : le message à donner à Claude Code (recherche web autorisée), masqué. Sa réponse est écrite
    dans entretien.json, puis relue, remise en clair et chiffrée par `lire`."""
    from app.masque import masquer

    infos = _infos(dossier)
    officielles = donnees_officielles(infos.get("entreprise", ""), str(infos.get("siren") or ""), get=get)
    ecrire_texte(fichier(dossier, "entretien_officielles.json"), json.dumps(officielles, ensure_ascii=False))
    chemin = fichier(dossier, FICHE)
    return (masquer(consigne(dossier, officielles))[0] +
            f"\n\nAu lieu de répondre dans la conversation, écris ce JSON dans le fichier {chemin}.")


def lire(dossier: Path) -> dict | None:
    """La fiche enregistrée, ou None. Une réponse écrite en clair par Claude Code (copier-coller) est vérifiée,
    remise en clair (repères) et chiffrée."""
    from app.masque import demasquer, masquer

    chemin = fichier(dossier, FICHE)
    if not chemin.exists():
        return None
    texte = lire_texte(chemin)
    try:
        enregistree = json.loads(texte)
    except json.JSONDecodeError:
        enregistree = None
    if isinstance(enregistree, dict) and "fiche" in enregistree:  # déjà relue (sinon : réponse brute de l'IA)
        return enregistree
    brut_officielles = fichier(dossier, "entretien_officielles.json")
    officielles = json.loads(lire_texte(brut_officielles)) if brut_officielles.exists() else None
    texte = demasquer(texte, masquer(consigne(dossier, officielles))[1])
    donnees = _enregistrer(dossier, lire_fiche(texte), officielles)
    brut_officielles.unlink(missing_ok=True)
    return donnees
