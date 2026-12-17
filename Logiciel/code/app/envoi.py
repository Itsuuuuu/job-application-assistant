"""Envoi d'un coup des candidatures spontanées : rien ne part sans ton « Oui » (CLAUDE.md, règle n°2).

Seulement les candidatures SPONTANÉES (les candidatures à une offre, tu les envoies toi-même depuis ta messagerie).
Un bouton liste celles qui sont prêtes (rédigées, avec une adresse et leurs PDF, ni envoyées ni supprimées) et
te demande « Oui » ou « Non » ; ton « Oui » les envoie toutes :
- depuis ta propre boîte mail (SMTP), avec un mot de passe d'application rangé dans le trousseau du système
  (Trousseau macOS, Gestionnaire d'identification Windows, Secret Service sous Linux), jamais dans un fichier ;
- mail.txt tel que tu l'as relu, avec deux pièces jointes (le CV et la lettre dans un seul PDF, et le CV ATS),
  une copie pour toi ;
- une pause entre deux mails et un plafond par jour, pour ne pas être classé comme spam ;
- chaque mail parti est archivé dans le dossier (.travail/envoye.eml), le dossier passe en « Envoyé »
  et entre dans le suivi.
"""

import re
import smtplib
import ssl
import threading
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from urllib.parse import urlparse

import keyring
import yaml
from keyring.errors import KeyringError
from pydantic import BaseModel, Field

from app.dossier import fichier, lire_mail, pieces_jointes
from app.memoire import Memoire
from app.profil import DONNEES
from app.securite import ecrire_octets, ecrire_texte, lire_texte

CHEMIN_CONFIG = DONNEES / "envoi.yaml"
SERVICE = "assistant-candidature-mail"
ADRESSE_VALIDE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)

# Messageries courantes : serveur d'envoi (465 = SSL direct, 587 = STARTTLS) et marche à suivre pour le mot de passe.
FOURNISSEURS = [
    {"id": "gmail", "imap": "imap.gmail.com", "nom": "Gmail", "domaines": ["gmail.com", "googlemail.com"], "serveur": "smtp.gmail.com", "port": 465,
     "aide": "Active la validation en deux étapes sur ton compte Google, puis crée un « mot de passe d'application » "
             "(16 lettres) et colle-le ici.", "lien": "https://myaccount.google.com/apppasswords"},
    {"id": "icloud", "imap": "imap.mail.me.com", "nom": "iCloud", "domaines": ["icloud.com", "me.com", "mac.com"], "serveur": "smtp.mail.me.com",
     "port": 587, "aide": "Sur ton compte Apple : Connexion et sécurité > Mots de passe pour app > crée-en un pour "
                          "« Assistant candidature », puis colle-le ici.", "lien": "https://account.apple.com/account/manage"},
    {"id": "outlook", "imap": "outlook.office365.com", "nom": "Outlook / Hotmail", "domaines": ["outlook.com", "outlook.fr", "hotmail.com", "hotmail.fr",
                                                                 "live.com", "live.fr", "msn.com"],
     "serveur": "smtp-mail.outlook.com", "port": 587,
     "aide": "Active la validation en deux étapes sur ton compte Microsoft, puis crée un mot de passe d'application. "
             "Microsoft limite de plus en plus cette méthode : si la connexion est refusée, utilise une autre messagerie.",
     "lien": "https://account.live.com/proofs/AppPassword"},
    {"id": "yahoo", "imap": "imap.mail.yahoo.com", "nom": "Yahoo", "domaines": ["yahoo.fr", "yahoo.com"], "serveur": "smtp.mail.yahoo.com", "port": 465,
     "aide": "Sécurité du compte > « Générer un mot de passe d'application », puis colle-le ici.",
     "lien": "https://login.yahoo.com/account/security"},
    {"id": "orange", "imap": "imap.orange.fr", "nom": "Orange", "domaines": ["orange.fr", "wanadoo.fr"], "serveur": "smtp.orange.fr", "port": 465,
     "aide": "Utilise le mot de passe de ta messagerie Orange.", "lien": None},
    {"id": "free", "imap": "imap.free.fr", "nom": "Free", "domaines": ["free.fr"], "serveur": "smtp.free.fr", "port": 465,
     "aide": "Utilise le mot de passe de ta boîte Free.", "lien": None},
    {"id": "laposte", "imap": "imap.laposte.net", "nom": "La Poste", "domaines": ["laposte.net"], "serveur": "smtp.laposte.net", "port": 465,
     "aide": "Utilise le mot de passe de ta boîte laposte.net.", "lien": None},
    {"id": "autre", "imap": "", "nom": "Autre", "domaines": [], "serveur": "", "port": 587,
     "aide": "Indique le serveur d'envoi (SMTP) et le port donnés par ta messagerie, et son mot de passe "
             "(ou un mot de passe d'application si elle en propose).", "lien": None},
]
SERVEURS = {domaine: (f["serveur"], f["port"]) for f in FOURNISSEURS for domaine in f["domaines"]}
AIDE_MOT_DE_PASSE = {f["serveur"]: f["lien"] for f in FOURNISSEURS if f["lien"]}


