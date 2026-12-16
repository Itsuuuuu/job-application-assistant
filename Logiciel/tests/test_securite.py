"""Sécurité des données : chiffrement AES-256-GCM, base SQLCipher, droits, sauvegardes, serveur. Faux trousseau (conftest)."""

import io
import os
import sqlite3
import stat
import subprocess
import zipfile
from pathlib import Path

import pytest

from app import securite
from app.dossier import fichier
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


# --- Tout ce que l'app écrit est chiffré (candidatures, PDF compris, documents) ------------------

def test_dossier_entierement_chiffre_et_pdf_lisible_dans_l_app(dossier_pret, monkeypatch):
    import io

    from pypdf import PdfReader

    from app.dossier import generer_documents
    from app.serveur import app

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    generer_documents(dossier_pret)
    fichiers = [f for f in dossier_pret.rglob("*") if f.is_file()]
    assert {f.name for f in fichiers} >= {"cv.pdf", "cv_ats.pdf", "lettre.pdf", "mail.txt", "offre.txt", "extraits_profil.yaml"}
    en_clair = [f.name for f in fichiers if not securite.est_chiffre(f) and f.name != "contenu.yaml"]
    assert en_clair == []  # contenu.yaml aussi, une fois relu par l'app (voir le test du copier-coller)
    assert b"Camille" not in fichier_brut(dossier_pret / "cv_ats.pdf")
    assert PdfReader(io.BytesIO(securite.lire_octets(dossier_pret / "cv_ats.pdf"))).pages  # PDF valide une fois déchiffré
    monkeypatch.setattr("app.serveur._dossier", lambda id_: dossier_pret)
    r = app.test_client().get("/fichiers/x/cv_ats.pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF") and r.headers["Cache-Control"] == "no-store"


def fichier_brut(chemin):
    return Path(chemin).read_bytes()


def test_export_des_pdf_sur_ton_clic(dossier_pret, tmp_path, monkeypatch):
    from app.dossier import exporter_pdf, generer_documents

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    generer_documents(dossier_pret)
    destination, noms = exporter_pdf(dossier_pret)
    assert destination.parent == tmp_path / "Telechargements" and noms == ["cv.pdf", "cv_ats.pdf", "lettre.pdf"]
    assert all((destination / n).read_bytes().startswith(b"%PDF") for n in noms)


def test_cv_et_lettre_en_un_seul_pdf_ats_a_part(dossier_pret, tmp_path, monkeypatch, profil):
    import yaml
    from pypdf import PdfReader

    from app.dossier import exporter_fusion, generer_documents

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    generer_documents(dossier_pret, profil=profil)
    destination, noms = exporter_fusion(dossier_pret, profil)
    entreprise = yaml.safe_load(securite.lire_texte(fichier(dossier_pret, "infos.yaml")))["entreprise"]
    assert noms[0].startswith("Camille_Test_CV_et_lettre") and noms[1].startswith("Camille_Test_CV_ATS")
    assert entreprise.split()[0] in noms[0]
    cv, lettre = (len(PdfReader(io.BytesIO(securite.lire_octets(fichier(dossier_pret, n)))).pages) for n in ("cv.pdf", "lettre.pdf"))
    assert len(PdfReader(destination / noms[0]).pages) == cv + lettre
    assert (destination / noms[1]).read_bytes() == securite.lire_octets(fichier(dossier_pret, "cv_ats.pdf"))


def test_ancien_dossier_en_clair_chiffre_au_demarrage_sans_paraitre_modifie(tmp_path):
    lettre = tmp_path / "candidatures" / "offres" / "2026-10-01_acme_stage" / ".travail" / "lettre.md"
    lettre.parent.mkdir(parents=True)
    lettre.write_text("Camille Test, 00 00 00 00 00")
    os.utime(lettre, (1_700_000_000, 1_700_000_000))
    document = tmp_path / "mes_documents" / "diplomes" / "bts.pdf"
    document.parent.mkdir(parents=True)
    document.write_bytes(b"%PDF diplome")
    assert {"lettre.md", "bts.pdf"} <= set(securite.chiffrer_existants())
    assert securite.est_chiffre(lettre) and securite.est_chiffre(document)
    assert lettre.stat().st_mtime == 1_700_000_000  # « modifié à la main » ne se déclenche pas
    assert securite.lire_texte(lettre) == "Camille Test, 00 00 00 00 00"


