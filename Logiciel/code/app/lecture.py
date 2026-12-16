"""Lire une offre ajoutée à la main : un lien ou un fichier (PDF, doc, docx, odt, rtf, txt, md, html).

Règle n°4 : pas de LinkedIn ni d'Indeed. Pour ces sites, il faut copier le texte de l'offre
dans un fichier, ou l'enregistrer en PDF.
"""

import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from html import unescape
from pathlib import Path
from urllib.parse import urlparse

import requests
from pypdf import PdfReader

from app.offres import nettoyer

INTERDITS = ("linkedin.", "indeed.")
EXTENSIONS = {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".html", ".htm"}


class ErreurLecture(Exception):
    """Message lisible, affiché tel quel par l'interface."""


def _objets(donnees):
    """Tous les objets d'un bloc JSON-LD (liste, « @graph », objets imbriqués)."""
    if isinstance(donnees, list):
        for x in donnees:
            yield from _objets(x)
    elif isinstance(donnees, dict):
        yield donnees
        yield from _objets(donnees.get("@graph"))


def offre_structuree(html: str) -> dict:
    """L'intitulé et l'employeur tels que le site les déclare aux moteurs de recherche (bloc JSON-LD « JobPosting »,
    norme schema.org, présent sur la plupart des pages d'offres pour Google). {} si la page n'en a pas."""
    for bloc in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html, flags=re.I | re.S):
        try:
            donnees = json.loads(bloc.strip())
        except ValueError:
            continue
        for objet in _objets(donnees):
            types = objet.get("@type")
            if "JobPosting" not in (types if isinstance(types, list) else [types]):
                continue
            employeur = objet.get("hiringOrganization")
            employeur = employeur.get("name") if isinstance(employeur, dict) else employeur
            return {k: nettoyer(v)[:80] for k, v in (("poste", objet.get("title")), ("entreprise", employeur))
                    if isinstance(v, str) and nettoyer(v)}
    return {}


def _texte_html(html: str) -> tuple[str, str]:
    """(titre de la page, texte sans balises, sans scripts ni styles). L'intitulé et l'employeur déclarés par la page
    (JSON-LD) sont mis en tête du texte : « Poste : … », « Entreprise : … »."""
    titre = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.I | re.S)
    corps = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    structuree = offre_structuree(html)
    entete = "".join(f"{etiquette} : {structuree[k]}\n" for k, etiquette in (("poste", "Poste"), ("entreprise", "Entreprise"))
                     if k in structuree)
    return (nettoyer(unescape(titre.group(1))) if titre else ""), entete + nettoyer(corps)


ETIQUETTES_ENTREPRISE = r"entreprise|soci[ée]t[ée]|employeur|recruteur|nom de l'entreprise"
ETIQUETTES_POSTE = r"poste|intitul[ée](?: du poste)?|titre du poste|m[ée]tier"


def _etiquette(texte: str, etiquettes: str) -> str:
    """La valeur d'une ligne « Étiquette : valeur » (dans le haut de l'offre)."""
    m = re.search(rf"^[ \t•*-]*(?:{etiquettes})[ \t]*[:：][ \t]*(\S[^\n]{{0,78}}?)[ \t.;,]*$", texte[:4000], flags=re.I | re.M)
    return m.group(1).strip() if m else ""


def identifier(titre: str, texte: str) -> tuple[str, str]:
    """(entreprise, poste) d'une offre ajoutée à la main, par le code seul (0 token). Seulement ce qui est écrit :
    lignes « Entreprise : … » / « Poste : … » (ou le JSON-LD de la page), puis « … chez <Entreprise> » dans le titre.
    Ce qui n'est pas trouvé vaut "" : l'IA le cherchera en rédigeant (rien n'est deviné)."""
    entreprise = _etiquette(texte, ETIQUETTES_ENTREPRISE)
    poste = _etiquette(texte, ETIQUETTES_POSTE)
    chez = re.search(r"^(.+?)\s+chez\s+([^|–—-]{2,60}?)\s*(?:[|–—-].*)?$", titre or "", flags=re.I)
    if chez:
        poste = poste or chez.group(1).strip()
        entreprise = entreprise or chez.group(2).strip()
    return entreprise, poste