def fournisseur(adresse: str = "", serveur: str = "") -> dict:
    domaine = adresse.rpartition("@")[2].lower()
    return next((f for f in FOURNISSEURS if domaine in f["domaines"] or (serveur and f["serveur"] == serveur)),
                FOURNISSEURS[-1])


class ConfigEnvoi(BaseModel):
    adresse: str = ""
    nom_expediteur: str = ""  # nom affiché chez le destinataire ; vide = le nom de ton profil
    serveur: str = ""
    port: int = 465
    max_par_jour: int = Field(default=10, ge=1, le=50)
    pause_secondes: int = Field(default=30, ge=5, le=600)
    copie_a_moi: bool = True  # chaque mail t'est aussi envoyé en copie cachée : tu gardes une trace
    # Lecture de tes alertes emploi (app/sources/alertes_mail.py) : en lecture seule, rien n'est modifié dans ta boîte
    lire_alertes: bool = False
    serveur_imap: str = ""  # vide = celui de ta messagerie (FOURNISSEURS)
    expediteurs_alertes: list[str] = []  # expéditeurs en plus des sites connus (ex. une entreprise dont tu reçois les alertes)


class ErreurEnvoi(ValueError):
    """Message lisible, montré tel quel."""


# --- Configuration ----------------------------------------------------------------------

def charger_config(chemin: Path | None = None) -> ConfigEnvoi:
    chemin = Path(chemin or CHEMIN_CONFIG)
    if not chemin.exists():
        return ConfigEnvoi()
    return ConfigEnvoi.model_validate(yaml.safe_load(lire_texte(chemin)) or {})


def _enregistrer_config(config: ConfigEnvoi) -> None:
    CHEMIN_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    ecrire_texte(CHEMIN_CONFIG, yaml.safe_dump(config.model_dump(), sort_keys=False))


def serveur_par_defaut(adresse: str) -> tuple[str, int] | None:
    return SERVEURS.get(adresse.rpartition("@")[2].lower())


def _mot_de_passe(adresse: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, adresse) if adresse else None
    except KeyringError:
        return None


def etat() -> dict:
    """Ce que voit l'interface (jamais le mot de passe)."""
    config = charger_config()
    return config.model_dump() | {
        "pret": bool(config.adresse and config.serveur and _mot_de_passe(config.adresse)),
        "envoyes_aujourd_hui": envoyes_aujourd_hui(),
        "aide_mot_de_passe": AIDE_MOT_DE_PASSE.get(config.serveur),
        "fournisseur": fournisseur(config.adresse, config.serveur)["id"] if config.adresse else None,
        "fournisseurs": FOURNISSEURS,
        "nom_profil": _nom_candidat(),
    }


