"""CV mis en forme : reproduction du CV modèle, seules les couleurs et certains textes changent."""

import pytest
from pypdf import PdfReader

from app.cv import Contenu
from app.cv_modele import (COULEURS_MODELE, chrome_disponible, contraste, couleurs_entreprise, donnees_cv,
                           rendre_cv_modele)
from app.profil import MARQUEURS, textes_du_profil

INFOS = {"entreprise": "Entreprise Test", "poste": "Admin réseau", "contrat": "alternance",
         "disponibilite": "dès janvier 2027", "type": "offre"}


@pytest.mark.parametrize("marque", [None, "#E2001A", "#FFD100", "#1B2A6B", "#00A651", "#FFFFFF", "#000000"])
def test_couleurs_lisibles(marque):
    c = couleurs_entreprise(marque)
    assert set(c) == {"bandeau", "accent", "frise", "fond_gauche"}
    assert contraste("#FFFFFF", c["bandeau"]) >= 4.5  # texte blanc sur le bandeau
    if marque:
        assert contraste(c["accent"], c["bandeau"]) >= 3 or marque in ("#FFFFFF", "#000000")


def test_sans_couleur_on_garde_celles_du_modele():
    assert couleurs_entreprise(None) == COULEURS_MODELE == {
        "bandeau": "#0A1E46", "accent": "#35D0EA", "frise": "#00B7D4", "fond_gauche": "#EDF5F9"}


def test_couleur_marque_validee(contenu):
    with pytest.raises(ValueError):
        contenu.model_validate(contenu.model_dump() | {"couleur_marque": "rouge"})


def test_textes_viennent_du_profil(profil, contenu):
    d = donnees_cv(profil, contenu, INFOS)
    autorises = textes_du_profil(profil)
    for c in d["competences"]:
        assert all(i in autorises for i in c["elements"])
    for p in d["projets"]:
        assert p["sous_titre"] in autorises
        assert all(i in autorises or i.startswith("Projet en binôme. Ma part :") for i in p["puces"])
    assert d["prenom"] + " " + d["nom"] == profil.identite.nom
    texte = str(d)
    assert not [m for m in MARQUEURS if m in texte]


def test_paragraphe_et_titre(profil, contenu):
    d = donnees_cv(profil, contenu, INFOS, angle="reseaux_cyber")
    assert d["titre"] == "Recherche alternance — Admin réseau"
    assert d["profil"].endswith("Activement à la recherche d'une alternance chez Entreprise Test, disponible dès janvier 2027.")
    assert "forte appétence pour la cybersécurité" in d["profil"]
    stage = donnees_cv(profil, contenu, INFOS | {"contrat": "stage"})
    assert stage["titre"] == "Recherche stage — Admin réseau (dès janvier 2027)" and stage["rythme"] == ""
    spontanee = donnees_cv(profil, contenu, INFOS | {"type": "candidature_spontanee"})
    assert spontanee["titre"] == "Candidature spontanée en alternance"


def test_experiences_en_titres_seuls_confidentiel_compris(profil, contenu):
    d = donnees_cv(profil, contenu, INFOS)
    textes = [e["gras"] + e["reste"] for e in d["experiences"]]
    assert "Hackathon Secret (2026)" in textes
    assert not any("Intérim sans date" in t for t in textes)  # période non renseignée : absente


def test_trois_projets_maximum(profil, contenu):
    trop = contenu.model_copy(update={"projets": ["solo", "binome", "cyber", "solo"]})
    assert len(donnees_cv(profil, trop, INFOS)["projets"]) == 3


@pytest.mark.skipif(not chrome_disponible(), reason="Google Chrome absent")
def test_une_page_et_vraies_polices(tmp_path, profil, contenu):
    chemin = tmp_path / "cv.pdf"
    assert rendre_cv_modele(profil, contenu, INFOS, chemin) == []
    lecteur = PdfReader(chemin)
    assert len(lecteur.pages) == 1
    polices = {str(f.get_object().get("/BaseFont", "")) for f in lecteur.pages[0]["/Resources"]["/Font"].values()}
    assert not any("Helvetica" in p or "Arial" in p for p in polices)
    assert "Questrial" in " ".join(polices)
    texte = lecteur.pages[0].extract_text()
    assert "Entreprise Test" in texte and "P R O F I L" in texte


def test_titre_sans_repetition_du_contrat(profil, contenu):
    d = donnees_cv(profil, contenu, INFOS | {"contrat": "stage", "poste": "Stage développeur full stack", "disponibilite": ""})
    assert d["titre"] == "Recherche stage — Développeur full stack"


@pytest.mark.parametrize("texte, poste, attendu", [
    ("Type contrat Stage. Durée 4-6 mois", "Développeur", "stage"),
    ("Contrat d'apprentissage de 2 ans", "Technicien", "alternance"),
    ("Poste en CDI", "Administrateur", "cdi"),
    ("Rien de précisé", "Alternance admin réseau", "alternance"),
])
def test_contrat_devine(texte, poste, attendu):
    from app.dossier import deviner_contrat

    assert deviner_contrat(texte, poste) == attendu
