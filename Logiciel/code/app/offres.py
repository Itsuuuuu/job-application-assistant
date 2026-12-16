"""Niveau 0 de l'entonnoir : format commun, nettoyage et pré-filtre. Tout en code, 0 token."""

import hashlib
import html
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date

LONGUEUR_JUGEMENT = 600  # caractères de description envoyés à Claude au niveau 1


def lien_web(lien: str | None) -> str:
    """Le lien s'il est une adresse web (http, https), sinon "" : un « javascript: » venu d'une source serait exécuté
    dans l'assistant au clic (l'interface l'affiche dans « Voir l'offre », « Site web »…)."""
    lien = (lien or "").strip()
    return lien if re.match(r"https?://", lien, re.I) else ""


@dataclass
class Offre:
    """Une offre au format commun, quelle que soit sa source."""

    id: str  # "<source>:<identifiant chez la source>"
    source: str
    titre: str
    entreprise: str
    ville: str
    contrat: str  # alternance / stage / cdi
    url: str
    description: str  # nettoyée, complète (pour le niveau 2)
    lat: float | None = None
    lon: float | None = None
    date_publication: date | None = None
    debut: str = ""
    ouverte: bool = True
    distance_km: float | None = None
    ecart: str = ""  # raison d'écarter déjà connue de la source (ex. lieu hors de France) : appliquée au pré-filtre

    def __post_init__(self):
        self.url = lien_web(self.url)

    @property
    def description_courte(self) -> str:
        return tronquer(self.description)

    @property
    def cle_doublon(self) -> str:
        """Même entreprise, même intitulé, même contrat = même offre, quel que soit le site qui la publie.

        Vide si l'entreprise est inconnue (on ne fusionne pas deux offres anonymes).
        """
        entreprise = nom_entreprise(self.entreprise)
        if not entreprise or entreprise in ("entreprise non precisee", "entreprise a identifier", "a identifier"):
            return ""
        return f"{entreprise}|{intitule(self.titre)}|{self.contrat}"

    @property
    def empreinte(self) -> str:
        """Même texte = même offre, même publiée sous un autre identifiant."""
        texte = "|".join(normaliser(x) for x in (self.titre, self.entreprise, self.description_courte))
        return hashlib.sha256(texte.encode()).hexdigest()


@dataclass
class Entreprise:
    """Entreprise susceptible de recruter, sans offre publiée : catégorie « candidatures spontanées ».

    Elle ne passe pas par le jugement de Claude (rien à juger) : elle va directement au tri.
    """

    id: str  # "siret:<SIRET>" : la même entreprise est reconnue d'une recherche à l'autre
    source: str
    nom: str
    adresse: str
    url: str  # sa page sur la source
    activite: str = ""  # ex. « Programmation informatique (62.01Z) »
    taille: str = ""
    site: str = ""
    lat: float | None = None
    lon: float | None = None
    distance_km: float | None = None
    # Candidature spontanée préparée à l'avance (app/import_spontanees.py)
    argumentaire: str = ""   # matière pré-écrite : pourquoi cette entreprise, pôle visé, accroche
    poste_vise: str = ""
    canal: str = ""          # formulaire spontané, page étudiants…
    priorite: int | None = None  # 1 (d'abord) à 3 (en réserve)

    def __post_init__(self):
        self.url, self.site = lien_web(self.url), lien_web(self.site)

    @property
    def effectif_max(self) -> int | None:
        """Haut de la tranche d'effectif : « 50-99 » -> 99, « 1 900 salariés » -> 1900, « 0-0 » -> 0, vide -> None."""
        nombres = [int(re.sub(r"\D", "", n)) for n in re.findall(r"\d[\d   ]*", self.taille)]
        return max(nombres) if nombres else None


def nettoyer(texte: str) -> str:
    """Retire le HTML, décode les entités (&amp; …) et normalise les espaces."""
    texte = re.sub(r"<(br|/p|/li|/div)\s*/?>", " ", texte or "", flags=re.I)
    texte = re.sub(r"<[^>]+>", " ", texte)
    return re.sub(r"\s+", " ", html.unescape(texte)).strip()


def tronquer(texte: str, longueur: int = LONGUEUR_JUGEMENT) -> str:
    if len(texte) <= longueur:
        return texte
    coupe = texte[:longueur].rsplit(" ", 1)[0]
    return coupe.rstrip(" ,;:.") + "…"


def normaliser(texte: str) -> str:
    """Pour comparer : minuscules, sans accents ni ponctuation."""
    ascii_ = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", ascii_))


FORMES_JURIDIQUES = re.compile(r"\b(sas|sasu|sarl|sa|eurl|sci|snc|scop|sca|selarl|groupe|group|inc|ltd|gmbh|holding)\b")
SEXE = re.compile(r"\b(h f|f h|hf|fh|h f x|f h x|h f n|m f|f m|m w d)\b")
SENIOR = re.compile(r"\b(senior|sr|lead|principal|staff|head of|directeur|directrice|director|chief|vp|cto|cio)\b")


# --- Deux règles de l'utilisateur, appliquées par le code (0 token) -------------------------------------------