def contexte_tls() -> ssl.SSLContext:
    """Vérification stricte des certificats, avec la liste d'autorités de certifi : le Python de python.org sur Mac
    n'utilise pas celle du système (« CERTIFICATE_VERIFY_FAILED » avec iCloud, Gmail…)."""
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def _connexion(config: ConfigEnvoi, mot_de_passe: str) -> smtplib.SMTP:
    contexte = contexte_tls()
    try:
        if config.port == 465:
            smtp = smtplib.SMTP_SSL(config.serveur, config.port, context=contexte, timeout=30)
        else:
            smtp = smtplib.SMTP(config.serveur, config.port, timeout=30)
            smtp.starttls(context=contexte)
        smtp.login(config.adresse, mot_de_passe)
    except smtplib.SMTPAuthenticationError as e:
        raise ErreurEnvoi("Connexion refusée par ta messagerie : utilise un « mot de passe d'application » "
                          "(pas ton mot de passe habituel), créé dans les réglages de sécurité de ton compte.") from e
    except (OSError, smtplib.SMTPException) as e:
        raise ErreurEnvoi(f"Serveur d'envoi injoignable ({config.serveur}:{config.port}) : {e}") from e
    return smtp


def configurer(adresse: str, mot_de_passe: str = "", serveur: str = "", port: int | None = None,
               max_par_jour: int | None = None, pause_secondes: int | None = None, copie_a_moi: bool | None = None,
               nom_expediteur: str | None = None, lire_alertes: bool | None = None, serveur_imap: str | None = None,
               expediteurs_alertes: list[str] | None = None) -> str:
    """Vérifie la connexion (aucun mail envoyé), puis range le mot de passe dans le trousseau."""
    adresse = adresse.strip()
    if not ADRESSE_VALIDE.match(adresse):
        raise ErreurEnvoi("Adresse mail invalide.")
    ancienne = charger_config()
    defaut = serveur_par_defaut(adresse)
    serveur = serveur.strip() or (ancienne.serveur if ancienne.adresse == adresse else "") or (defaut or ("", 0))[0]
    if not serveur:
        raise ErreurEnvoi("Je ne connais pas le serveur d'envoi de cette messagerie : indique-le (ex. smtp.exemple.fr).")
    port = port or (ancienne.port if ancienne.serveur == serveur else (defaut[1] if defaut else 587))
    config = ConfigEnvoi.model_validate(ancienne.model_dump() | {
        "adresse": adresse, "serveur": serveur, "port": port,
        **({"max_par_jour": max_par_jour} if max_par_jour else {}),
        **({"pause_secondes": pause_secondes} if pause_secondes else {}),
        **({"copie_a_moi": copie_a_moi} if copie_a_moi is not None else {}),
        **({"nom_expediteur": nom_expediteur.strip()} if nom_expediteur is not None else {}),
        **({"lire_alertes": lire_alertes} if lire_alertes is not None else {}),
        **({"serveur_imap": serveur_imap.strip()} if serveur_imap is not None else {}),
        **({"expediteurs_alertes": [e.strip().lower() for e in expediteurs_alertes if e.strip()]}
           if expediteurs_alertes is not None else {}),
    })
    mot_de_passe = re.sub(r"\s+", "", mot_de_passe or "") or _mot_de_passe(adresse)
    if not mot_de_passe:
        raise ErreurEnvoi("Colle le mot de passe d'application de ta messagerie.")
    _connexion(config, mot_de_passe).quit()  # simple connexion : rien n'est envoyé
    if config.lire_alertes:  # simple connexion en lecture : rien n'est lu ni modifié
        from app.sources import alertes_mail

        alertes_mail.tester_connexion(config, mot_de_passe)
    try:
        keyring.set_password(SERVICE, adresse, mot_de_passe)
    except KeyringError as e:
        raise ErreurEnvoi(f"Impossible de ranger le mot de passe dans le trousseau du système : {e}") from e
    _enregistrer_config(config)
    return f"Connexion réussie à {serveur} : ta boîte mail est prête" + (
        " (envoi et lecture des alertes emploi)." if config.lire_alertes else " pour l'envoi groupé.")


