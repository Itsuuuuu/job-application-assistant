"""Alertes emploi reçues par mail : Indeed, LinkedIn, Welcome to the Jungle, HelloWork, APEC, Safran…

Ces sites n'ont pas d'API pour un candidat (et le scraping est exclu, règle n°4). Mais quand tu crées une alerte emploi
chez eux, ils t'envoient les nouvelles offres par mail : ces mails t'appartiennent. L'assistant les lit dans ta boîte,
EN LECTURE SEULE (rien n'est marqué comme lu, déplacé ni supprimé), et en extrait les offres par le code (0 token).
Les offres passent ensuite par le même entonnoir que les autres : doublons, pré-filtre, jugement en lot.

Réglage : fenêtre « Ma boîte mail », case « Lire mes alertes emploi » (même adresse et même mot de passe d'application,
rangé dans le trousseau). Seuls les mails des sites d'emploi connus (et des expéditeurs que tu ajoutes) sont ouverts.
"""

import email
import hashlib
import imaplib
import re
from datetime import date, timedelta
from email import policy
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

from app.offres import Offre, nettoyer
from app.sources.commun import ErreurSource, contrat_du_texte

NOM = "alertes_mail"
LIBELLE = "Alertes emploi par mail"
DESCRIPTION = ("Les offres de tes alertes Indeed, LinkedIn, Welcome to the Jungle, HelloWork, APEC, Safran… "
               "lues dans ta boîte mail (lecture seule).")
CONTRATS = {"stage", "alternance", "cdi"}
CLES: dict = {}
INSCRIPTION = None
ESSENTIELLE = False
JOURS = 14  # mails des deux dernières semaines (les offres déjà vues sont reconnues et ignorées)
MAX_MAILS = 100
MOIS_IMAP = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Sites d'emploi connus : (code, nom affiché, domaine de l'expéditeur, motif de l'adresse d'une offre -> identifiant)
SITES = [
    ("indeed", "Indeed", "indeed.com", r"indeed\.[a-z.]+/[^\s\"']*?[?&]jk=([0-9a-f]{16})"),
    ("linkedin", "LinkedIn", "linkedin.com", r"linkedin\.com/(?:comm/)?jobs/view/(\d+)"),
    ("wttj", "Welcome to the Jungle", "welcometothejungle.com",
     r"welcometothejungle\.com/[a-z]{2}/companies/([^/\s\"']+)/jobs/([^/?#\s\"']+)"),
    ("hellowork", "HelloWork", "hellowork.com", r"hellowork\.com/[a-z-]+/emplois/(\d+)\.html"),
    ("apec", "APEC", "apec.fr", r"apec\.fr/[^\s\"']*?detail-offre/([0-9A-Z]+)"),
    ("jobteaser", "JobTeaser", "jobteaser.com", r"jobteaser\.com/[a-z]{2}/job-offers/([0-9a-f-]{8,})"),
    ("francetravail", "France Travail", "francetravail.fr", r"francetravail\.fr/offres/recherche/detail/(\w+)"),
    ("meteojob", "Meteojob", "meteojob.com", r"meteojob\.com/[^\s\"']*?(\d{6,})"),
    ("cadremploi", "Cadremploi", "cadremploi.fr", r"cadremploi\.fr/[^\s\"']*?offreId=(\d+)"),
    ("safran", "Safran", "safran-group.com", r"safran-group\.com/[a-z]{2}/offres/[^\s\"']+?-(\d{5,})"),
]
ENTREPRISE_FIXE = {"safran": "Safran"}
PAS_UNE_OFFRE = re.compile(r"voir (toutes|plus|les offres)|se d[ée]sabonner|d[ée]sinscri|modifier|g[ée]rer|param[èe]tres|"
                           r"unsubscribe|see all|view all|manage|alerte|confidentialit|aide|help|t[ée]l[ée]charger|"
                           r"application|ouvrir|cliquez ici|^voir$|^postuler$|^apply$", re.I)
PAS_UNE_ENTREPRISE = re.compile(r"\d+\s*(€|k€|euros?)|salaire|il y a|ago|nouveau|new|candidature simplifi|easy apply|"
                                r"promu|promoted|actively|recrute activement|^\W*$", re.I)


