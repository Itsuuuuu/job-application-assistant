"""Charte graphique de l'entreprise visée : ses vraies couleurs, prises sur son site officiel, appliquées au CV et à la lettre.

Code seul, 0 token. Le site est lu comme une page publique ordinaire (page d'accueil et quelques feuilles de style),
jamais LinkedIn ni Indeed. Ordre de confiance : les couleurs que tu choisis, puis celles du site, puis la couleur
que l'IA connaît avec certitude, puis celles du modèle. La palette respecte les contrastes de lisibilité (WCAG).
"""

import colorsys
import json
import re
import time
from collections import Counter
from urllib.parse import quote, urljoin, urlparse

import requests

COULEURS_MODELE = {"bandeau": "#2C3137", "accent": "#C4CBD3", "frise": "#9AA3AD", "fond_gauche": "#F1F2F4"}
ENTETES = {"User-Agent": "Mozilla/5.0 (assistant de candidature local ; lecture des couleurs du site)"}
MAX_FEUILLES = 4  # feuilles de style lues au plus
MAX_OCTETS = 800_000
# Sites d'annonces : leurs couleurs ne sont pas celles de l'entreprise
ANNONCES = ("indeed.", "linkedin.", "welcometothejungle.", "hellowork.", "apec.", "francetravail.", "pole-emploi.",
            "labonnealternance.", "jobteaser.", "greenhouse.io", "lever.co", "ashbyhq.", "recruitee.", "personio.",
            "adzuna.", "himalayas.", "remotive.", "smartrecruiters.", "workday", "teamtailor.", "meteojob.",
            "cadremploi.", "choisirleservicepublic.", "monster.", "glassdoor.", "jobs.", "data.gouv.", "gouv.fr/etablissement",
            # outils de recrutement utilisés par les entreprises pour recevoir les candidatures
            "taleez.", "flatchr.", "recruitmentplatform.", "digitalrecruiters.", "talentsoft.", "workable.", "jobaffinity.",
            "softy.pro", "beetween.", "breezy.", "pinpointhq.")


# --- Couleurs et contraste ------------------------------------------------------------------------

def _rvb(hexa: str) -> tuple[float, float, float]:
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hexa(rvb) -> str:
    return "#" + "".join(f"{round(max(0, min(1, c)) * 255):02X}" for c in rvb)


