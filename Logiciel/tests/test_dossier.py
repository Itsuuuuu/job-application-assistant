"""Préparation du dossier (Mode A), extraits ciblés et vérification de la lettre."""

import pytest

import yaml
from pydantic import ValidationError

from app.dossier import (
    fichier,
    consigne_claude,
    detecter_angles,
    enregistrer_lettre,
    generer_documents,
    preparer_dossier,
    verifier_lettre,
)
from app.recherche import ParametresRecherche, enregistrer_parametres
from app.securite import lire_texte
from tests.conftest import OFFRE_FULLSTACK


def test_preparer_dossier_cree_les_fichiers(tmp_path, profil):
    dossier = preparer_dossier(OFFRE_FULLSTACK, "Safran", "Stage développeur full stack", racine=tmp_path, profil=profil)
    assert dossier.name.endswith("_safran_stage-developpeur-full-stack")
    assert {f.name for f in dossier.iterdir()} == {".travail"}  # rien de technique à côté des documents
    assert {f.name for f in (dossier / ".travail").iterdir()} == {"offre.txt", "infos.yaml", "extraits_profil.yaml"}
    assert not fichier(dossier, "contenu.yaml").exists()
    assert dossier.name in consigne_claude(dossier)


def _disponibilite_des_extraits(dossier):
    return yaml.safe_load(lire_texte(fichier(dossier, "extraits_profil.yaml")))["recherche"]["disponibilite"]


def test_disponibilite_reprise_de_la_derniere_recherche(tmp_path, profil):
    enregistrer_parametres(ParametresRecherche(ville="Le Havre", types_contrat=["stage"], disponibilite="dès janvier 2027, 6 mois"))
    dossier = preparer_dossier(OFFRE_FULLSTACK, "E", "P", racine=tmp_path, profil=profil)
    assert _disponibilite_des_extraits(dossier) == "dès janvier 2027, 6 mois"


def test_sans_recherche_disponibilite_a_completer(tmp_path, profil):
    dossier = preparer_dossier(OFFRE_FULLSTACK, "E", "P", racine=tmp_path, profil=profil)
    assert _disponibilite_des_extraits(dossier) == "A_COMPLETER"


@pytest.mark.parametrize("disponibilite", ["", "   "])
def test_recherche_impossible_sans_disponibilite(disponibilite):
    with pytest.raises(ValidationError):
        ParametresRecherche(ville="Le Havre", types_contrat=["stage"], disponibilite=disponibilite)


def test_meme_dossier_refuse(tmp_path, profil):
    preparer_dossier(OFFRE_FULLSTACK, "Safran", "Stage", racine=tmp_path, profil=profil)
    with pytest.raises(FileExistsError):
        preparer_dossier(OFFRE_FULLSTACK, "Safran", "Stage", racine=tmp_path, profil=profil)


def _extraits(tmp_path, profil):
    dossier = preparer_dossier(OFFRE_FULLSTACK, "E", "P", racine=tmp_path, profil=profil)
    return lire_texte(fichier(dossier, "extraits_profil.yaml"))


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
    ("Poste de boulanger", ["reseaux_cyber", "fullstack", "dev_ia"]),  # rien trouvé : toutes, ordre du profil
    # IA 3 mots, full stack 2 : les deux gardées, la plus présente d'abord (avant : ordre du profil, full stack d'abord)
    ("Développeur Python avec LLM et RAG, exposés par une API web", ["dev_ia", "fullstack"]),
])
def test_detecter_angles(offre, attendu, profil):
    assert detecter_angles(offre, profil) == attendu


def test_lettre_propre_sans_avertissement(profil):
    assert verifier_lettre("Je code en Python avec Git sous Linux.", profil) == []


def test_lettre_signale_techno_absente_du_profil(profil):
    assert any("docker" in a for a in verifier_lettre("Je maîtrise Docker.", profil))


def test_exigence_a_apprendre_annoncee_dans_la_lettre(dossier_pret, profil, contenu):
    """Exigence importante absente du profil : la lettre peut dire « je vais m'y former », jamais qu'il la maîtrise."""
    from app.dossier import fichier, generer_documents
    from app.securite import lire_texte

    assert any("docker" in a for a in verifier_lettre("Je n'ai pas encore utilisé Docker ; je vais m'y former.", profil))
    assert verifier_lettre("Je n'ai pas encore utilisé Docker ; je vais m'y former.", profil, a_apprendre=["Docker"]) == []
    with_docker = contenu.model_copy(update={"a_apprendre": ["Docker"],
                                             "lettre": contenu.lettre.replace("Git.", "Git. Je n'ai pas encore utilisé Docker ; je vais m'y former.")})
    fichier(dossier_pret, "contenu.yaml").write_text(yaml.safe_dump(with_docker.model_dump(), allow_unicode=True), encoding="utf-8")
    resultat = generer_documents(dossier_pret, profil=profil)
    assert any("te former à : Docker" in a for a in resultat.avertissements)
    assert "- Docker : la lettre dit que tu vas t'y former" in lire_texte(fichier(dossier_pret, "fiche.md"))
    with pytest.raises(ValueError):  # 2 au plus : pas une liste de tout ce qui manque
        contenu.model_validate(contenu.model_dump() | {"a_apprendre": ["A", "B", "C"]})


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
    assert lire_texte(fichier(dossier_pret, "lettre.md")) == "Ma version relue.\n"


def test_extraits_contiennent_nom_et_ville_pour_signer(tmp_path, profil):
    extraits = yaml.safe_load(_extraits(tmp_path, profil))
    assert extraits["candidat"] == {"nom": "Camille Test", "ville": "Testville", "permis_vehicule": True}