# --- Connexion (lecture seule) ----------------------------------------------------------------

def _config():
    from app import envoi

    config = envoi.charger_config()
    return config, envoi._mot_de_passe(config.adresse)


def serveur_imap(config) -> str:
    from app.envoi import fournisseur

    return config.serveur_imap or fournisseur(config.adresse, config.serveur).get("imap", "")


def configuree() -> bool:
    config, mot_de_passe = _config()
    return bool(config.lire_alertes and mot_de_passe and serveur_imap(config))


def _ouvrir(config, mot_de_passe) -> imaplib.IMAP4_SSL:
    hote = serveur_imap(config)
    if not hote:
        raise ErreurSource("Alertes emploi : indique le serveur de lecture (IMAP) de ta messagerie dans « Ma boîte mail ».")
    try:
        from app.envoi import contexte_tls

        boite = imaplib.IMAP4_SSL(hote, 993, ssl_context=contexte_tls(), timeout=30)
        boite.login(config.adresse, mot_de_passe)
    except imaplib.IMAP4.error as e:
        raise ErreurSource("Alertes emploi : connexion refusée par ta messagerie (mot de passe d'application, et accès "
                           "IMAP activé dans les réglages de ta messagerie ?).") from e
    except OSError as e:
        raise ErreurSource(f"Alertes emploi : serveur {hote} injoignable ({e}).") from e
    return boite


def tester_connexion(config, mot_de_passe: str) -> None:
    boite = _ouvrir(config, mot_de_passe)
    try:
        boite.select("INBOX", readonly=True)
    finally:
        boite.logout()


def lire_mails(config, mot_de_passe: str, aujourd_hui: date | None = None) -> list[email.message.EmailMessage]:
    """Les mails des sites d'emploi des 14 derniers jours, ouverts en lecture seule (BODY.PEEK : rien n'est marqué lu)."""
    depuis = (aujourd_hui or date.today()) - timedelta(days=JOURS)
    depuis_imap = f"{depuis.day:02d}-{MOIS_IMAP[depuis.month - 1]}-{depuis.year}"
    boite = _ouvrir(config, mot_de_passe)
    try:
        boite.select("INBOX", readonly=True)
        numeros = set()
        for expediteur in [s[2] for s in SITES] + list(config.expediteurs_alertes):
            statut, donnees = boite.search(None, "SINCE", depuis_imap, "FROM", f'"{expediteur}"')
            if statut == "OK" and donnees and donnees[0]:
                numeros |= set(donnees[0].split())
        mails = []
        for numero in sorted(numeros, key=int)[-MAX_MAILS:]:
            statut, donnees = boite.fetch(numero, "(BODY.PEEK[])")
            if statut == "OK" and donnees and isinstance(donnees[0], tuple):
                mails.append(email.message_from_bytes(donnees[0][1], policy=policy.default))
        return mails
    finally:
        boite.logout()


# --- Extraction des offres d'un mail (code seul) --------------------------------------------------

