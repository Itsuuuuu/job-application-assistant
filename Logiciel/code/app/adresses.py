"""Adresse mail des candidatures spontanées : cherchée sur le web, VÉRIFIÉE par le code. Rien n'est inventé (règle n°1).

Les sources (La Bonne Alternance, La Bonne Boîte) ne donnent pas d'adresse. Pour chaque candidature spontanée sans « À » :
1. Code seul, 0 token : si le site de l'entreprise est connu, lecture de ses pages contact / mentions légales / recrutement.
2. Sinon l'IA (modèle léger), avec la recherche web et la lecture de pages pour seuls outils, cherche l'adresse publiée
   par l'entreprise et donne la page où elle l'a lue.
3. Le code relit cette page : l'adresse n'est gardée que si elle y est écrite. Sinon elle est refusée.
La page doit aussi citer l'entreprise (nom ou SIREN). Plafond par jour (Réglages : max_adresses_par_jour, 3 par défaut) :
une recherche web coûte environ 35 000 tokens (mesuré le 2026-10-18). Les adresses personnelles (prenom.nom@) sont refusées.
"""

import json
import re
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import yaml

from app.dossier import fichier, lire_mail
from app.ia import ErreurIA, lancer_claude
from app.memoire import Memoire
from app.offres import nom_entreprise, normaliser
from app.profil import DONNEES
from app.reglages import charger_reglages
from app.securite import ecrire_texte, lire_texte

EMAIL = re.compile(r"[a-z0-9][a-z0-9._%+-]*@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", re.I)
PREFERES = ("recrutement", "recrutements", "rh", "drh", "jobs", "job", "emploi", "emplois", "carriere", "carrieres",
            "careers", "candidature", "candidatures", "talent", "talents", "hr", "contact", "info", "infos", "accueil",
            "bonjour", "hello", "secretariat", "direction")
EXCLUS = re.compile(r"no-?reply|donotreply|exemple|example|sentry|wixpress|privacy|rgpd|dpo|gdpr|webmaster|abuse|"
                    r"postmaster|\.(png|jpe?g|gif|svg|webp)$", re.I)
PAGES = ("", "contact", "nous-contacter", "contactez-nous", "mentions-legales", "recrutement", "carrieres", "emploi")
FICHIER_MANUEL = DONNEES / "adresses.json"  # mode copier-coller : réponse écrite par l'IA, relue et vérifiée ici
_verrou = threading.Lock()
_progres: dict = {"en_cours": False, "total": 0, "trouvees": [], "non_trouvees": [], "fin": None}


# --- Lecture de pages et choix d'une adresse (code seul) ---------------------------------------

def lire_page(url: str) -> str:
    try:
        reponse = requests.get(url, timeout=15, headers={"User-Agent": "assistant-candidature (usage personnel)"})
    except requests.RequestException:
        return ""
    if not reponse.ok or "html" not in reponse.headers.get("content-type", "html"):
        return ""
    return reponse.text[:2_000_000]


def emails_de(texte: str) -> list[str]:
    """Adresses écrites dans une page, y compris « contact [at] site.fr » ou « contact (arobase) site.fr »."""
    texte = re.sub(r"\s*[\[(]\s*(at|arobase)\s*[\])]\s*", "@", texte or "", flags=re.I)
    texte = re.sub(r"\s*[\[(]\s*(dot|point)\s*[\])]\s*", ".", texte, flags=re.I)
    return list(dict.fromkeys(e.lower().rstrip(".") for e in EMAIL.findall(texte) if not EXCLUS.search(e)))


# Mots d'une adresse de service (dgrh.relations_ecoles@...) : avec eux, plusieurs mots ne sont pas un nom de personne
SERVICES = set(PREFERES) | {"dgrh", "drh", "grh", "relations", "relation", "ecole", "ecoles", "stage", "stages",
                            "alternance", "alternances", "apprentissage", "service", "services", "equipe", "team",
                            "admin", "administration", "candidat", "candidats", "jeunes", "diplomes", "campus"}


