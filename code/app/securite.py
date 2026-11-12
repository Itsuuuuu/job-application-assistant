"""Sécurité des données : chiffrement, clé dans le trousseau, droits des fichiers, sauvegardes chiffrées, bilan.

Défense en profondeur (voir SECURITE.md) :
1. Disque chiffré par le système (FileVault, BitLocker, LUKS) : vérifié dans le bilan, pas remplacé.
2. Chiffrement applicatif AES-256-GCM de tout fichier personnel (profil, candidatures et leurs PDF, documents donnés,
   aperçus, lot à juger) et de la base (SQLCipher, AES-256) : une copie du dossier (nuage, clé USB, autre
   ordinateur) est illisible. Seul « Exporter les PDF » en dépose une copie en clair, sur ton clic.
3. Une seule clé maîtresse aléatoire (256 bits), rangée dans le trousseau du système, jamais dans un fichier ni dans git ;
   deux clés dérivées (HKDF-SHA256) : une pour les fichiers, une pour la base.
4. Moindre privilège : dossiers personnels en 700, fichiers en 600 (lisibles par toi seul).
5. Sauvegardes : une archive unique, chiffrée avec la même clé (et une clé de secours à noter hors de l'ordinateur).

En copier-coller, l'IA ne lit plus aucun fichier : le texte utile est recopié dans le message, masqué (app/masque.py).
"""

import base64
import io
import os
import platform
import secrets
import stat
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import keyring
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from keyring.errors import KeyringError

from app import profil as _profil

SERVICE = "assistant-candidature-chiffrement"
COMPTE = "cle-maitresse"
ENTETE = b"ACGCM1"  # marque d'un fichier chiffré par l'assistant (version 1 : AES-256-GCM)
TAILLE_NONCE = 12
SAUVEGARDES = _profil.RACINE / "sauvegardes"


class ErreurChiffrement(ValueError):
    """Message lisible : clé absente, fichier altéré…"""


# --- Clé maîtresse (trousseau) et clés dérivées ---------------------------------------------------

_cache: dict = {}


def cle_maitresse() -> bytes:
    """La clé de 256 bits, créée au premier usage et rangée dans le trousseau du système (jamais dans un fichier)."""
    if "maitresse" in _cache:
        return _cache["maitresse"]
    try:
        texte = keyring.get_password(SERVICE, COMPTE)
        if not texte:
            texte = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
            keyring.set_password(SERVICE, COMPTE, texte)
    except KeyringError as e:
        raise ErreurChiffrement(f"Trousseau du système inaccessible : impossible de lire la clé de chiffrement ({e}).") from e
    cle = base64.urlsafe_b64decode(texte)
    if len(cle) != 32:
        raise ErreurChiffrement("Clé de chiffrement du trousseau invalide.")
    _cache["maitresse"] = cle
    return cle


def _hkdf(maitresse: bytes, usage: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=f"assistant-candidature/{usage}".encode()).derive(maitresse)


def _derivee(usage: str) -> bytes:
    """Une clé par usage, dérivée de la clé maîtresse (HKDF-SHA256) : fichiers et base ne partagent pas la même clé."""
    if usage not in _cache:
        _cache[usage] = _hkdf(cle_maitresse(), usage)
    return _cache[usage]


def cle_base() -> str:
    """Clé brute de la base SQLCipher, au format attendu par « PRAGMA key »."""
    return f"x'{_derivee('base').hex()}'"


def oublier_cache() -> None:
    _cache.clear()


# --- Chiffrement des fichiers (AES-256-GCM : confidentialité + intégrité) ---------------------------

def chiffrer(donnees: bytes) -> bytes:
    nonce = secrets.token_bytes(TAILLE_NONCE)  # jamais réutilisé : tiré au hasard à chaque écriture
    return ENTETE + nonce + AESGCM(_derivee("fichiers")).encrypt(nonce, donnees, ENTETE)