def luminance(hexa: str) -> float:
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in _rvb(hexa)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contraste(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _vive(h: float, s: float, fond: str, l_depart: float = 0.58) -> str:
    """Une couleur de teinte h, vive et lisible sur `fond` (contraste ≥ 3)."""
    s = max(s, 0.7) if s >= 0.1 else s  # une marque noire ou grise (Apple) garde un accent gris, pas une teinte inventée
    l, couleur = l_depart, _hexa(colorsys.hls_to_rgb(h, l_depart, s))
    while contraste(couleur, fond) < 3 and l < 0.96:
        l += 0.03
        couleur = _hexa(colorsys.hls_to_rgb(h, l, s))
    return couleur


def palette(primaire: str | None, secondaire: str | None = None) -> dict:
    """Les 4 variables du gabarit. Primaire : le bandeau, dans la vraie couleur de la marque (assombrie seulement si le
    texte blanc n'y serait pas lisible, contraste ≥ 4,5), et le fond teinté. Secondaire : la couleur vive du nom ; sans
    elle, une version claire de la primaire. Couleur trop pâle pour un bandeau (jaune) : elle devient l'accent."""
    if not primaire:
        return dict(COULEURS_MODELE)
    if contraste(primaire, "#FFFFFF") < 2.5:
        foncee = secondaire if secondaire and contraste(secondaire, "#FFFFFF") >= 4.5 else COULEURS_MODELE["bandeau"]
        primaire, secondaire = foncee, primaire
    h, l, s = colorsys.rgb_to_hls(*_rvb(primaire))
    bandeau = primaire.upper()
    while contraste(bandeau, "#FFFFFF") < 4.5:
        l -= 0.02
        bandeau = _hexa(colorsys.hls_to_rgb(h, l, s))
    if secondaire:
        h2, l2, s2 = colorsys.rgb_to_hls(*_rvb(secondaire))
        accent = _vive(h2, s2, bandeau, l_depart=min(max(l2, 0.45), 0.7))
    else:
        h2, s2 = h, s
        accent = _vive(h, s, bandeau)
    h3, l3, s3 = colorsys.rgb_to_hls(*_rvb(accent))
    frise = accent  # traits de section, sur fond blanc : même teinte, assez foncée pour être vue
    while contraste(frise, "#FFFFFF") < 2.4:
        l3 -= 0.03
        frise = _hexa(colorsys.hls_to_rgb(h3, l3, s3))
    fond = _hexa(tuple(0.07 * c + 0.93 for c in _rvb(bandeau)))  # bandeau mélangé à 7 % dans du blanc
    return {"bandeau": bandeau, "accent": accent, "frise": frise, "fond_gauche": fond}


# --- Couleurs lues sur le site officiel -----------------------------------------------------------------

HEXA = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
RGB = re.compile(r"rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})")
NOMMEES = re.compile(r"--[\w-]*(?:primary|brand|main|accent|secondary|theme|couleur|color-1)[\w-]*\s*:\s*([^;}{]+)", re.I)
META = re.compile(r"<meta[^>]+(?:name|property)=[\"'](?:theme-color|msapplication-TileColor)[\"'][^>]*>", re.I)


def _normaliser(valeur: str) -> str | None:
    if m := HEXA.search(valeur):
        h = m.group(1)
        return "#" + (h if len(h) == 6 else "".join(c * 2 for c in h)).upper()
    if m := RGB.search(valeur):
        return _hexa(tuple(min(int(x), 255) / 255 for x in m.groups()))
    return None


# Couleurs par défaut des cadriciels web (Bootstrap 3 à 5, Tailwind, WordPress) : alertes, liens… pas la marque.
PAR_DEFAUT = {"#B94A48", "#D9534F", "#5CB85C", "#F0AD4E", "#5BC0DE", "#337AB7", "#428BCA", "#3C763D", "#8A6D3B",
              "#31708F", "#A94442", "#007BFF", "#DC3545", "#28A745", "#FFC107", "#17A2B8", "#0D6EFD", "#198754",
              "#0DCAF0", "#6610F2", "#6F42C1", "#D63384", "#FD7E14", "#20C997", "#0073AA", "#00A0D2", "#46B450",
              "#DC3232", "#FFB900", "#2271B1", "#3B82F6", "#EF4444", "#10B981", "#F59E0B", "#6366F1", "#0000EE", "#551A8B"}


def _marquee(hexa: str, logo: bool = False) -> bool:
    """Une vraie couleur de marque : ni blanc, ni noir, ni gris, ni (sur un site) couleur par défaut d'un cadriciel."""
    if not logo and hexa.upper() in PAR_DEFAUT:
        return False
    h, l, s = colorsys.rgb_to_hls(*_rvb(hexa))
    return s >= 0.28 and 0.1 <= l <= 0.88


def _ecart_teinte(a: str, b: str) -> float:
    ha, hb = colorsys.rgb_to_hls(*_rvb(a))[0], colorsys.rgb_to_hls(*_rvb(b))[0]
    return min(abs(ha - hb), 1 - abs(ha - hb)) * 360


def choisir(scores: Counter, logo: bool = False) -> tuple[str | None, str | None]:
    """Couleur la plus présente, puis la suivante d'une autre teinte (≥ 25°). Les nuances proches sont regroupées."""
    groupes: list[list] = []  # [représentant, score]
    for couleur, n in scores.most_common():
        if not _marquee(couleur, logo):
            continue
        proche = next((g for g in groupes if sum(abs(x - y) for x, y in zip(_rvb(g[0]), _rvb(couleur))) < 0.25), None)
        if proche:
            proche[1] += n
        else:
            groupes.append([couleur, n])
    groupes.sort(key=lambda g: -g[1])
    if not groupes:
        return None, None
    primaire = groupes[0][0]
    secondaire = next((g[0] for g in groupes[1:] if _ecart_teinte(g[0], primaire) >= 25), None)
    return primaire, secondaire


def _lire(url: str, get) -> str:
    reponse = get(url, timeout=15, headers=ENTETES)
    if not reponse.ok:
        raise requests.RequestException(f"{url} répond {reponse.status_code}")
    return reponse.text[:MAX_OCTETS]


def couleurs_du_site(url: str, get=requests.get) -> tuple[str | None, str | None]:
    """(primaire, secondaire) lues sur le site, ou (None, None) si rien de net. Lève requests.RequestException si injoignable."""
    html = _lire(url, get)
    scores: Counter = Counter()
    for balise in META.findall(html):  # couleur que le site déclare lui-même
        if (c := _normaliser(balise)) and _marquee(c):
            scores[c] += 60
    if m := re.search(r"<link[^>]+rel=[\"']manifest[\"'][^>]*href=[\"']([^\"']+)", html, re.I):
        try:
            manifeste = json.loads(_lire(urljoin(url, m.group(1)), get))
            if (c := _normaliser(str(manifeste.get("theme_color", "")))) and _marquee(c):
                scores[c] += 40
        except (requests.RequestException, ValueError, AttributeError):
            pass
    css = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I))
    css += " ".join(re.findall(r"(?:fill|stroke|style)=[\"']([^\"']+)", html))  # logo en SVG, styles en ligne
    feuilles = re.findall(r"<link[^>]+rel=[\"']stylesheet[\"'][^>]*href=[\"']([^\"']+)", html, re.I)
    feuilles += re.findall(r"<link[^>]+href=[\"']([^\"']+\.css[^\"']*)[\"'][^>]*rel=[\"']stylesheet", html, re.I)
    for href in list(dict.fromkeys(feuilles))[:MAX_FEUILLES]:
        try:
            css += " " + _lire(urljoin(url, href), get)
        except requests.RequestException:
            continue
    for valeur in NOMMEES.findall(css):  # --primary-color, --brand… : le plus explicite
        if (c := _normaliser(valeur)) and _marquee(c):
            scores[c] += 15
    for valeur in HEXA.findall(css) + [f"rgb({','.join(m)})" for m in RGB.findall(css)]:
        if (c := _normaliser(valeur if valeur.startswith("rgb") else "#" + valeur)) and _marquee(c):
            scores[c] += 1
    return choisir(scores)


