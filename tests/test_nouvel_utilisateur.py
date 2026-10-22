"""Le logiciel chez quelqu'un d'autre : aucun chemin, réglage ou valeur propre à un Mac ou à un profil."""

from pathlib import Path

import pytest
import yaml

from app import ia, profil as module_profil
from app.profil import MODELES, Profil, ProfilAbsent, charger_profil
from app.recherche import parametres_proposes
from app.securite import lire_texte


@pytest.fixture
def sans_profil(tmp_path, monkeypatch):
    chemin = tmp_path / "profil" / "profil.yaml"
    monkeypatch.setattr(module_profil, "CHEMIN_PROFIL", chemin)
    return chemin


def test_premier_lancement_copie_le_profil_modele(sans_profil):
    with pytest.raises(ProfilAbsent, match="Préparer mon profil"):
        charger_profil()
    assert sans_profil.exists() and (sans_profil.parent / "resume_court.md").exists()
    assert (module_profil.MES_DOCUMENTS / "A_REMPLIR_mes_informations.md").exists()
    assert (module_profil.MES_DOCUMENTS / "cv").is_dir()
    with pytest.raises(ProfilAbsent, match="contient encore les exemples"):
        charger_profil()


def test_le_profil_modele_est_valide_une_fois_le_nom_change():
    donnees = yaml.safe_load(lire_texte((MODELES / "profil.exemple.yaml")))
    donnees["identite"]["nom"] = "Alex Martin"
    donnees["competences"].pop("source", None)
    p = Profil.model_validate(donnees)
    assert p.recherche.angles[0].id == "principal" and p.recherche.angles[0].mots


def test_formulaire_prerempli_depuis_le_profil(profil):
    proposes = parametres_proposes()
    assert proposes["ville"] == "Testville" and proposes["types_contrat"] == ["stage"] and proposes["disponibilite"] == ""


def test_formulaire_vide_sans_profil(sans_profil):
    assert parametres_proposes()["ville"] == ""


@pytest.mark.parametrize("claude_installe, mode", [(True, "api"), (False, "manuel")])
def test_ia_par_defaut_selon_ce_qui_est_installe(monkeypatch, claude_installe, mode):
    monkeypatch.setattr(ia.shutil, "which", lambda nom: "/bin/claude" if claude_installe else None)
    assert ia.charger_ia().mode == mode


def test_aucun_chemin_absolu_dans_le_code():
    racine = Path(__file__).parent.parent / "code" / "app"
    for f in list(racine.rglob("*.py")) + list(racine.rglob("*.md")) + list(racine.rglob("*.html")):
        texte = lire_texte(f)
        assert "/Users/" not in texte and "C:\\\\Users" not in texte, f


def test_navigateur_cherche_partout(monkeypatch, tmp_path):
    from app import cv_modele

    faux = tmp_path / "msedge"
    faux.write_text("")
    monkeypatch.setenv("NAVIGATEUR_PDF", str(faux))
    assert cv_modele.trouver_navigateur() == str(faux)


def test_docx_lu_sans_outil_mac(tmp_path, monkeypatch):
    import zipfile

    from app import lecture

    chemin = tmp_path / "offre.docx"
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Stage administrateur réseau</w:t></w:r></w:p>"
                   "<w:p><w:r><w:t>" + "Missions variées. " * 10 + "</w:t></w:r></w:p></w:body></w:document>")
    monkeypatch.setattr(lecture.shutil, "which", lambda nom: None)  # comme sur Windows ou Linux
    titre, texte = lecture.lire_fichier(chemin, "offre.docx")
    assert texte.startswith("Stage administrateur réseau\n") and "Missions variées" in texte
