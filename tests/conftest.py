from pathlib import Path

import pytest
import yaml

from app.cv import Contenu, Fiche, Mail
from app.profil import charger_profil

OFFRE_FULLSTACK = "Stage développeur full stack : Angular, .NET, APIs, backend et cloud AWS."


@pytest.fixture(autouse=True)
def parametres_isoles(tmp_path, monkeypatch):
    """Les tests n'écrivent ni ne lisent jamais tes vrais paramètres de recherche."""
    monkeypatch.setattr("app.recherche.CHEMIN_PARAMETRES", tmp_path / "donnees" / "recherche.yaml")
    monkeypatch.setattr("app.memoire.CHEMIN_BASE", tmp_path / "donnees" / "offres.db")
    monkeypatch.setattr("app.reglages.CHEMIN_REGLAGES", tmp_path / "donnees" / "reglages.yaml")


@pytest.fixture
def profil():
    return charger_profil(Path(__file__).parent / "profil_test.yaml")


@pytest.fixture
def contenu():
    return Contenu(
        experiences=["normale", "secrete", "petit_boulot", "relationnel"],
        projets=["solo", "binome"],
        competences=["en_apprentissage", "developpement", "systemes"],
        ecarts=["Anglais courant demandé"],
        lettre="Madame, Monsieur,\n\nJe code en Python et j'utilise Git.\n\nCamille Test",
        fiche=Fiche(entreprise="Entreprise industrielle", missions=["Développer des outils internes"]),
        mail=Mail(objet="Candidature : stage full stack", corps="Madame, Monsieur,\nVeuillez trouver mon CV.\nCamille Test"),
    )


@pytest.fixture
def dossier_pret(tmp_path, profil, contenu):
    """Un dossier préparé où « Claude » a déjà écrit contenu.yaml."""
    from app.dossier import preparer_dossier

    dossier = preparer_dossier(OFFRE_FULLSTACK, "Entreprise Test", "Stage full stack", racine=tmp_path, profil=profil)
    (dossier / "contenu.yaml").write_text(yaml.safe_dump(contenu.model_dump(), allow_unicode=True), encoding="utf-8")
    return dossier
