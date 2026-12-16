"""Mémoire SQLite : une offre déjà vue n'est jamais retraitée, et chaque recherche est journalisée.

Un seul fichier (code/donnees/offres.db, hors git), chiffré avec SQLCipher (AES-256, même interface que sqlite3) :
la clé est dérivée de la clé maîtresse du trousseau (app/securite.py). Une base en clair d'une ancienne version
est chiffrée automatiquement à la première ouverture.
"""

import json
import os
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlite3

from app.offres import Entreprise, Offre
from app.profil import DONNEES

CHEMIN_BASE = DONNEES / "offres.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS offres (
    id TEXT PRIMARY KEY,
    empreinte TEXT NOT NULL,
    source TEXT, titre TEXT, entreprise TEXT, ville TEXT, contrat TEXT, url TEXT,
    distance_km REAL, date_publication TEXT, debut TEXT,
    description TEXT, description_courte TEXT,
    statut TEXT NOT NULL,      -- ecartee_prefiltre / a_juger (puis, à l'étape 5 : retenue, ecartee, gardee...)
    raison TEXT,               -- une ligne : jamais d'exclusion silencieuse
    score INTEGER,
    vue_le TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_empreinte ON offres(empreinte);
-- Catégorie à part : entreprises pour candidatures spontanées (jamais mélangées aux offres)
CREATE TABLE IF NOT EXISTS entreprises (
    id TEXT PRIMARY KEY,       -- siret:<SIRET>
    source TEXT, nom TEXT, adresse TEXT, url TEXT, activite TEXT, taille TEXT, site TEXT,
    distance_km REAL,
    statut TEXT NOT NULL,      -- a_trier / ecartee_prefiltre (puis gardee, rejetee...)
    raison TEXT,
    vue_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    parametres TEXT,
    vues INTEGER, deja_connues INTEGER, ecartees_prefiltre INTEGER, nouvelles INTEGER,
    erreurs TEXT
);
-- Historique de tes choix de tri : permet d'annuler le dernier
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cible TEXT NOT NULL, categorie TEXT NOT NULL,   -- offre / entreprise
    ancien_statut TEXT, nouveau_statut TEXT, date TEXT NOT NULL
);
-- Candidatures envoyées : saisies et mises à jour par toi, jamais automatiquement
CREATE TABLE IF NOT EXISTS suivi (
    id TEXT PRIMARY KEY,
    entreprise TEXT, poste TEXT, date_envoi TEXT,
    etat TEXT NOT NULL DEFAULT 'envoyee',     -- envoyee / relancee / entretien / cloturee
    reponse TEXT NOT NULL DEFAULT 'aucune',   -- aucune / positive / negative
    contrat TEXT, type TEXT,
    dossier TEXT                              -- dossier d'origine, s'il y en a un
);
-- Journal de l'entonnoir : jugées, retenues, gardées, dossiers créés, dossiers générés...
CREATE TABLE IF NOT EXISTS evenements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL, type TEXT NOT NULL, nombre INTEGER NOT NULL
);
"""

# Colonnes ajoutées après la première version : ajoutées aux bases existantes sans rien perdre.
COLONNES_AJOUTEES = {
    "executions": {"entreprises_nouvelles": "INTEGER DEFAULT 0"},
    "offres": {"niveau_requis": "TEXT", "juge_le": "TEXT", "dossier": "TEXT", "verifie_le": "TEXT", "cle_doublon": "TEXT",
               "explication": "TEXT"},
    "entreprises": {"dossier": "TEXT", "argumentaire": "TEXT", "poste_vise": "TEXT", "canal": "TEXT",
                    "priorite": "INTEGER"},
}
TABLES = {"offre": "offres", "entreprise": "entreprises"}


_migration = threading.Lock()
EN_CLAIR = b"SQLite format 3\x00"  # début de tout fichier SQLite non chiffré


def _ouvrir(chemin: Path) -> sqlite3.Connection:
    from app.securite import cle_base

    connexion = sqlite3.connect(chemin, timeout=30)
    connexion.execute(f'PRAGMA key = "{cle_base()}"')  # sans la bonne clé, le fichier n'est que du bruit
    return connexion


def chiffrer_base_existante(chemin: Path) -> bool:
    """Migration : chiffre une base en clair (ancienne version). Vérifie la copie avant de remplacer l'original."""
    from app.securite import cle_base

    with _migration:
        if not chemin.exists() or not chemin.read_bytes()[:16].startswith(EN_CLAIR):
            return False
        provisoire = chemin.with_name(chemin.name + ".chiffree.tmp")
        provisoire.unlink(missing_ok=True)
        claire = sqlite3.connect(chemin)
        tables = [t for (t,) in claire.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        comptes = {t: claire.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        claire.execute(f"ATTACH DATABASE ? AS chiffree KEY \"{cle_base()}\"", (str(provisoire),))
        claire.execute("SELECT sqlcipher_export('chiffree')")
        claire.execute("DETACH DATABASE chiffree")
        claire.close()
        verif = _ouvrir(provisoire)
        identique = all(verif.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] == n for t, n in comptes.items())
        verif.close()
        if not identique:
            provisoire.unlink()
            raise RuntimeError("Chiffrement de la base : la copie ne correspond pas, l'original est gardé.")
        os.chmod(provisoire, 0o600)
        os.replace(provisoire, chemin)
        return True


class Memoire:
    def __init__(self, chemin: Path | None = None):
        chemin = Path(chemin or CHEMIN_BASE)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chiffrer_base_existante(chemin)
        self.connexion = _ouvrir(chemin)
        self.connexion.row_factory = sqlite3.Row
        self.connexion.executescript(SCHEMA)
        self._mettre_a_niveau()
        self.connexion.execute("CREATE INDEX IF NOT EXISTS idx_cle_doublon ON offres(cle_doublon)")

    def _mettre_a_niveau(self) -> None:
        """Ajoute les colonnes apparues après la création d'une base existante, sans rien perdre."""
        for table, ajouts in COLONNES_AJOUTEES.items():
            colonnes = {ligne[1] for ligne in self.connexion.execute(f"PRAGMA table_info({table})")}
            for nom, definition in ajouts.items():
                if nom not in colonnes:
                    try:
                        with self.connexion:
                            self.connexion.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
                    except sqlite3.OperationalError as e:  # ajoutée entre-temps par une autre requête (premier lancement)
                        if "duplicate column" not in str(e):
                            raise

    # --- Outils communs aux deux catégories (offres / entreprises) ---

    def ligne(self, categorie: str, id_: str) -> sqlite3.Row | None:
        return self.connexion.execute(f"SELECT * FROM {TABLES[categorie]} WHERE id = ?", (id_,)).fetchone()

    def modifier(self, categorie: str, id_: str, **champs) -> None:
        affectations = ", ".join(f"{nom} = ?" for nom in champs)
        with self.connexion:
            self.connexion.execute(f"UPDATE {TABLES[categorie]} SET {affectations} WHERE id = ?", (*champs.values(), id_))

    def noter(self, type_: str, nombre: int) -> None:
        """Journal de l'entonnoir (CLAUDE.md : mesurer ce que ça coûte réellement)."""
        if nombre:
            with self.connexion:
                self.connexion.execute("INSERT INTO evenements (date, type, nombre) VALUES (?, ?, ?)",
                                       (datetime.now().isoformat(timespec="seconds"), type_, nombre))

    def compte_du_jour(self, type_: str) -> int:
        aujourd_hui = datetime.now().date().isoformat()
        ligne = self.connexion.execute(
            "SELECT COALESCE(SUM(nombre), 0) FROM evenements WHERE type = ? AND date LIKE ?", (type_, f"{aujourd_hui}%")
        ).fetchone()
        return ligne[0]

    def bilan(self) -> dict[str, int]:
        """Total par type depuis le début : vues, jugées, retenues, gardées, rédigées..."""
        lignes = self.connexion.execute("SELECT type, SUM(nombre) FROM evenements GROUP BY type").fetchall()
        return {type_: total for type_, total in lignes}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.connexion.close()

    def deja_vue(self, offre: Offre) -> bool:
        ligne = self.connexion.execute(
            "SELECT 1 FROM offres WHERE id = ? OR empreinte = ? LIMIT 1", (offre.id, offre.empreinte)
        ).fetchone()
        return ligne is not None

    def doublon(self, offre: Offre) -> str | None:
        """Le site où cette même offre a déjà été vue (autre identifiant, autre texte), ou None."""
        if not offre.cle_doublon:
            return None
        ligne = self.connexion.execute("SELECT source FROM offres WHERE cle_doublon = ? AND id != ? LIMIT 1",
                                       (offre.cle_doublon, offre.id)).fetchone()
        return ligne["source"] if ligne else None

    def enregistrer(self, offre: Offre, statut: str, raison: str = "") -> None:
        with self.connexion:
            self.connexion.execute(
                "INSERT OR IGNORE INTO offres (id, empreinte, source, titre, entreprise, ville, contrat, url, distance_km,"
                " date_publication, debut, description, description_courte, statut, raison, vue_le, cle_doublon)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (offre.id, offre.empreinte, offre.source, offre.titre, offre.entreprise, offre.ville, offre.contrat,
                 offre.url, offre.distance_km,
                 offre.date_publication.isoformat() if offre.date_publication else None, offre.debut,
                 offre.description, offre.description_courte, statut, raison, datetime.now().isoformat(timespec="seconds"),
                 offre.cle_doublon),
            )

    def entreprise_deja_vue(self, entreprise: Entreprise) -> bool:
        return self.connexion.execute("SELECT 1 FROM entreprises WHERE id = ?", (entreprise.id,)).fetchone() is not None

    def enregistrer_entreprise(self, entreprise: Entreprise, statut: str, raison: str = "") -> None:
        e = entreprise
        with self.connexion:
            self.connexion.execute(
                "INSERT OR IGNORE INTO entreprises (id, source, nom, adresse, url, activite, taille, site, distance_km,"
                " statut, raison, vue_le, argumentaire, poste_vise, canal, priorite)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (e.id, e.source, e.nom, e.adresse, e.url, e.activite, e.taille, e.site, e.distance_km, statut, raison,
                 datetime.now().isoformat(timespec="seconds"), e.argumentaire, e.poste_vise, e.canal, e.priorite),
            )

    def entreprises(self, statut: str) -> list[sqlite3.Row]:
        """Pour l'interface : la liste « candidatures spontanées », de la plus proche à la plus lointaine."""
        return self.connexion.execute(
            "SELECT * FROM entreprises WHERE statut = ? ORDER BY priorite IS NULL, priorite, distance_km", (statut,)
        ).fetchall()

    def entreprise(self, id_: str) -> sqlite3.Row | None:
        return self.connexion.execute("SELECT * FROM entreprises WHERE id = ?", (id_,)).fetchone()

    def journaliser(self, parametres: dict, vues: int, deja_connues: int, ecartees: int, nouvelles: int,
                    erreurs: list[str], entreprises_nouvelles: int = 0) -> None:
        with self.connexion:
            self.connexion.execute(
                "INSERT INTO executions (date, parametres, vues, deja_connues, ecartees_prefiltre, nouvelles, erreurs,"
                " entreprises_nouvelles) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), json.dumps(parametres, ensure_ascii=False),
                 vues, deja_connues, ecartees, nouvelles, json.dumps(erreurs, ensure_ascii=False), entreprises_nouvelles),
            )

    def offres(self, statut: str) -> list[sqlite3.Row]:
        """Pour l'interface : par exemple toutes les offres écartées avec leur raison."""
        with closing(self.connexion.execute("SELECT * FROM offres WHERE statut = ? ORDER BY vue_le DESC", (statut,))) as c:
            return c.fetchall()

    def executions(self) -> list[sqlite3.Row]:
        return self.connexion.execute("SELECT * FROM executions ORDER BY id").fetchall()
