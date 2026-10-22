"""Sécurité des données : chiffrement AES-256-GCM, base SQLCipher, droits, sauvegardes, serveur. Faux trousseau (conftest)."""

import os
import sqlite3
import stat
import subprocess
import zipfile
from pathlib import Path

import pytest

from app import securite
from app.memoire import Memoire
from app.securite import ErreurChiffrement

RACINE = Path(__file__).resolve().parent.parent


@pytest.fixture
def profil_isole(tmp_path, monkeypatch):
    chemin = tmp_path / "mes_documents" / ".profil" / "profil.yaml"
    chemin.parent.mkdir(parents=True)
    monkeypatch.setattr("app.profil.CHEMIN_PROFIL", chemin)
    return chemin


def test_aller_retour_et_fichier_illisible_sans_la_cle(tmp_path):
    chemin = tmp_path / "secret.yaml"
    securite.ecrire_texte(chemin, "téléphone: 06 00 00 00 00")
    brut = chemin.read_bytes()
    assert brut.startswith(securite.ENTETE) and b"06 00" not in brut
    assert securite.lire_texte(chemin) == "téléphone: 06 00 00 00 00"
    assert stat.S_IMODE(chemin.stat().st_mode) == 0o600
    securite.ecrire_texte(chemin, "téléphone: 06 00 00 00 00")
    assert chemin.read_bytes() != brut  # nonce neuf à chaque écriture : deux chiffrés identiques ne se ressemblent pas
    securite.oublier_cache()
    import keyring

    keyring.delete_password(securite.SERVICE, securite.COMPTE)  # autre ordinateur, autre clé
    with pytest.raises(ErreurChiffrement):
        securite.lire_texte(chemin)


def test_modification_detectee(tmp_path):
    chemin = tmp_path / "secret.yaml"
    securite.ecrire_texte(chemin, "nom: Camille Test")
    brut = bytearray(chemin.read_bytes())
    brut[-1] ^= 1  # un seul bit changé
    chemin.write_bytes(bytes(brut))
    with pytest.raises(ErreurChiffrement, match="modifié"):
        securite.lire_texte(chemin)


def test_cles_derivees_distinctes_et_cle_maitresse_dans_le_trousseau():
    import keyring

    assert keyring.get_password(securite.SERVICE, securite.COMPTE) is None
    securite.cle_maitresse()
    assert len(keyring.get_password(securite.SERVICE, securite.COMPTE)) == 44
    assert securite._derivee("fichiers") != securite._derivee("base") != securite.cle_maitresse()


def test_ancien_profil_en_clair_chiffre_au_demarrage(profil_isole):
    profil_isole.write_text("nom: Camille Test\n", encoding="utf-8")
    assert securite.chiffrer_existants() == ["profil.yaml"]
    assert securite.est_chiffre(profil_isole) and securite.lire_texte(profil_isole) == "nom: Camille Test\n"
    assert securite.chiffrer_existants() == []  # déjà fait


def test_base_chiffree_et_ancienne_base_migree(tmp_path):
    ancienne = tmp_path / "offres.db"
    with sqlite3.connect(ancienne) as c:  # base d'une ancienne version, en clair
        c.execute("CREATE TABLE notes (texte TEXT)")
        c.execute("INSERT INTO notes VALUES ('Safran, stage développeur')")
    with Memoire(ancienne) as m:
        assert m.connexion.execute("SELECT texte FROM notes").fetchone()[0] == "Safran, stage développeur"
    brut = ancienne.read_bytes()
    assert not brut.startswith(b"SQLite format 3") and b"Safran" not in brut
    assert stat.S_IMODE(ancienne.stat().st_mode) == 0o600
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(ancienne).execute("SELECT * FROM notes").fetchall()  # SQLite ordinaire : illisible


