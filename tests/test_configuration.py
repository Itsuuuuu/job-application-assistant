"""Configuration en un bouton : clé de recherche, profil sans YAML (formulaire et brouillon IA), modèles de CV."""

import shutil
from pathlib import Path

import pytest
import yaml

from app import profil as module_profil
from app import profil_assistant
from app.cv_modele import chrome_disponible
from app.securite import lire_texte
from app.serveur import app

FIXTURE = Path(__file__).parent / "profil_test.yaml"


@pytest.fixture
def client():
    return app.test_client()


@pytest.fixture
def profil_modifiable(tmp_path, monkeypatch):
    """Copie du profil de test, pour pouvoir l'écrire sans toucher au fichier d'origine."""
    chemin = tmp_path / "mes_documents" / ".profil" / "profil.yaml"
    chemin.parent.mkdir(parents=True)
    shutil.copy(FIXTURE, chemin)
    monkeypatch.setattr(module_profil, "CHEMIN_PROFIL", chemin)
    return chemin


def _ok(reponse, code=200):
    assert reponse.status_code == code, reponse.get_json()
    return reponse.get_json()


def test_liste_des_etapes(client, profil_modifiable):
    etat = _ok(client.get("/api/configuration"))
    par_id = {e["id"]: e for e in etat["etapes"]}
    assert list(par_id) == ["profil", "cle_lba", "ia", "navigateur", "modele_cv"]
    assert par_id["cle_lba"]["etat"] == "a_faire" and par_id["cle_lba"]["lien"].startswith("https://")
    assert etat["pret"] is False and etat["ia_automatique"] is False


def test_cle_testee_puis_enregistree(client, tmp_path, monkeypatch):
    from app import configuration

    monkeypatch.setattr("app.sources.la_bonne_alternance.tester",
                        lambda cles: (cles["LBA_API_KEY"].startswith("bonne"), "Clé refusée : vérifie."))
    assert "en entier" in _ok(client.put("/api/configuration/cle-lba", json={"cle": "court"}), 400)["erreur"]
    assert "refusée" in _ok(client.put("/api/configuration/cle-lba", json={"cle": "mauvaise" + "x" * 30}), 400)["erreur"]
    _ok(client.put("/api/configuration/cle-lba", json={"cle": " bonne" + "x" * 30 + "\n"}))
    import keyring

    assert keyring.get_password("assistant-candidature-cles", "LBA_API_KEY") == "bonne" + "x" * 30  # au trousseau
    assert not (tmp_path / ".env").exists()  # jamais dans un fichier
    par_id = {e["id"]: e for e in _ok(client.get("/api/configuration"))["etapes"]}
    assert par_id["cle_lba"]["etat"] == "ok"


def test_formulaire_profil_et_resume_automatique(client, profil_modifiable):
    donnees = _ok(client.get("/api/profil"))["profil"]
    assert donnees["identite"]["nom"] == "Camille Test"
    donnees["identite"]["ville"] = "Nantes"
    _ok(client.put("/api/profil", json={"profil": donnees}))
    from app.securite import est_chiffre, lire_texte

    assert est_chiffre(profil_modifiable)  # sur le disque : chiffré, illisible sans la clé du trousseau
    assert yaml.safe_load(lire_texte(profil_modifiable))["identite"]["ville"] == "Nantes"
    assert est_chiffre(profil_modifiable.parent / "profil.precedent.yaml")  # l'ancien est gardé, chiffré aussi
    resume = lire_texte(profil_modifiable.parent / "resume_court.md")
    assert resume.startswith(profil_assistant.MARQUEUR_AUTO) and "autour de Nantes" in resume


def test_resume_ecrit_a_la_main_jamais_ecrase(client, profil_modifiable):
    (profil_modifiable.parent / "resume_court.md").write_text("Mon résumé à moi.", encoding="utf-8")
    _ok(client.put("/api/profil", json={"profil": _ok(client.get("/api/profil"))["profil"]}))
    assert lire_texte((profil_modifiable.parent / "resume_court.md")) == "Mon résumé à moi."