def oublier() -> None:
    """Retire le mot de passe du trousseau (l'adresse reste affichée)."""
    config = charger_config()
    try:
        keyring.delete_password(SERVICE, config.adresse)
    except KeyringError:
        pass


# --- Contrôles avant envoi -----------------------------------------------------------------

def envoyes_aujourd_hui() -> int:
    with Memoire() as m:
        return int(m.compte_du_jour("mails_envoyes"))


PRETES = {"a_relire", "modifie", "valide"}  # rédigées, PDF générés, pas encore envoyées ni supprimées


def est_spontanee(dossier: Path) -> bool:
    from app.validation import _infos

    return _infos(dossier).get("type") == "candidature_spontanee"


def probleme(dossier: Path) -> str | None:
    """Pourquoi cette candidature ne peut pas partir avec le bouton (None : elle peut partir)."""
    from app.validation import statut

    if not est_spontanee(dossier):
        return "candidature à une offre : tu l'envoies toi-même depuis ta messagerie"
    etat = statut(dossier)
    if etat == "envoye":
        return "déjà envoyée"
    if etat == "supprime":
        return "supprimée"
    if etat == "a_generer":
        return "CV et lettre pas encore générés"
    if etat not in PRETES:
        return "pas encore rédigée"
    if not fichier(dossier, "mail.txt").exists():
        return "pas de mail"
    destinataire = lire_mail(dossier)[0]
    if not ADRESSE_VALIDE.match(destinataire):
        return "pas d'adresse mail du destinataire (complète le champ « À »)"
    for nom in ("cv.pdf", "lettre.pdf", "cv_ats.pdf"):
        if not fichier(dossier, nom).exists():
            return f"{nom} manquant (génère les documents)"
    return None


def apercu() -> dict:
    """Ce que le bouton enverrait : {pretes: [...], bloquees: [...]} (candidatures spontanées seulement)."""
    from app.validation import _infos, tous_les_dossiers

    pretes, bloquees = [], []
    for dossier in tous_les_dossiers():
        if not est_spontanee(dossier):
            continue
        raison = probleme(dossier)
        if raison in ("déjà envoyée", "supprimée"):
            continue
        infos = _infos(dossier)
        ligne = {"id": dossier.name, "entreprise": infos["entreprise"]}
        if raison:
            # canal sans adresse mail (formulaire, page carrières) : tu candidates toi-même par ce canal
            canal = infos.get("canal") or ""
            formulaire = canal if canal and "@" not in canal and raison.startswith("pas d'adresse") else ""
            bloquees.append(ligne | {"raison": raison, "formulaire": formulaire})
        else:
            destinataire = lire_mail(dossier)[0]
            trouvee = infos.get("adresse_trouvee") or {}  # d'où vient l'adresse, si c'est la recherche qui l'a mise
            page = trouvee.get("page", "") if str(trouvee.get("email", "")).lower() == destinataire.lower() else ""
            pretes.append(ligne | {"destinataire": destinataire, "page": page,
                                   "source": urlparse(page).netloc.removeprefix("www.") if page else ""})
    reste = max(charger_config().max_par_jour - envoyes_aujourd_hui(), 0)
    return {"pretes": pretes, "bloquees": bloquees, "reste_aujourd_hui": reste}


def _nom_candidat() -> str:
    from app.profil import charger_profil

    try:
        return charger_profil().identite.nom
    except (ValueError, OSError):
        return ""


def construire(dossier: Path, config: ConfigEnvoi) -> EmailMessage:
    destinataire, objet, corps = lire_mail(dossier)
    nom = config.nom_expediteur or _nom_candidat()
    message = EmailMessage()
    message["From"] = f"{nom} <{config.adresse}>" if nom else config.adresse
    message["To"] = destinataire
    if config.copie_a_moi:
        message["Bcc"] = config.adresse
    message["Subject"] = objet
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=config.adresse.rpartition("@")[2])
    message.set_content(corps)
    for nom_fichier, octets in pieces_jointes(dossier, _nom_candidat()):  # CV + lettre en un PDF, et le CV ATS
        message.add_attachment(octets, maintype="application", subtype="pdf", filename=nom_fichier)
    return message