def dechiffrer(donnees: bytes, cle: bytes | None = None) -> bytes:
    """Déchiffre ; un fichier en clair (ancienne version, ou écrit par Claude Code en copier-coller) est rendu tel quel."""
    if not donnees.startswith(ENTETE):
        return donnees
    nonce, chiffre = donnees[len(ENTETE):len(ENTETE) + TAILLE_NONCE], donnees[len(ENTETE) + TAILLE_NONCE:]
    try:
        return AESGCM(cle or _derivee("fichiers")).decrypt(nonce, chiffre, ENTETE)
    except InvalidTag as e:  # mauvaise clé, ou fichier modifié / abîmé
        raise ErreurChiffrement("Fichier chiffré illisible : clé différente, ou fichier modifié ou abîmé.") from e


def taille_en_clair(chemin: Path) -> int:
    taille = Path(chemin).stat().st_size
    return taille - len(ENTETE) - TAILLE_NONCE - 16 if est_chiffre(chemin) else taille  # 16 : étiquette GCM


def est_chiffre(chemin: Path) -> bool:
    try:
        with open(chemin, "rb") as f:
            return f.read(len(ENTETE)) == ENTETE
    except OSError:
        return False


def _ecrire_atomique(chemin: Path, donnees: bytes) -> None:
    """Écrit dans un fichier temporaire puis le remplace d'un coup : jamais de fichier à moitié écrit (600)."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(f".{chemin.name}.{secrets.token_hex(4)}.tmp")
    descripteur = os.open(temporaire, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descripteur, "wb") as f:
        f.write(donnees)
    os.replace(temporaire, chemin)


def lire_texte(chemin: Path) -> str:
    return dechiffrer(Path(chemin).read_bytes()).decode("utf-8")


def lire_octets(chemin: Path) -> bytes:
    return dechiffrer(Path(chemin).read_bytes())


def ecrire_octets(chemin: Path, donnees: bytes) -> None:
    _ecrire_atomique(chemin, chiffrer(donnees))


@contextmanager
def sortie_chiffree(destination: Path):
    """Pour un outil qui écrit lui-même un fichier (PDF de reportlab ou de Chrome) : il écrit dans un dossier
    temporaire privé, puis le fichier est chiffré à sa place définitive. Jamais de copie en clair à côté."""
    destination = Path(destination)
    with tempfile.TemporaryDirectory() as tmp:
        chemin = Path(tmp) / destination.name
        yield chemin
        if chemin.exists():
            ecrire_octets(destination, chemin.read_bytes())


@contextmanager
def copie_en_clair(chemin: Path):
    """Copie déchiffrée, dans un dossier temporaire privé effacé aussitôt (pour un lecteur de PDF, Word…)."""
    chemin = Path(chemin)
    with tempfile.TemporaryDirectory() as tmp:
        clair = Path(tmp) / chemin.name
        _ecrire_atomique(clair, lire_octets(chemin))
        yield clair


def ecrire_texte(chemin: Path, texte: str) -> None:
    _ecrire_atomique(chemin, chiffrer(texte.encode("utf-8")))


def fichiers_sensibles() -> list[Path]:
    dossier = _profil.CHEMIN_PROFIL.parent
    return [dossier / nom for nom in ("profil.yaml", "profil.brouillon.yaml", "profil.precedent.yaml", "resume_court.md")]


def dossiers_chiffres() -> list[Path]:
    """Tout ce qui est écrit dedans est chiffré : candidatures (PDF compris), documents donnés, aperçus de CV."""
    from app import dossier

    from app import projets

    return [Path(dossier.RACINE_CANDIDATURES), _profil.MES_DOCUMENTS, Path(projets.DOSSIER), _profil.DONNEES / "apercus"]


def _a_chiffrer() -> list[Path]:
    from app import jugement, recherche
    from app.envoi import CHEMIN_CONFIG

    lot = Path(jugement.DONNEES)  # relu à l'appel : les tests le redirigent
    fichiers = fichiers_sensibles() + [lot / jugement.CHEMIN_LOT.name, lot / jugement.CHEMIN_JUGEMENT.name,
                                       lot / jugement.CHEMIN_CORRESPONDANCE.name, Path(recherche.CHEMIN_PARAMETRES), CHEMIN_CONFIG]
    for racine in dossiers_chiffres():
        if racine.is_dir():
            fichiers += [f for f in racine.rglob("*") if f.is_file() and not f.is_symlink()
                         and f.name not in (".DS_Store", "LISEZ-MOI.md") and not f.name.startswith("_exemple")]
    return fichiers


def chiffrer_existants() -> list[str]:
    """Migration : chiffre tout fichier personnel encore en clair (ancienne version, fichier déposé dans le Finder,
    réponse écrite par Claude Code en copier-coller). La date de modification est gardée. Renvoie ceux qui l'ont été."""
    faits = []
    for chemin in _a_chiffrer():
        if chemin.exists() and not est_chiffre(chemin):
            infos = chemin.stat()
            ecrire_octets(chemin, chemin.read_bytes())
            os.utime(chemin, ns=(infos.st_atime_ns, infos.st_mtime_ns))  # « modifié à la main » reste juste
            faits.append(chemin.name)
    return faits