def test_profil_invalide_refuse(client, profil_modifiable):
    donnees = _ok(client.get("/api/profil"))["profil"]
    del donnees["identite"]["email"]
    assert "identite.email" in _ok(client.put("/api/profil", json={"profil": donnees}), 400)["erreur"]
    donnees["identite"]["email"] = "x@y.fr"
    donnees["identite"]["nom"] = "Prénom Nom"
    assert "prénom et ton nom" in _ok(client.put("/api/profil", json={"profil": donnees}), 400)["erreur"]


def test_brouillon_sans_document(client, profil_modifiable):
    assert "Ajoute ton CV" in _ok(client.post("/api/profil/brouillon"), 400)["erreur"]


def test_brouillon_copier_coller_puis_automatique(client, profil_modifiable, monkeypatch):
    texte_cv = "Alex Martin, Nantes. Développeur Python. Stage chez Exemple (2025) : API REST. " * 3
    _ok(client.post("/api/documents", content_type="multipart/form-data",
                    data={"categorie": "cv", "fichiers": [(__import__("io").BytesIO(texte_cv.encode()), "mon_cv.txt")]}))
    consigne = _ok(client.post("/api/profil/brouillon"))["consigne"]
    assert "profil.brouillon.yaml" in consigne and "ne les cherche pas" in consigne  # tout est recopié, masqué

    propose = yaml.safe_load(lire_texte(FIXTURE)) | {"hobbies": ["A_COMPLETER"]}
    appels = []

    def faux(message, modele):
        appels.append(message)
        return "```yaml\n" + yaml.safe_dump(propose, allow_unicode=True) + "```", {"entree": 1, "sortie": 1}

    monkeypatch.setattr("app.automatique.mode_automatique", lambda: True)
    monkeypatch.setattr("app.profil_assistant.lancer_claude", faux)
    brouillon = _ok(client.post("/api/profil/brouillon"))["brouillon"]
    assert brouillon["identite"]["nom"] == "Camille Test" and "Stage chez Exemple" in appels[0]
    assert yaml.safe_load(lire_texte(profil_modifiable))["hobbies"] == ["Musique"]  # rien d'écrasé
    assert _ok(client.get("/api/profil"))["brouillon"]["hobbies"] == ["A_COMPLETER"]  # gardé pour être relu


def test_brouillon_illisible_refuse():
    with pytest.raises(ValueError, match="illisible|incomplet"):
        profil_assistant.lire_brouillon("Désolé, je n'ai pas compris.")


def test_choix_du_modele_de_cv(client):
    modeles = _ok(client.get("/api/modeles-cv"))
    assert [m["id"] for m in modeles] == ["bandeau", "epure", "neutre"] and modeles[0]["choisi"]
    _ok(client.put("/api/modele-cv", json={"id": "epure"}))
    assert [m["choisi"] for m in _ok(client.get("/api/modeles-cv"))] == [False, True, False]
    assert _ok(client.put("/api/reglages", json={"seuil": 13}))["modele_cv"] == "epure"  # non écrasé par l'écran Réglages
    _ok(client.put("/api/modele-cv", json={"id": "inconnu"}), 400)


@pytest.mark.skipif(not chrome_disponible(), reason="aucun navigateur pour fabriquer le PDF")
def test_apercu_du_modele(client, profil_modifiable):
    reponse = client.get("/api/modeles-cv/epure/apercu")
    assert reponse.status_code == 200 and reponse.data[:4] == b"%PDF"


def test_profil_garde_l_ordre_des_champs(client):
    """Le formulaire suit l'ordre du fichier (nom avant e-mail), pas l'ordre alphabétique."""
    import json
    profil = json.loads(client.get("/api/profil").data, object_pairs_hook=list)[0][1]
    cles = [k for k, _ in profil]
    assert cles.index("identite") < cles.index("competences")