def _personnelle(email: str) -> bool:
    """prenom.nom@, prenom.nom-compose@... : adresse d'une personne, pas de l'entreprise (on ne s'en sert pas)."""
    local = email.split("@")[0]
    if local in PREFERES or not re.fullmatch(r"[a-z]+(?:[._-][a-z]+)+", local):
        return False
    return not any(mot in SERVICES or any(mot.startswith(p) for p in PREFERES if len(p) > 3)
                   for mot in re.split(r"[._-]", local))


def _base(domaine: str) -> str:
    """recrutement.exemple.fr -> exemple.fr (les deux derniers morceaux du nom de domaine)."""
    return ".".join(domaine.lower().split(":")[0].removeprefix("www.").split(".")[-2:])


def meme_domaine(email: str, url: str) -> bool:
    """L'adresse est-elle sur le domaine du site qui la publie ? Un annuaire d'entreprises, un
    communiqué de presse ou le site d'un tiers recopient des adresses parfois périmées : on ne les garde pas."""
    return bool(email and url) and _base(email.split("@")[-1]) == _base(urlparse(url).netloc)


def meilleure(emails: list[str], domaine: str = "") -> str | None:
    """Recrutement / RH avant contact ; sur le domaine du site si on le connaît ; jamais une adresse personnelle."""
    candidates = [e for e in emails if not _personnelle(e)]
    if domaine:
        candidates = [e for e in candidates if e.endswith("@" + domaine) or e.endswith("." + domaine)] or candidates

    def rang(email: str) -> int:
        local = email.split("@")[0]
        return next((i for i, p in enumerate(PREFERES) if local == p or local.startswith(p)), len(PREFERES))

    return min(candidates, key=rang) if candidates else None


def chercher_sur_site(site: str) -> tuple[str, str] | None:
    """(adresse, page) en lisant quelques pages du site de l'entreprise. 0 token."""
    if not site:
        return None
    site = site if site.startswith("http") else f"https://{site}"
    domaine = urlparse(site).netloc.removeprefix("www.")
    for page in PAGES:
        url = urljoin(site.rstrip("/") + "/", page)
        email = meilleure(emails_de(lire_page(url)), domaine)
        if email:
            return email, url
    return None


def cite_l_entreprise(page: str, entreprise: dict) -> bool:
    """La page parle-t-elle bien de cette entreprise (son nom, ou son SIREN dans les mentions légales) ?"""
    siren = re.sub(r"\D", "", (entreprise.get("id") or "").removeprefix("siret:"))[:9]
    nom = nom_entreprise(entreprise.get("nom") or "")
    return bool((siren and len(siren) == 9 and siren in re.sub(r"\D", "", page)) or (nom and nom in normaliser(page)))


def verifier(email: str, url: str, entreprise: dict | None = None) -> bool:
    """L'adresse est-elle vraiment écrite sur la page citée, et la page parle-t-elle de l'entreprise ?"""
    page = lire_page(url) if email and url else ""
    return bool(page) and email.lower() in emails_de(page) and (entreprise is None or cite_l_entreprise(page, entreprise))


# --- Recherche par l'IA -------------------------------------------------------------------------

CONSIGNE = """Trouve l'adresse e-mail publiée par l'entreprise elle-même pour la contacter ou pour postuler.
Entreprise : {nom}
Adresse : {adresse}
SIRET : {siret}
Cherche sur son site officiel (pages contact, mentions légales, recrutement) : l'adresse doit être sur le même domaine
que la page (pas d'annuaire d'entreprises, ni de communiqué de presse, ni d'adresse d'une personne nommée).
N'invente jamais d'adresse et ne la déduis pas d'un format (pas de prenom.nom@...) : elle doit être écrite sur la page.
Réponds uniquement par un JSON, sans texte autour :
{{"email": "adresse trouvée", "url": "adresse exacte de la page où elle est écrite"}} ou {{"email": null}}"""


