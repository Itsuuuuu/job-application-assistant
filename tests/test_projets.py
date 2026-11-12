"""Base de projets mes_projets/ : un fichier chiffré par projet, choix des plus pertinents pour une offre (0 token)."""

import shutil
from pathlib import Path

import pytest
import yaml

from app import profil as module_profil
from app import profil_assistant, projets, securite
from app.dossier import extraits_profil
from app.profil import charger_profil

FIXTURE = Path(__file__).parent / "profil_test.yaml"


@pytest.fixture
def profil_modifiable(tmp_path, monkeypatch):
    chemin = tmp_path / "mes_documents" / ".profil" / "profil.yaml"
    chemin.parent.mkdir(parents=True)
    shutil.copy(FIXTURE, chemin)
    monkeypatch.setattr(module_profil, "CHEMIN_PROFIL", chemin)
    return chemin


def test_fichier_depose_a_la_main_lu_exemple_ignore_erreur_signalee(tmp_path):
    dossier = tmp_path / "mes_projets"
    dossier.mkdir()
    (dossier / "_exemple.yaml").write_text("nom: Exemple\nfaits: [x]\n")
    (dossier / "robot.yaml").write_text("nom: Robot suiveur\nfaits: [Capteurs et moteurs pilotés en C]\ntechnos: [C]\n")
    (dossier / "vide.yaml").write_text("nom: Sans faits\n")
    liste, problemes = projets.charger()
    assert [p["id"] for p in liste] == ["robot"]  # id = nom du fichier
    assert problemes == ["mes_projets/vide.yaml : il faut au moins « nom » et « faits »."]


def test_formulaire_du_profil_ecrit_la_base_chiffree(tmp_path, profil_modifiable):
    donnees = profil_assistant.lire()
    assert [p["id"] for p in donnees["projets"]] == ["solo", "binome", "cyber"]  # encore dans le profil (ancienne version)
    donnees["projets"] = donnees["projets"][:2] + [{"id": "web", "nom": "Site web", "angles": [], "faits": ["Fait web"]}]
    profil_assistant.enregistrer(donnees)
    fichiers = sorted(f.name for f in (tmp_path / "mes_projets").iterdir())
    assert fichiers == ["binome.yaml", "solo.yaml", "web.yaml"]
    assert all(securite.est_chiffre(tmp_path / "mes_projets" / f) for f in fichiers)
    assert "projets" not in yaml.safe_load(securite.lire_texte(profil_modifiable))  # une seule source : la base
    assert [p.id for p in charger_profil().projets] == ["binome", "solo", "web"]
    donnees = profil_assistant.lire()
    donnees["projets"] = [p for p in donnees["projets"] if p["id"] != "web"]  # supprimé dans le formulaire
    profil_assistant.enregistrer(donnees)
    assert not (tmp_path / "mes_projets" / "web.yaml").exists()


def test_migration_une_seule_fois(tmp_path, profil_modifiable):
    assert projets.migrer_du_profil() == 3
    assert projets.migrer_du_profil() == 0
    assert {p.id for p in charger_profil().projets} == {"solo", "binome", "cyber"}


def test_les_plus_pertinents_pour_l_offre():
    base = [{"id": "jeu", "nom": "Jeu vidéo", "faits": ["Moteur 2D en C++"], "technos": ["C++"]},
            {"id": "reseau", "nom": "Maquette réseau", "faits": ["VLAN et pare-feu pfSense"], "technos": ["Cisco", "pfSense"]},
            {"id": "api", "nom": "API de réservation", "faits": ["API REST et base PostgreSQL"], "technos": ["Python", "Flask"]}]
    offre = "Alternance administrateur réseau : Cisco, pare-feu, VLAN, un peu de Python apprécié."
    assert [p["id"] for p in projets.pertinents(base, offre, n=2)] == ["reseau", "api"]


def test_seuls_les_projets_pertinents_partent_vers_l_ia(profil_modifiable, monkeypatch):
    monkeypatch.setattr(projets, "MAX_PERTINENTS", 1)
    monkeypatch.setattr(projets.pertinents, "__defaults__", (1,))
    profil = charger_profil()
    extraits = extraits_profil(profil, [], texte_offre="Offre : Fait cyber, sécurité.")
    assert [p["id"] for p in extraits["projets"]] == ["cyber"]
    assert len(extraits_profil(profil, [])["projets"]) == 3  # sans offre : tous (comme avant)