def test_document_ajoute_chiffre_et_toujours_lisible(tmp_path):
    from app import documents

    texte = "Je vise un poste en administration réseaux et cybersécurité, en alternance, au Havre."
    d = documents.ajouter("objectif.txt", texte.encode(), "objectif")
    chemin = tmp_path / "mes_documents" / "objectifs" / "objectif.txt"
    assert securite.est_chiffre(chemin) and d["taille"] == len(texte.encode())
    assert documents.texte(d["id"]) == texte


# --- L'IA ne voit jamais qui tu es (pseudonymisation) ---------------------------------------------

def test_masque_aller_retour(profil):
    from app.masque import demasquer, masquer

    texte = ("Camille Test (TEST), Testville. camille@exemple.test 00 00 00 00 00 https://github.com/camille-test. "
             "Contact RH : rh@acme.fr, 02 35 00 11 22.")
    masque, table = masquer(texte, profil)
    for secret in ("Camille", "Test", "Testville", "camille@exemple.test", "00 00", "github.com/camille", "rh@acme.fr", "02 35"):
        assert secret not in masque
    assert "[CANDIDAT]" in masque and "[VILLE]" in masque and "[EMAIL_1]" in masque
    assert demasquer(masque, table) == texte
    assert masquer(texte, profil) == (masque, table)  # refait plus tard (copier-coller) : mêmes repères


def test_lancer_claude_n_envoie_jamais_l_identite(monkeypatch, profil):
    import json
    import subprocess

    from app import ia

    envoye = {}

    def faux_run(commande, input=None, **k):
        if commande[:3] == ["claude", "auth", "status"]:
            return subprocess.CompletedProcess(commande, 0, json.dumps({"loggedIn": True}), "")
        envoye["texte"] = input
        reponse = {"type": "result", "result": "Lettre signée [CANDIDAT], à [VILLE].", "usage": {}}
        return subprocess.CompletedProcess(commande, 0, json.dumps(reponse), "")

    monkeypatch.setattr("app.ia.shutil.which", lambda nom: "/usr/bin/claude")
    monkeypatch.setattr("app.ia.subprocess.run", faux_run)
    monkeypatch.setattr("app.masque._identite.__defaults__", (profil,))
    reponse, _ = ia.lancer_claude("Rédige pour Camille Test, de Testville (camille@exemple.test).")
    assert "Camille" not in envoye["texte"] and "Testville" not in envoye["texte"] and "@" not in envoye["texte"]
    assert reponse == "Lettre signée Camille Test, à Testville."  # remis en clair ici seulement


def test_copier_coller_masque_puis_remis_en_clair(dossier_pret, profil, monkeypatch):
    from app.dossier import fichier, generer_documents
    from app.redaction import consigne_copier_coller

    monkeypatch.setattr("app.masque._identite.__defaults__", (profil,))
    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    securite.ecrire_texte(fichier(dossier_pret, "offre.txt"), "Stage à Testville. Écrire à rh@acme.fr")
    message = consigne_copier_coller([dossier_pret])
    assert "Testville" not in message and "rh@acme.fr" not in message and "ne les cherche pas" in message
    contenu = fichier(dossier_pret, "contenu.yaml")  # écrit en clair par Claude Code, avec les repères
    contenu.write_text(contenu.read_text().replace("Camille Test", "[CANDIDAT]"))
    generer_documents(dossier_pret)
    assert "Camille Test" in securite.lire_texte(fichier(dossier_pret, "lettre.md"))
    assert securite.est_chiffre(contenu)  # rechiffré dès qu'il a été lu


def test_telecharger_cv_lettre_et_ats_ouvre_le_dossier(client, tmp_path, monkeypatch):
    import app.dossier
    import app.serveur

    ouverts, lances = [], []
    monkeypatch.setattr(app.serveur, "_dossier", lambda id_: tmp_path)
    monkeypatch.setattr(app.serveur, "exporter_fusion", lambda d: (tmp_path / "x", ["a_CV_et_lettre.pdf", "a_CV_ATS.pdf"]))
    monkeypatch.setattr(app.serveur, "montrer", ouverts.append)
    r = client.post("/api/dossiers/x/fusionner", json={}, headers={"Origin": "http://127.0.0.1:8000"})
    assert r.status_code == 200 and ouverts == [tmp_path / "x"] and "le dossier s'ouvre" in r.get_json()["message"]
    monkeypatch.setattr("subprocess.Popen", lambda commande, **o: lances.append(commande))
    app.dossier.montrer(tmp_path)
    assert lances and lances[0][-1] == str(tmp_path)  # jamais de shell : la commande et le chemin, séparés