def demander_a_l_ia(entreprise: dict, lancer=None) -> tuple[str, str] | None:
    consigne = CONSIGNE.format(nom=entreprise["nom"], adresse=entreprise.get("adresse") or "non précisée",
                               siret=(entreprise.get("id") or "").removeprefix("siret:") or "non précisé")
    reponse, _ = (lancer or lancer_claude)(consigne, modele="haiku", delai=300, outils="WebSearch,WebFetch")
    trouve = re.search(r"\{.*\}", reponse, re.S)
    try:
        donnees = json.loads(trouve.group()) if trouve else {}
    except json.JSONDecodeError:
        return None
    email, url = str(donnees.get("email") or "").strip().lower(), str(donnees.get("url") or "").strip()
    return (email, url) if email and url else None


def trouver(entreprise: dict, lancer=None, ia: bool = True) -> dict:
    """{email, page, methode} ou {email: None, raison}. L'adresse vient toujours d'une page relue par le code."""
    trouve = chercher_sur_site(entreprise.get("site") or "")
    if trouve:
        return {"email": trouve[0], "page": trouve[1], "methode": "site de l'entreprise"}
    if not ia:
        return {"email": None, "raison": "pas de site connu"}
    propose = demander_a_l_ia(entreprise, lancer)
    if not propose:
        return {"email": None, "raison": "aucune adresse publiée trouvée"}
    email, url = propose
    if not _personnelle(email) and meme_domaine(email, url) and verifier(email, url, entreprise):
        return {"email": email, "page": url, "methode": "recherche web (vérifiée)"}
    # L'adresse proposée n'est pas sur la page ; si la page est bien celle de l'entreprise, on prend une adresse qui y est
    page = lire_page(url)
    if page and cite_l_entreprise(page, entreprise):
        autre = meilleure(emails_de(page), urlparse(url).netloc.removeprefix("www."))
        if autre and meme_domaine(autre, url):
            return {"email": autre, "page": url, "methode": "page trouvée par la recherche web (vérifiée)"}
        if not meme_domaine(email, url) and email in emails_de(page):
            return {"email": None, "raison": f"adresse proposée ({email}) lue sur un autre site que celui de "
                                             f"l'entreprise ({urlparse(url).netloc}, annuaire ou tiers, parfois périmé) : refusée"}
    return {"email": None, "raison": f"adresse proposée ({email}) introuvable sur la page citée, ou page d'une autre "
                                     "entreprise : refusée"}


# --- Dossiers concernés ----------------------------------------------------------------------------

def sans_adresse() -> list[Path]:
    """Candidatures spontanées rédigées, sans adresse, pas encore cherchées."""
    from app.envoi import ADRESSE_VALIDE, est_spontanee
    from app.validation import _infos, statut, tous_les_dossiers

    resultat = []
    for dossier in tous_les_dossiers():
        if not est_spontanee(dossier) or statut(dossier) in ("envoye", "supprime", "attente_claude"):
            continue
        if not fichier(dossier, "mail.txt").exists() or ADRESSE_VALIDE.match(lire_mail(dossier)[0]):
            continue
        infos = _infos(dossier)
        if infos.get("canal") and "@" not in infos["canal"]:
            continue  # on y candidate par un formulaire ou une page carrières, pas par mail : rien à chercher
        if not infos.get("adresse_cherchee_le"):
            resultat.append(dossier)
    return resultat


def _entreprise(dossier: Path) -> dict:
    from app.validation import _infos

    infos = _infos(dossier)
    with Memoire() as m:
        ligne = m.entreprise(infos.get("id_entreprise") or "")
    return dict(ligne) if ligne else {"nom": infos["entreprise"], "adresse": "", "site": "", "id": ""}


def deja_refusee(dossier: Path, email: str) -> bool:
    """Adresse déjà refusée pour ce dossier (mail revenu « adresse inexistante », personne nommée…) : jamais reprise."""
    from app.validation import _infos

    return bool(email) and email.lower() in {str(r.get("email", "")).lower()
                                             for r in _infos(dossier).get("adresses_refusees") or []}


def appliquer(dossier: Path, resultat: dict) -> None:
    """Met l'adresse trouvée dans le champ « À » de mail.txt et note d'où elle vient dans infos.yaml."""
    from app.validation import _infos

    if resultat.get("email"):
        mail = fichier(dossier, "mail.txt")
        texte = lire_texte(mail)
        ecrire_texte(mail, re.sub(r"^À : .*$", f"À : {resultat['email']}", texte, count=1, flags=re.M))
    infos = _infos(dossier) | {"adresse_cherchee_le": datetime.now().isoformat(timespec="seconds"),
                               "adresse_trouvee": {k: v for k, v in resultat.items() if v}}
    ecrire_texte(fichier(dossier, "infos.yaml"), yaml.safe_dump(infos, allow_unicode=True, sort_keys=False))