# Résidence exigée : une offre qui demande de vivre (ou d'avoir le droit de travailler) dans un autre pays est écartée.
EXIGENCE_LIEU = re.compile(
    r"\b(?:reside|residing|resident (?:of|in)|residents? of|based (?:in|out of)|located (?:in|within)|living in|live in|"
    r"eligible to work in|authori[sz]ed to work in|right to work in|work (?:permit|authori[sz]ation) (?:in|for)|"
    r"(?:open|available|restricted) (?:only )?to (?:candidates|applicants|residents)(?: (?:in|from|of))?|"
    r"candidates? (?:from|in|based in|located in)|"
    r"resid(?:ant|er|ence) (?:en|au|aux|a|dans)|domicilie (?:en|au|aux)|autorisation de travail (?:en|au|aux|pour)|"
    r"pays de residence)\b((?: \w+){1,6})")
LIEUX_OK = re.compile(r"\b(?:france|french|francais|europe|european|europeenne|eu|eea|emea|ue|worldwide|anywhere|monde)\b")
PAYS_ETRANGERS = re.compile(r"\b(?:united states|usa|u s|us|america|north america|canada|united kingdom|uk|england|great britain|"
                            r"ireland|germany|spain|portugal|italy|netherlands|belgium|switzerland|luxembourg|poland|romania|"
                            r"india|brazil|mexico|argentina|colombia|latam|latin america|philippines|australia|new zealand|"
                            r"singapore|japan|china|israel|south africa|nigeria|kenya|uae|dubai|morocco|tunisia|apac|asia|"
                            r"africa|americas|etats unis|amerique|royaume uni|angleterre|irlande|allemagne|espagne|italie|"
                            r"pays bas|belgique|suisse|pologne|roumanie|inde|bresil|mexique|australie|japon|chine|maroc|"
                            r"tunisie|algerie|quebec)\b")


def residence_hors_france(texte: str) -> str:
    """Le pays exigé hors de France (« you must reside in the United States »), ou "" (France, Europe ou rien de tel)."""
    for m in EXIGENCE_LIEU.finditer(normaliser(texte)):
        suite = m.group(1)
        if (pays := PAYS_ETRANGERS.search(suite)) and not LIEUX_OK.search(suite):
            return pays.group(0)
    return ""


# Stage de fin d'études en pré-embauche : l'entreprise vise un CDI à la sortie, pas un étudiant qui poursuit son cursus.
PRE_EMBAUCHE = re.compile(r"\b(?:pre embauche|pre recrutement|en vue d une embauche|perspective d embauche|embauche a l issue|"
                          r"cdi a l issue|debouch\w* sur (?:un|une) (?:cdi|embauche)|with a view to hiring|pre hire|"
                          r"leading to a permanent)\b")
FIN_D_ETUDES = re.compile(r"\b(?:fin d etudes|end of studies|final year|graduation internship)\b")
PALIERS = (14, 10)  # catégories des « Offres trouvées » : vraiment pertinentes, pertinentes, peu pertinentes


def stage_pre_embauche(texte: str) -> bool:
    t = normaliser(texte)
    return bool(FIN_D_ETUDES.search(t) and PRE_EMBAUCHE.search(t))


def palier_du_dessous(score: float) -> float:
    """La note juste sous la catégorie de l'offre (16 -> 13,5 ; 12 -> 9,5) ; déjà en bas : inchangée."""
    for palier in PALIERS:
        if score >= palier:
            return palier - 0.5
    return score


def nom_entreprise(nom: str) -> str:
    """« JP Énergie Environnement SAS » et « jp energie environnement » -> la même chose."""
    return " ".join(FORMES_JURIDIQUES.sub(" ", normaliser(nom)).split())


def intitule(titre: str) -> str:
    """« Administrateur·rice Systèmes et Réseaux H/F (H/F) » -> « administrateur rice systemes et reseaux »."""
    return " ".join(SEXE.sub(" ", normaliser(titre)).split())


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def prefiltrer(offres: list[Offre], types_contrat: list[str], centre: tuple[float, float], rayon_km: int,
               age_max_jours: int, mots_cles: str = "", aujourd_hui: date | None = None
               ) -> tuple[list[Offre], list[tuple[Offre, str]]]:
    """Sépare les offres gardées des offres écartées, chacune avec sa raison en une ligne."""
    aujourd_hui = aujourd_hui or date.today()
    mots = [normaliser(m) for m in mots_cles.split(",") if normaliser(m)]
    gardees, ecartees, vues = [], [], set()
    for o in offres:
        if o.lat is not None and o.lon is not None:
            o.distance_km = round(distance_km(*centre, o.lat, o.lon), 1)
        texte = normaliser(f"{o.titre} {o.description}")
        cle = o.cle_doublon or o.id
        if o.ecart:
            raison = o.ecart
        elif o.contrat and o.contrat not in types_contrat:  # contrat vide (alerte mail sans précision) : Claude en juge
            raison = f"contrat {o.contrat} non recherché"
        elif not o.ouverte:
            raison = "offre fermée"
        elif SENIOR.search(normaliser(o.titre)):
            raison = "poste senior ou de direction"
        elif o.distance_km is not None and o.distance_km > rayon_km:
            raison = f"hors rayon ({o.distance_km} km)"
        elif o.date_publication and (aujourd_hui - o.date_publication).days > age_max_jours:
            raison = f"trop ancienne ({o.date_publication.isoformat()})"
        elif mots and not any(re.search(rf"\b{re.escape(m)}\b", texte) for m in mots):
            raison = "aucun mot-clé trouvé"
        elif cle in vues:
            raison = "doublon (même offre publiée sur un autre site)"
        else:
            vues.add(cle)
            gardees.append(o)
            continue
        ecartees.append((o, raison))
    return gardees, ecartees
