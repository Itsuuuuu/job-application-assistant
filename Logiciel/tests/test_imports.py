"""Imports LinkedIn (archive .zip) et GitHub (API publique) dans le BROUILLON du profil, jamais directement. 0 token."""

import io
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml

from app import imports
from app import profil as module_profil
from app.profil_assistant import brouillon_enregistre
from app.securite import lire_texte

FIXTURE = Path(__file__).parent / "profil_test.yaml"


@pytest.fixture
def profil_copie(tmp_path, monkeypatch):
    chemin = tmp_path / "mes_documents" / ".profil" / "profil.yaml"
    chemin.parent.mkdir(parents=True)
    shutil.copy(FIXTURE, chemin)
    monkeypatch.setattr(module_profil, "CHEMIN_PROFIL", chemin)
    return chemin


def archive_linkedin() -> bytes:
    fichiers = {
        "Basic_LinkedInDataExport/Profile.csv": "First Name,Last Name,Headline\nCamille,Test,Étudiante\n",
        "Basic_LinkedInDataExport/Email Addresses.csv": "Email Address,Confirmed,Primary\ncamille@exemple.fr,Yes,Yes\n",
        "Basic_LinkedInDataExport/Positions.csv": (
            "Company Name,Title,Description,Location,Started On,Finished On\n"
            "Mairie Exemple,Technicien support,\"Installation de postes\n• Support utilisateurs\",Le Havre,Feb 2023,Apr 2023\n"
            "Port Numérique,Stagiaire réseau,,Le Havre,Sep 2024,\n"),
        "Basic_LinkedInDataExport/Education.csv": "School Name,Start Date,End Date,Notes,Degree Name,Activities\n"
                                                  "Lycée Exemple,2022,2024,,BTS SIO,\n",
        "Basic_LinkedInDataExport/Skills.csv": "Name\nLinux\nPython\nWireshark\n",
        "Basic_LinkedInDataExport/Languages.csv": "Name,Proficiency\nAnglais,Professional working proficiency\nEspagnol,\n",
        "Basic_LinkedInDataExport/Projects.csv": ("Notes:\nCe fichier contient vos projets.\n\n"
                                                  "Title,Description,Url,Started On,Finished On\n"
                                                  "Serveur maison,Un serveur Linux durci,https://exemple.fr/p,,\n"),
    }
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom, texte in fichiers.items():
            z.writestr(nom, texte)
    return tampon.getvalue()


def test_archive_linkedin_lue():
    lu = imports.lire_linkedin(archive_linkedin())
    assert lu["identite"] == {"nom": "Camille Test", "email": "camille@exemple.fr", "telephone": ""}
    assert lu["experiences"][0] == {"id": "linkedin", "titre": "Technicien support - Mairie Exemple",
                                    "periode": "févr. 2023 - avr. 2023",
                                    "missions": ["Installation de postes", "Support utilisateurs"]}
    assert lu["experiences"][1]["periode"] == "sept. 2024 - aujourd’hui"
    assert lu["experiences"][1]["missions"] == "A_COMPLETER"  # rien d'écrit : rien d'inventé
    assert lu["formation"] == [{"ecole": "Lycée Exemple", "diplome": "BTS SIO", "periode": "2022 - 2024"}]
    assert lu["langues"] == [{"langue": "Anglais", "niveau": "professionnel"}, {"langue": "Espagnol", "niveau": "A_COMPLETER"}]
    assert lu["projets"][0]["nom"] == "Serveur maison" and lu["projets"][0]["lien"] == "https://exemple.fr/p"  # notes sautées
    assert lu["competences"] == {"linkedin": ["Linux", "Python", "Wireshark"]}


def test_pas_une_archive_linkedin():
    with pytest.raises(ValueError, match="archive .zip"):
        imports.lire_linkedin(b"pas un zip")


def test_import_dans_le_brouillon_sans_doublon_ni_ecraser(profil_copie):
    avant = lire_texte(profil_copie)
    compte = imports.importer_linkedin(archive_linkedin())
    assert lire_texte(profil_copie) == avant  # le profil n'est jamais modifié directement
    brouillon = brouillon_enregistre()  # brouillon valide (relu par le même contrôle que celui préparé par l'IA)
    assert brouillon["identite"]["nom"] == "Camille Test"  # déjà rempli : gardé
    assert "Technicien support - Mairie Exemple" in [e["titre"] for e in brouillon["experiences"]]
    deja = {c.lower() for liste in yaml.safe_load(avant)["competences"].values() if isinstance(liste, list) for c in liste}
    assert all(c.lower() not in deja for c in brouillon["competences"].get("linkedin", []))  # pas de doublon
    assert compte["expériences"] == 2
    assert imports.importer_linkedin(archive_linkedin()) == {}  # deuxième import : rien de nouveau
    ids = [e["id"] for e in brouillon["experiences"]]
    assert len(ids) == len(set(ids))


def test_github(profil_copie, monkeypatch):
    class Reponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return [{"name": "meteo", "description": "Appli météo en Python", "html_url": "https://github.com/cam/meteo",
                     "language": "Python", "fork": False},
                    {"name": "copie", "description": "", "html_url": "x", "language": "C", "fork": True},
                    {"name": "vide", "description": None, "html_url": "https://github.com/cam/vide", "language": "Go"}]

    appels = []
    monkeypatch.setattr(imports.requests, "get", lambda url, **o: appels.append(url) or Reponse())
    compte = imports.importer_github("https://github.com/cam/")
    assert appels == ["https://api.github.com/users/cam/repos"]
    projets = {p["nom"]: p for p in brouillon_enregistre()["projets"]}
    assert projets["meteo"]["faits"] == ["Appli météo en Python"] and "copie" not in projets  # forks exclus
    assert projets["vide"]["faits"] == ["A_COMPLETER"]
    assert compte["projets"] == 2
    with pytest.raises(ValueError, match="invalide"):
        imports.importer_github("pas un nom !")


def test_accueil_premiere_utilisation():
    from app.serveur import app

    client = app.test_client()
    assert client.get("/api/accueil").get_json() == {"afficher": True}
    client.post("/api/accueil/fini")
    assert client.get("/api/accueil").get_json() == {"afficher": False}