@pytest.mark.skipif(os.name == "nt", reason="droits Unix")
def test_droits_resserres(tmp_path):
    dossier = tmp_path / "mes_documents" / "cv"
    dossier.mkdir(parents=True)
    (dossier / "cv.pdf").write_bytes(b"%PDF")
    os.chmod(dossier, 0o755)
    os.chmod(dossier / "cv.pdf", 0o644)
    assert securite.durcir_droits() >= 2
    assert stat.S_IMODE(dossier.stat().st_mode) == 0o700
    assert stat.S_IMODE((dossier / "cv.pdf").stat().st_mode) == 0o600
    assert securite.durcir_droits() == 0


def test_sauvegarde_chiffree_puis_restauree(tmp_path):
    cv = tmp_path / "mes_documents" / "cv" / "cv.pdf"
    cv.parent.mkdir(parents=True)
    cv.write_bytes(b"%PDF-1.7 Camille Test")
    archive = securite.creer_sauvegarde()
    assert archive.parent == tmp_path / "sauvegardes" and archive.suffix == ".sauvegarde"
    assert securite.est_chiffre(archive) and b"Camille" not in archive.read_bytes()
    assert securite.restaurer_sauvegarde(archive, tmp_path / "restaure") == 1
    assert (tmp_path / "restaure" / "mes_documents" / "cv" / "cv.pdf").read_bytes() == b"%PDF-1.7 Camille Test"


def test_sauvegarde_lue_ailleurs_avec_la_cle_de_secours(tmp_path):
    import keyring

    (tmp_path / "donnees").mkdir()
    (tmp_path / "donnees" / "reglages.yaml").write_text("plafond: 20\n")
    archive = securite.creer_sauvegarde()
    secours = securite.cle_de_secours()
    keyring.delete_password(securite.SERVICE, securite.COMPTE)  # nouvel ordinateur : trousseau vide
    securite.oublier_cache()
    assert securite.restaurer_sauvegarde(archive, tmp_path / "ailleurs", cle_secours=secours) == 1
    securite.installer_cle_de_secours(secours)  # avant tout lancement : sinon une nouvelle clé serait déjà créée
    assert securite.cle_de_secours() == secours
    assert securite.restaurer_sauvegarde(archive, tmp_path / "encore") == 1  # le trousseau suffit désormais
    with pytest.raises(ErreurChiffrement, match="invalide"):
        securite.installer_cle_de_secours("trop-courte")


def test_cle_de_secours_ne_remplace_jamais_une_autre_cle():
    securite.cle_maitresse()
    autre = "A" * 43 + "="
    with pytest.raises(ErreurChiffrement, match="ne la remplace pas"):
        securite.installer_cle_de_secours(autre)


def test_archive_piegee_refusee(tmp_path):
    import io

    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("../../evasion.txt", "hors du dossier")
    piege = tmp_path / "piege.sauvegarde"
    piege.write_bytes(securite.chiffrer(tampon.getvalue()))
    with pytest.raises(ErreurChiffrement, match="Chemin refusé"):
        securite.restaurer_sauvegarde(piege, tmp_path / "restaure")
    assert not (tmp_path.parent / "evasion.txt").exists()


def test_dossier_synchronise(tmp_path, monkeypatch):
    maison = tmp_path / "maison"
    (maison / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: maison)
    assert securite.dossier_synchronise(maison / "Desktop" / "logiciel_cv") == "iCloud (Bureau et Documents)"
    assert securite.dossier_synchronise(maison / "Projets" / "logiciel_cv") is None
    assert securite.dossier_synchronise(maison / "Library" / "CloudStorage" / "OneDrive-Perso" / "x") == "un service de nuage"


def test_bilan(tmp_path, monkeypatch, profil_isole):
    monkeypatch.setattr(securite, "disque_chiffre", lambda: True)
    monkeypatch.setattr(securite, "dossier_synchronise", lambda: None)
    securite.ecrire_texte(profil_isole, "nom: Camille Test")
    etats = {p["id"]: p["etat"] for p in securite.bilan()["points"]}
    assert etats == {"disque": "ok", "chiffrement": "ok", "nuage": "ok", "droits": etats["droits"], "secrets": "ok",
                     "sauvegarde": "attention"}
    (tmp_path / ".env").write_text("LBA_API_KEY=abc")
    profil_isole.write_text("nom: Camille Test")  # repassé en clair
    etats = {p["id"]: p["etat"] for p in securite.bilan()["points"]}
    assert etats["secrets"] == etats["chiffrement"] == "attention"