# --- Moindre privilège : dossiers personnels lisibles par toi seul --------------------------------

def dossiers_personnels() -> list[Path]:
    from app import dossier
    from app.sources.commun import CODE

    return [_profil.MES_DOCUMENTS, Path(dossier.RACINE_CANDIDATURES), _profil.DONNEES, SAUVEGARDES, CODE / ".env"]


def durcir_droits() -> int:
    """Dossiers en 700 et fichiers en 600 (rien pour les autres comptes de l'ordinateur). Renvoie le nombre corrigé.
    Sans effet sous Windows, où les droits passent par les listes de contrôle d'accès du profil utilisateur."""
    if os.name == "nt":
        return 0
    corriges = 0
    for racine in dossiers_personnels():
        if not racine.exists():
            continue
        elements = [racine] + (list(racine.rglob("*")) if racine.is_dir() else [])
        for chemin in elements:
            if chemin.is_symlink():
                continue
            voulu = 0o700 if chemin.is_dir() else 0o600
            if stat.S_IMODE(chemin.stat().st_mode) != voulu:
                chemin.chmod(voulu)
                corriges += 1
    return corriges


# --- Sauvegardes chiffrées --------------------------------------------------------------------------

def creer_sauvegarde(destination: Path | None = None) -> Path:
    """Une archive .zip de tes données (documents, CV, base, réglages), chiffrée en AES-256-GCM."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        for racine in dossiers_personnels():
            if racine == SAUVEGARDES or not racine.exists():
                continue
            fichiers = [racine] if racine.is_file() else [f for f in racine.rglob("*") if f.is_file()]
            for f in fichiers:
                archive.write(f, f.relative_to(_profil.RACINE).as_posix())
    destination = Path(destination or SAUVEGARDES / f"{datetime.now():%Y-%m-%d_%H%M}.sauvegarde")
    _ecrire_atomique(destination, chiffrer(tampon.getvalue()))
    return destination


def lire_sauvegarde(archive: Path, cle_secours: str | None = None) -> zipfile.ZipFile:
    """Ouvre une sauvegarde, avec la clé du trousseau ou, sur un autre ordinateur, avec la clé de secours."""
    cle = _hkdf(_depuis_secours(cle_secours), "fichiers") if cle_secours else None
    return zipfile.ZipFile(io.BytesIO(dechiffrer(Path(archive).read_bytes(), cle)))


def restaurer_sauvegarde(archive: Path, destination: Path | None = None, cle_secours: str | None = None) -> int:
    """Extrait une sauvegarde chiffrée (dans `destination`, par défaut le dossier du projet). Renvoie le nombre de fichiers.
    Les fichiers déjà chiffrés dedans (profil, base) le restent : sur un autre ordinateur, installe ensuite la clé
    de secours dans son trousseau (installer_cle_de_secours) pour que l'assistant puisse les lire."""
    destination = Path(destination or _profil.RACINE).resolve()
    with lire_sauvegarde(archive, cle_secours) as contenu:
        for nom in contenu.namelist():
            cible = (destination / nom).resolve()
            if destination not in cible.parents:  # jamais en dehors du dossier (archive piégée)
                raise ErreurChiffrement(f"Chemin refusé dans la sauvegarde : {nom}")
        contenu.extractall(destination)
        return len(contenu.namelist())