# --- Envoi en arrière-plan -------------------------------------------------------------------

_verrou = threading.Lock()
_progres: dict = {"en_cours": False, "total": 0, "envoyes": [], "erreurs": [], "fin": None}


def progres() -> dict:
    return {k: (list(v) if isinstance(v, list) else v) for k, v in _progres.items()}


def preparer_lot(dossiers: list[Path]) -> tuple[list[Path], list[str]]:
    """(dossiers qui peuvent partir, raisons pour les autres), plafond du jour compris."""
    partants, refus = [], []
    for d in dossiers:
        raison = probleme(d)
        (refus.append(f"{d.name} : {raison}") if raison else partants.append(d))
    reste = charger_config().max_par_jour - envoyes_aujourd_hui()
    if len(partants) > reste:
        refus += [f"{d.name} : plafond du jour atteint, à envoyer demain" for d in partants[max(reste, 0):]]
        partants = partants[:max(reste, 0)]
    return partants, refus


def envoyer(dossiers: list[Path] | None = None, attendre: bool = False, pause=time.sleep) -> dict:
    """Après ton « Oui » : envoie les candidatures spontanées prêtes. Renvoie tout de suite, sauf `attendre`."""
    if dossiers is None:
        from app.validation import tous_les_dossiers

        dossiers = [d for d in tous_les_dossiers() if est_spontanee(d) and probleme(d) is None]
    config = charger_config()
    mot_de_passe = _mot_de_passe(config.adresse)
    if not (config.adresse and config.serveur and mot_de_passe):
        raise ErreurEnvoi("Configure d'abord ta boîte mail : Réglages > Configuration, « Ta boîte mail ».")
    partants, refus = preparer_lot(dossiers)
    if not partants:
        raise ErreurEnvoi(("Rien à envoyer : " + " ; ".join(refus)) if refus else
                          "Aucune candidature spontanée prête (rédigée, avec une adresse mail et ses PDF).")
    if not _verrou.acquire(blocking=False):
        raise ErreurEnvoi("Un envoi est déjà en cours : attends qu'il se termine.")
    _progres.update(en_cours=True, total=len(partants), envoyes=[], erreurs=list(refus), fin=None)

    def travail():
        try:
            smtp = _connexion(config, mot_de_passe)
            try:
                for i, dossier in enumerate(partants):
                    if i:
                        pause(config.pause_secondes)
                    try:
                        message = construire(dossier, config)
                        smtp.send_message(message)
                    except (OSError, smtplib.SMTPException, ValueError) as e:
                        _progres["erreurs"].append(f"{dossier.name} : non envoyé ({e})")
                        continue
                    ecrire_octets(fichier(dossier, "envoye.eml"), bytes(message))  # trace de ce qui est parti
                    marquer_envoye(dossier, str(message["To"]))
                    _progres["envoyes"].append(dossier.name)
            finally:
                try:
                    smtp.quit()
                except (OSError, smtplib.SMTPException):
                    pass
        except ErreurEnvoi as e:
            _progres["erreurs"].append(str(e))
        finally:
            _progres.update(en_cours=False, fin=datetime.now().isoformat(timespec="seconds"))
            _verrou.release()

    if attendre:
        travail()
    else:
        threading.Thread(target=travail, daemon=True).start()
    return progres() | {"refuses": refus}


def marquer_envoye(dossier: Path, destinataire: str = "") -> None:
    """Statut « Envoyé », date et destinataire dans infos.yaml, ligne de suivi, compteur du jour."""
    from app import suivi
    from app.validation import _infos, marquer

    marquer(dossier, "envoye")
    infos = _infos(dossier) | {"envoye_le": datetime.now().isoformat(timespec="seconds"), "envoye_a": destinataire}
    ecrire_texte(fichier(dossier, "infos.yaml"), yaml.safe_dump(infos, allow_unicode=True, sort_keys=False))
    suivi.ajouter_depuis_dossier(dossier)
    with Memoire() as m:
        m.noter("mails_envoyes", 1)