class _Lignes(HTMLParser):
    """Le mail en lignes de texte, en notant où commence chaque lien."""

    BLOCS = {"tr", "td", "div", "p", "br", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lignes, self.liens, self._lien = [""], [], None

    def handle_starttag(self, balise, attributs):
        if balise in self.BLOCS:
            self.lignes.append("")
        if balise == "a":
            self._lien = {"href": dict(attributs).get("href") or "", "texte": "", "ligne": len(self.lignes) - 1}

    def handle_endtag(self, balise):
        if balise == "a" and self._lien is not None:
            self.liens.append(self._lien)
            self._lien = None
        if balise in self.BLOCS:
            self.lignes.append("")

    def handle_data(self, texte):
        self.lignes[-1] += texte
        if self._lien is not None:
            self._lien["texte"] += texte


LIEN_D_OFFRE = re.compile(r"job|emploi|offre|career|carriere|carrière|poste|vacanc|recrut", re.I)


def _site(href: str, expediteur: str = ""):
    """(code, nom affiché, correspondance) d'un lien d'offre. Pour un expéditeur ajouté par toi (site inconnu),
    tout lien qui ressemble à une offre compte (identifiant = empreinte de l'adresse sans paramètres)."""
    for code, libelle, _, motif in SITES:
        trouve = re.search(motif, href, re.I)
        if trouve:
            return code, libelle, trouve
    if expediteur and LIEN_D_OFFRE.search(href) and href.startswith("http"):
        return "autre", expediteur, None
    return None


def _texte_et_liens(message) -> tuple[list[str], list[dict]]:
    corps = message.get_body(preferencelist=("html", "plain"))
    contenu = corps.get_content() if corps else ""
    if corps is not None and corps.get_content_type() == "text/plain":
        lignes = contenu.splitlines()
        liens = [{"href": m.group(), "texte": (lignes[i - 1] if i else ""), "ligne": i}
                 for i, l in enumerate(lignes) for m in re.finditer(r"https?://\S+", l)]
        return lignes, liens
    analyse = _Lignes()
    analyse.feed(contenu)
    return analyse.lignes, analyse.liens


def extraire(message, expediteurs_ajoutes: list[str] = ()) -> list[Offre]:
    """Les offres d'un mail d'alerte : un lien d'offre = une offre (intitulé = texte du lien, puis entreprise et lieu)."""
    lignes, liens = _texte_et_liens(message)
    de = str(message.get("From", "")).lower()
    expediteur = next((e for e in expediteurs_ajoutes if e and e.lower() in de), "")
    if any(domaine in de for _, _, domaine, _ in SITES):
        expediteur = ""  # site connu : seuls ses liens d'offres reconnus comptent
    lignes_propres = [nettoyer(l) for l in lignes]
    try:
        recu = parsedate_to_datetime(message["Date"]).date()
    except (TypeError, ValueError):
        recu = None
    offres: dict[str, Offre] = {}
    lignes_d_offres = sorted({l["ligne"] for l in liens if _site(l["href"], expediteur)})
    for lien in liens:
        trouve = _site(lien["href"], expediteur)
        titre = nettoyer(lien["texte"])
        if not trouve or len(titre) < 6 or PAS_UNE_OFFRE.search(titre):
            continue
        fin = next((n for n in lignes_d_offres if n > lien["ligne"]), lien["ligne"] + 30)  # jusqu'à l'offre suivante
        code, libelle, correspondance = trouve
        identifiant = correspondance.group(correspondance.lastindex) if correspondance and correspondance.lastindex \
            else hashlib.sha1(lien["href"].split("?")[0].encode()).hexdigest()[:12]
        cle = f"{NOM}:{code}:{identifiant}"
        if cle in offres:
            continue
        suite = [l for l in lignes_propres[lien["ligne"] + 1:min(fin, lien["ligne"] + 30)] if l and l != titre][:4]
        entreprise = ENTREPRISE_FIXE.get(code)
        if code == "wttj":
            entreprise = correspondance.group(1).replace("-", " ").title()
        if not entreprise:
            entreprise = next((l for l in suite if not PAS_UNE_ENTREPRISE.search(l) and len(l) < 70), "À identifier")
        lieu = next((l for l in suite if l != entreprise and not PAS_UNE_ENTREPRISE.search(l) and len(l) < 70), "")
        offres[cle] = Offre(
            id=cle, source=NOM, titre=titre, entreprise=nettoyer(entreprise), ville=lieu,
            contrat=contrat_du_texte(titre, ""),  # vide si l'intitulé ne le dit pas : le pré-filtre ne l'écarte pas
            url=lien["href"],
            description=nettoyer(f"Alerte {libelle} reçue le {recu.isoformat() if recu else '?'}. {titre}. "
                                 + ". ".join(suite)),
            date_publication=recu,
        )
    return list(offres.values())


def site_de(identifiant: str) -> str:
    """« alertes_mail:indeed:… » -> « Indeed » (pour la mention « via … »)."""
    code = identifiant.split(":")[1] if identifiant.count(":") >= 2 else ""
    return next((libelle for c, libelle, _, _ in SITES if c == code), "alerte mail")


def chercher(parametres, lat: float, lon: float) -> tuple[list[Offre], list]:
    config, mot_de_passe = _config()
    if not mot_de_passe:
        raise ErreurSource("Alertes emploi : configure d'abord ta boîte mail (Réglages > Configuration).")
    offres = []
    for message in lire_mails(config, mot_de_passe):
        offres += extraire(message, config.expediteurs_alertes)
    return offres, []