def cle_de_secours() -> str:
    """La clé maîtresse, à noter hors de l'ordinateur : sans elle, une sauvegarde est illisible ailleurs."""
    return base64.urlsafe_b64encode(cle_maitresse()).decode()


def _depuis_secours(texte: str) -> bytes:
    try:
        cle = base64.urlsafe_b64decode(texte.strip().encode())
    except ValueError as e:
        raise ErreurChiffrement("Clé de secours invalide.") from e
    if len(cle) != 32:
        raise ErreurChiffrement("Clé de secours invalide : elle doit faire 44 caractères.")
    return cle


def installer_cle_de_secours(texte: str) -> None:
    """Sur un nouvel ordinateur : range la clé de secours dans le trousseau. Refuse d'écraser une autre clé
    (les données chiffrées avec elle deviendraient illisibles)."""
    cle = _depuis_secours(texte)
    actuelle = keyring.get_password(SERVICE, COMPTE)
    if actuelle and base64.urlsafe_b64decode(actuelle) != cle:
        raise ErreurChiffrement("Une autre clé est déjà dans le trousseau : elle protège des données, je ne la remplace pas.")
    keyring.set_password(SERVICE, COMPTE, base64.urlsafe_b64encode(cle).decode())
    oublier_cache()


# --- Au démarrage ------------------------------------------------------------------------------------

def preparer() -> list[str]:
    """Lancée à chaque démarrage : tout fichier créé est privé, l'ancien format en clair est chiffré, les droits resserrés."""
    from app.memoire import Memoire
    from app.sources.commun import _migrer_env

    if os.name != "nt":
        os.umask(0o077)  # tout nouveau fichier ou dossier : lisible par toi seul
    if chiffres := chiffrer_existants():
        messages = [f"Chiffrés : {len(chiffres)} fichier(s) ({', '.join(sorted(set(chiffres))[:6])}…)"]
    else:
        messages = []
    _migrer_env()  # clés de code/.env → trousseau
    with Memoire():  # ouvrir la base suffit à la chiffrer si elle est encore en clair
        pass
    if corriges := durcir_droits():
        messages.append(f"Droits resserrés sur {corriges} fichiers et dossiers")
    if nuage := dossier_synchronise():
        messages.append(f"Attention : le dossier du projet est copié sur {nuage}. Déplace-le hors du Bureau et de Documents.")
    return messages


# --- Bilan affiché dans Configuration -----------------------------------------------------------------

def disque_chiffre() -> bool | None:
    """FileVault (macOS) / BitLocker (Windows) / LUKS (Linux) actif ? None si on ne sait pas le vérifier."""
    try:
        if platform.system() == "Darwin":
            sortie = subprocess.run(["fdesetup", "status"], capture_output=True, text=True, timeout=10).stdout
            return "FileVault is On" in sortie
        if platform.system() == "Windows":
            sortie = subprocess.run(["manage-bde", "-status", "C:"], capture_output=True, text=True, timeout=10).stdout
            return "Protection On" in sortie or "Protection activée" in sortie
        if platform.system() == "Linux":
            sortie = subprocess.run(["lsblk", "-o", "TYPE"], capture_output=True, text=True, timeout=10).stdout
            return "crypt" in sortie
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def dossier_synchronise(racine: Path | None = None) -> str | None:
    """Le service de nuage qui copie le dossier du projet (iCloud, OneDrive, Dropbox, Google Drive), ou None."""
    racine = Path(racine or _profil.RACINE).resolve()
    texte, maison = str(racine), Path.home()
    for motif, nom in (("Mobile Documents", "iCloud"), ("CloudStorage", "un service de nuage"), ("Dropbox", "Dropbox"),
                       ("OneDrive", "OneDrive"), ("Google Drive", "Google Drive")):
        if motif in texte:
            return nom
    icloud = maison / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
    for dossier in ("Desktop", "Documents"):  # « Bureau et Documents » synchronisés avec iCloud
        if (icloud / dossier).exists() and (maison / dossier) in racine.parents:
            return "iCloud (Bureau et Documents)"
    return None


