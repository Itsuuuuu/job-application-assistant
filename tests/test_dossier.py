"""Préparation du dossier (Mode A), extraits ciblés et vérification de la lettre."""

import pytest
import yaml

from app.dossier import (
    consigne_claude,
    contenu_pret,
    detecter_angles,
    enregistrer_lettre,
    generer_documents,
    preparer_dossier,
    verifier_lettre,
)
from tests.conftest import OFFRE_FULLSTACK


def test_preparer_dossier_cree_les_fichiers(tmp_path, profil):
    dossier = preparer_dossier(OFFRE_FULLSTACK, "Safran", "Stage développeur full stack", racine=tmp_path, profil=profil)
    assert dossier.name.endswith("_safran_stage-developpeur-full-stack")
    assert {f.name for f in dossier.iterdir()} == {"offre.txt", "infos.yaml", "extraits_profil.yaml"}
    assert not contenu_pret(dossier)
    assert dossier.name in consigne_claude(dossier)


def test_meme_dossier_refuse(tmp_path, profil):
    preparer_dossier(OFFRE_FULLSTACK, "Safran", "Stage", racine=tmp_path, profil=profil)
    with pytest.raises(FileExistsError):
        preparer_dossier(OFFRE_FULLSTACK, "Safran", "Stage", racine=tmp_path, profil=profil)


def _extraits(tmp_path, profil):
    dossier = preparer_dossier(OFFRE_FULLSTACK, "E", "P", racine=tmp_path, profil=profil)
    return (dossier / "extraits_profil.yaml").read_text(encoding="utf-8")


def test_extraits_sans_coordonnees(tmp_path, profil):
    texte = _extraits(tmp_path, profil)
    assert profil.identite.telephone not in texte and profil.identite.email not in texte


def test_extraits_ciblent_l_angle_et_cachent_le_confidentiel(tmp_path, profil):
    extraits = yaml.safe_load(_extraits(tmp_path, profil))
    assert extraits["angles"] == ["fullstack"]
    assert [p["id"] for p in extraits["projets"]] == ["solo", "binome"]  # pas le projet cyber
    secrete = next(e for e in extraits["experiences"] if e["id"] == "secrete")
    assert "missions" not in secrete and secrete["confidentiel"] is True
    assert "sans_date" not in [e["id"] for e in extraits["experiences"]]


@pytest.mark.parametrize("offre, attendu", [
    (OFFRE_FULLSTACK, ["fullstack"]),
    ("Administrateur réseaux et sécurité, Linux, pare-feu", ["reseaux_cyber"]),
    ("Développeur Python, LLM et agents IA", ["dev_ia"]),
    ("Poste de boulanger", ["fullstack", "reseaux_cyber", "dev_ia"]),
])
def test_detecter_angles(offre, attendu):
    assert detecter_angles(offre) == attendu


def test_lettre_propre_sans_avertissement(profil):
    assert verifier_lettre("Je code en Python avec Git sous Linux.", profil) == []


def test_lettre_signale_techno_absente_du_profil(profil):
    assert any("docker" in a for a in verifier_lettre("Je maîtrise Docker.", profil))


def test_lettre_signale_techno_en_apprentissage(profil):
    assert any("angular" in a and "apprentissage" in a for a in verifier_lettre("Je maîtrise Angular.", profil))


def test_lettre_signale_les_trous(profil):
    avertissements = verifier_lettre("Disponible dès [À COMPLÉTER : date].", profil)
    assert any("À COMPLÉTER" in a for a in avertissements)


def test_generer_puis_lettre_modifiee_jamais_ecrasee(dossier_pret, profil):
    resultat = generer_documents(dossier_pret, profil=profil)
    assert all(f.exists() for f in resultat.fichiers)
    assert "Écart : Anglais courant demandé" in resultat.avertissements
    enregistrer_lettre(dossier_pret, "Ma version relue.")
    generer_documents(dossier_pret, profil=profil)
    assert (dossier_pret / "lettre.md").read_text(encoding="utf-8") == "Ma version relue.\n"