def lire_couleurs(url: str) -> tuple[str | None, str | None]:
    """Comme couleurs_du_site, sans jamais lever d'erreur : les couleurs sont un plus, pas une condition."""
    try:
        return couleurs_du_site(url)
    except (requests.RequestException, ValueError):
        return None, None


# --- Couleurs du logo officiel (Wikidata et Wikimedia Commons : API libres, sans clé, 0 token) ------------

WIKIDATA = "https://www.wikidata.org/w/api.php"
LOGOS = "https://commons.wikimedia.org/wiki/Special:FilePath/"
MARQUE_NOIRE = "#1D1D1F"  # logo noir (Apple) : anthracite, plus doux que le noir pur à l'impression


def _wikidata(get, **params) -> dict:
    """Une question à Wikidata. S'il demande d'attendre (429, 20 s au plus) ou répond à vide (ça arrive), on redemande
    une seule fois."""
    for essai in range(2):
        reponse = get(WIKIDATA, params=params | {"format": "json"}, timeout=15, headers=ENTETES)
        attente = reponse.status_code == 429
        donnees = {} if attente else reponse.json()
        if essai or donnees.get("search") or donnees.get("entities"):
            return donnees
        time.sleep(min(int(reponse.headers.get("Retry-After") or 5) + 1, 20) if attente else 2)
    return {}


def _valeurs(entite: dict, propriete: str) -> list:
    return [c["mainsnak"]["datavalue"]["value"] for c in (entite.get("claims") or {}).get(propriete, [])
            if c.get("mainsnak", {}).get("datavalue") and c.get("rank") != "deprecated"]