def _texte_pdf(chemin: Path) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(chemin).pages).strip()


def _texte_bureautique(chemin: Path, extension: str) -> str:
    """docx, odt (archives XML) et rtf sans outil extérieur ; l'ancien .doc demande macOS ou un export."""
    if extension in (".docx", ".odt"):
        interne = "word/document.xml" if extension == ".docx" else "content.xml"
        with zipfile.ZipFile(chemin) as archive:
            xml = archive.read(interne).decode("utf-8", errors="replace")
        xml = re.sub(r"</(w:p|text:p|text:h)>", "\n", xml)
        return unescape(re.sub(r"<[^>]+>", "", xml))
    if extension == ".rtf":
        brut = chemin.read_text(encoding="latin-1", errors="replace")
        brut = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252"), brut)
        brut = re.sub(r"\\par[d]?", "\n", brut)
        return re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", brut)
    raise ErreurLecture("Ce format (.doc) ne se lit que sur Mac : enregistre l'offre en PDF ou en .docx.")


def lire_fichier(chemin: Path, nom: str) -> tuple[str, str]:
    """(titre suggéré, texte) d'un fichier envoyé par l'interface."""
    extension = Path(nom).suffix.lower()
    if extension not in EXTENSIONS:
        raise ErreurLecture(f"Format non pris en charge : {extension or 'inconnu'} (PDF, doc, docx, odt, rtf, txt, md, html).")
    if extension == ".pdf":
        texte, titre = _texte_pdf(chemin), ""
    elif extension in (".txt", ".md"):
        texte, titre = chemin.read_text(encoding="utf-8", errors="replace"), ""
    elif extension in (".html", ".htm"):
        titre, texte = _texte_html(chemin.read_text(encoding="utf-8", errors="replace"))
    elif shutil.which("textutil"):  # doc, docx, odt, rtf : textutil est fourni avec macOS
        resultat = subprocess.run(["textutil", "-convert", "txt", "-stdout", str(chemin)],
                                  capture_output=True, text=True, timeout=60)
        if resultat.returncode != 0:
            raise ErreurLecture(f"Impossible de lire ce fichier {extension} : {resultat.stderr.strip()[:200]}")
        texte, titre = resultat.stdout, ""
    else:  # autres systèmes : lecture directe des formats ouverts
        texte, titre = _texte_bureautique(chemin, extension), ""
    if len(texte.strip()) < 50:
        raise ErreurLecture("Le fichier ne contient presque pas de texte (PDF scanné ?). Copie le texte dans un .txt.")
    return titre or Path(nom).stem.replace("_", " ").replace("-", " "), texte.strip()


def lire_lien(lien: str) -> tuple[str, str]:
    """(titre de la page, texte) d'une offre en ligne : une seule page, celle que tu donnes."""
    hote = urlparse(lien).netloc.lower()
    if not hote:
        raise ErreurLecture("Lien invalide : il doit commencer par https://")
    if any(i in hote for i in INTERDITS):
        raise ErreurLecture("LinkedIn et Indeed ne sont pas lus automatiquement : enregistre l'offre en PDF "
                            "ou copie son texte dans un fichier, puis ajoute ce fichier.")
    try:
        reponse = requests.get(lien, timeout=30, headers={"User-Agent": "Mozilla/5.0 (assistant de candidature local)"})
    except requests.RequestException as e:
        raise ErreurLecture(f"Page injoignable : {e}") from e
    if not reponse.ok:
        raise ErreurLecture(f"La page répond {reponse.status_code} : ajoute plutôt l'offre en fichier.")
    if "pdf" in reponse.headers.get("content-type", ""):
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(reponse.content)
            f.flush()
            return lire_fichier(Path(f.name), "offre.pdf")
    titre, texte = _texte_html(reponse.text)
    if len(texte) < 200:
        raise ErreurLecture("La page ne contient presque pas de texte (site qui demande JavaScript ou une connexion) : "
                            "enregistre l'offre en PDF et ajoute le fichier.")
    return titre, texte