# --- Serveur ----------------------------------------------------------------------

@pytest.fixture
def client():
    from app.serveur import app

    return app.test_client()


def test_en_tetes_de_securite(client):
    r = client.get("/")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "connect-src 'self'" in csp and "frame-ancestors 'self'" in csp
    assert "http" not in csp  # aucun site extérieur autorisé
    assert client.get("/api/reglages").headers["Cache-Control"] == "no-store"


def test_dns_rebinding_bloque(client):
    assert client.get("/api/reglages", headers={"Host": "attaquant.example"}).status_code == 403
    assert client.get("/api/reglages", headers={"Host": "127.0.0.1:8000"}).status_code == 200
    assert client.get("/api/reglages", headers={"Host": "localhost:8000"}).status_code == 200


def test_origine_null_refusee(client):
    # « null » : page ouverte depuis un fichier ou une iframe isolée, jamais l'interface
    assert client.post("/api/securite/sauvegarde", headers={"Origin": "null"}).status_code == 403


def test_erreur_interne_sans_detail(client, monkeypatch):
    def plante():
        raise RuntimeError("/Users/camille/secret.txt introuvable")

    monkeypatch.setattr(securite, "bilan", plante)
    r = client.get("/api/securite")
    assert r.status_code == 500 and "secret" not in r.get_json()["erreur"]


def test_bibliotheques_servies_localement(client):
    r = client.get("/vendor/react-18.3.1-react.production.min.js")
    assert r.status_code == 200 and b"React" in r.data[:2000]
    page = client.get("/").data.decode()
    assert "./vendor/babel-standalone-7.29.0-babel.min.js" in page


def test_routes_securite(client, monkeypatch):
    monkeypatch.setattr(securite, "disque_chiffre", lambda: True)
    assert {p["id"] for p in client.get("/api/securite").get_json()["points"]} >= {"disque", "chiffrement", "sauvegarde"}
    r = client.post("/api/securite/sauvegarde").get_json()
    assert r["message"].startswith("Sauvegarde chiffrée créée") and r["bilan"]["points"][-1]["etat"] == "ok"
    assert client.post("/api/securite/cle-de-secours").get_json()["cle"] == securite.cle_de_secours()


# --- Aucun secret ni donnée personnelle dans git -----------------------------------------------

SECRETS = {
    "clé privée": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "jeton JWT": r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.",
    "clé d'API (AWS, GitHub, Google, Slack, OpenAI, Anthropic)":
        r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36}|AIza[0-9A-Za-z_-]{35}|xox[abpr]-[0-9A-Za-z-]{10,}|sk-(ant-)?[A-Za-z0-9_-]{20,}",
    "variable de clé remplie": r"(?m)^(LBA_API_KEY|FT_CLIENT_SECRET|ADZUNA_APP_KEY)\s*=\s*\S{8,}",
    "numéro de téléphone": r"(?<![\d.])0[67](?:[ .]?\d{2}){4}(?![\d.])",
}
AUTORISES = ("00 00 00 00", "12 34 56 78", "07 00 00 00")


def test_aucun_secret_ni_donnee_personnelle_dans_git():
    import re

    suivis = subprocess.run(["git", "ls-files"], cwd=RACINE, capture_output=True, text=True, check=True).stdout.split()
    trouves = []
    for nom in suivis:
        chemin = RACINE / nom
        if "vendor/" in nom or not chemin.is_file() or chemin.stat().st_size > 2_000_000:
            continue
        try:
            texte = chemin.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for quoi, motif in SECRETS.items():
            for m in re.finditer(motif, texte):
                if not any(a in m.group(0) for a in AUTORISES):
                    trouves.append(f"{nom} : {quoi} ({m.group(0)[:12]}…)")
    assert trouves == []