def _logo_officiel(entreprise: str, siren: str, get) -> str | None:
    """Le fichier du logo (SVG) de l'entreprise. Même SIREN, ou exactement le même nom ET une organisation
    (site officiel ou SIREN renseigné) : jamais un à-peu-près (« Safran » n'est pas l'épice)."""
    from app.offres import nom_entreprise

    nom = nom_entreprise(entreprise)
    trouvees = _wikidata(get, action="wbsearchentities", search=entreprise, language="fr", limit=6).get("search") or []
    if not nom or not trouvees:
        return None
    ids = [x["id"] for x in trouvees]
    entites = _wikidata(get, action="wbgetentities", ids="|".join(ids), props="claims|labels|aliases",
                        languages="fr|en")["entities"]
    for id_ in ids:
        e = entites.get(id_) or {}
        sirens = _valeurs(e, "P1616")
        noms = [x["value"] for x in (e.get("labels") or {}).values()]
        noms += [a["value"] for liste in (e.get("aliases") or {}).values() for a in liste]
        meme = siren in sirens if siren and sirens else nom in {nom_entreprise(n) for n in noms}
        logo = next((n for n in _valeurs(e, "P154") if n.lower().endswith(".svg")), None)
        if meme and logo and (sirens or _valeurs(e, "P856")):
            return logo
    return None


def couleurs_du_logo(entreprise: str, siren: str = "", get=requests.get) -> tuple[str | None, str | None]:
    """(primaire, secondaire) du logo officiel, ou (None, None). Ne lève jamais d'erreur. Seul le nom de l'entreprise
    part sur Internet."""
    try:
        logo = _logo_officiel(entreprise, re.sub(r"\D", "", siren or "")[:9], get)
        svg = _lire(LOGOS + quote(logo.replace(" ", "_")), get) if logo else ""
    except (requests.RequestException, ValueError, KeyError, AttributeError, TypeError):
        return None, None
    if "<svg" not in svg:
        return None, None
    scores = Counter(c for v in HEXA.findall(svg) if (c := _normaliser("#" + v)))
    scores.update(c for m in RGB.findall(svg) if (c := _normaliser(f"rgb({','.join(m)})")))
    primaire, secondaire = choisir(scores, logo=True)
    nommee = re.search(r"(?:fill|stroke)\s*[:=]\s*[\"']?\s*(?!none|black|white|currentcolor|inherit|url|transparent|#|rgb)[a-z]{3,}",
                       svg, re.I)
    if primaire or nommee:  # une couleur écrite en toutes lettres (« fill="red" ») n'est pas devinée
        return primaire, secondaire
    return MARQUE_NOIRE, None  # aucune couleur : logo noir


# --- Le site officiel d'une offre -------------------------------------------------------------------

def site_dans_le_texte(texte: str) -> str | None:
    """Premier lien du texte qui n'est pas un site d'annonces : sans doute le site de l'entreprise (racine)."""
    for lien in re.findall(r"https?://[^\s<>\"')\]]+", texte or ""):
        hote = urlparse(lien).netloc.lower()
        if hote and not any(a in hote + urlparse(lien).path for a in ANNONCES):
            return f"{urlparse(lien).scheme}://{hote}/"
    return None


def est_site_valide(url: str) -> bool:
    p = urlparse(url or "")
    return p.scheme in ("http", "https") and "." in p.netloc and not any(a in p.netloc for a in ANNONCES)


# --- Les couleurs d'un dossier ------------------------------------------------------------------------

def couleurs_du_dossier(infos: dict, couleur_ia: str | None = None) -> tuple[dict, dict]:
    """(palette pour le gabarit, résumé pour l'interface : primaire, secondaire, source)."""
    choisies = infos.get("couleurs") or {}
    if choisies.get("primaire"):
        return palette(choisies["primaire"], choisies.get("secondaire")), choisies
    if couleur_ia:
        return palette(couleur_ia), {"primaire": couleur_ia, "secondaire": None, "source": "connue de l'IA"}
    return palette(None), {"primaire": None, "secondaire": None, "source": "couleurs du modèle"}