def cherchees_aujourd_hui() -> int:
    with Memoire() as m:
        return int(m.compte_du_jour("adresses_cherchees"))


def completer(lancer=None, attendre: bool = True) -> dict:
    """Cherche les adresses manquantes (dans la limite du jour). Mode automatique seulement."""
    reste = charger_reglages().max_adresses_par_jour - cherchees_aujourd_hui()
    dossiers = sans_adresse()[:max(reste, 0)]
    if not dossiers or not _verrou.acquire(blocking=False):
        return progres()
    _progres.update(en_cours=True, total=len(dossiers), trouvees=[], non_trouvees=[], fin=None)

    def travail():
        try:
            for dossier in dossiers:
                try:
                    resultat = trouver(_entreprise(dossier), lancer)
                    if deja_refusee(dossier, resultat.get("email") or ""):
                        resultat = {"email": None, "raison": f"{resultat['email']} déjà refusée pour cette candidature"}
                except ErreurIA as e:  # limite d'usage, Claude absent... : on s'arrête proprement
                    _progres["non_trouvees"].append(f"{dossier.name} : {e}")
                    break
                with Memoire() as m:
                    m.noter("adresses_cherchees", 1)
                appliquer(dossier, resultat)
                cle = "trouvees" if resultat.get("email") else "non_trouvees"
                _progres[cle].append(f"{_entreprise(dossier)['nom']} : {resultat.get('email') or resultat['raison']}")
        finally:
            _progres.update(en_cours=False, fin=datetime.now().isoformat(timespec="seconds"))
            _verrou.release()

    if attendre:
        travail()
    else:
        threading.Thread(target=travail, daemon=True).start()
    return progres()


def progres() -> dict:
    return {k: (list(v) if isinstance(v, list) else v) for k, v in _progres.items()}


# --- Mode copier-coller ----------------------------------------------------------------------------

def consigne_copier_coller() -> str:
    lignes = [f'- "{d.name}" : {e["nom"]}, {e.get("adresse") or "adresse non précisée"}'
              for d in sans_adresse() for e in [_entreprise(d)]]
    return ("Pour chaque entreprise ci-dessous, trouve sur le web l'adresse e-mail publiée par l'entreprise elle-même "
            "(contact, recrutement), sur son propre site : pas d'annuaire d'entreprises ni de communiqué de presse. "
            "N'invente rien, pas de prenom.nom@ deviné : l'adresse doit être écrite sur la page, sur le même domaine. "
            "Écris le résultat dans code/donnees/adresses.json au format "
            '{"<dossier>": {"email": "...", "url": "page où elle est écrite"}} (null si rien).\n' + "\n".join(lignes))


def importer() -> dict:
    """Relit adresses.json écrit par l'IA : chaque adresse est vérifiée sur sa page avant d'être gardée."""
    if not FICHIER_MANUEL.exists():
        raise ValueError(f"Fichier {FICHIER_MANUEL.name} introuvable : donne d'abord la consigne à ton IA.")
    donnees = json.loads(FICHIER_MANUEL.read_text(encoding="utf-8"))
    bilan = {"trouvees": [], "refusees": []}
    for dossier in sans_adresse():
        propose = donnees.get(dossier.name) or {}
        email, page = str(propose.get("email") or "").lower(), str(propose.get("url") or "")
        if not email:
            continue
        ok = (not _personnelle(email) and not deja_refusee(dossier, email) and meme_domaine(email, page)
              and verifier(email, page, _entreprise(dossier)))
        appliquer(dossier, {"email": email, "page": page, "methode": "copier-coller (vérifiée)"} if ok else
                  {"email": None, "raison": f"{email} introuvable sur la page citée : refusée"})
        bilan["trouvees" if ok else "refusees"].append(f"{dossier.name} : {email}")
    return bilan