def bilan() -> dict:
    """Les vérifications de sécurité, pour l'écran Configuration."""
    from app.sources.commun import CODE

    try:
        cle_ok, cle_detail = bool(cle_maitresse()), "Clé de chiffrement dans le trousseau du système."
    except ErreurChiffrement as e:
        cle_ok, cle_detail = False, str(e)
    en_clair = [f.name for f in _a_chiffrer() if f.exists() and not est_chiffre(f)]
    base = _profil.DONNEES / "offres.db"
    base_chiffree = base.exists() and not base.read_bytes()[:16].startswith(b"SQLite format 3")
    disque = disque_chiffre()
    nuage = dossier_synchronise()
    ouverts = [str(p.relative_to(_profil.RACINE)) for p in dossiers_personnels() if p.exists() and os.name != "nt"
               and stat.S_IMODE(p.stat().st_mode) & 0o077]
    env = CODE / ".env"
    points = [
        {"id": "disque", "titre": "Disque chiffré (FileVault, BitLocker…)",
         "etat": "ok" if disque else "attention",
         "detail": "Actif." if disque else ("Inactif : active-le dans les réglages du système." if disque is False
                                            else "Impossible de le vérifier sur ce système.")},
        {"id": "chiffrement", "titre": "Chiffrement de tes données (AES-256)",
         "etat": "ok" if cle_ok and not en_clair and (base_chiffree or not base.exists()) else "attention",
         "detail": cle_detail if not cle_ok else (
             "Profil, base, candidatures (PDF compris) et documents chiffrés."
             if not en_clair and (base_chiffree or not base.exists())
             else f"Encore en clair : {len(en_clair) + (0 if base_chiffree or not base.exists() else 1)} fichier(s), "
                  "chiffrés au prochain lancement.")},
        {"id": "nuage", "titre": "Hors des dossiers synchronisés (nuage)",
         "etat": "ok" if not nuage else "attention",
         "detail": "Le dossier n'est copié sur aucun nuage." if not nuage else
         f"Le dossier du projet est copié sur {nuage} : déplace-le hors du Bureau et de Documents."},
        {"id": "droits", "titre": "Dossiers lisibles par toi seul",
         "etat": "ok" if not ouverts else "attention",
         "detail": "Droits 700/600." if not ouverts else f"Ouverts aux autres comptes : {', '.join(ouverts)}."},
        {"id": "secrets", "titre": "Clés et mots de passe dans le trousseau",
         "etat": "ok" if not env.exists() else "attention",
         "detail": "Aucun secret dans un fichier." if not env.exists() else "Des clés sont encore dans code/.env."},
        {"id": "sauvegarde", "titre": "Sauvegarde chiffrée", "etat": "ok" if list(SAUVEGARDES.glob("*.sauvegarde"))
         else "attention", "detail": (f"Dernière : {max(SAUVEGARDES.glob('*.sauvegarde')).stem}."
                                     if list(SAUVEGARDES.glob("*.sauvegarde")) else "Aucune : crée-en une.")},
    ]
    return {"points": points, "pret": all(p["etat"] == "ok" for p in points)}
