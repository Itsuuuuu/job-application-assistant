"""Règle n°1 : le CV ne contient aucun fait absent du profil."""

import io

import pytest
from pypdf import PdfReader

from app.cv import LIBELLES_COMPETENCES, LIBELLES_FIXES, MA_PART, Contenu, construire_cv
from app.dossier import generer_documents
from app.profil import MARQUEURS, textes_du_profil
from app.securite import lire_octets

POSTE = "Stage full stack"


def test_chaque_fragment_du_cv_vient_du_profil(profil, contenu):
    cv = construire_cv(profil, contenu, POSTE)
    autorises = textes_du_profil(profil) | LIBELLES_FIXES | {POSTE}
    inventes = [f for f in cv.fragments() if f not in autorises]
    assert inventes == []


@pytest.mark.parametrize("champ, valeur", [
    ("experiences", ["normale", "experience_inventee"]),
    ("projets", ["projet_invente"]),
    ("competences", ["kubernetes"]),
])
def test_identifiant_inconnu_refuse(profil, contenu, champ, valeur):
    faux = contenu.model_copy(update={champ: valeur})
    with pytest.raises(ValueError, match="absents du profil"):
        construire_cv(profil, faux, POSTE)


def test_champ_inconnu_dans_contenu_refuse():
    with pytest.raises(ValueError):
        Contenu(experiences=[], projets=[], competences=[], lettre="", cv_redige="texte libre")


def _bloc(cv, section, debut):
    return next(b for b in cv.sections[section] if b.entete[0].startswith(debut))


def test_experience_confidentielle_titre_et_dates_seulement(profil, contenu):
    bloc = _bloc(construire_cv(profil, contenu, POSTE), "Expériences", "Hackathon Secret")
    assert bloc.entete == ("Hackathon Secret", "2026")
    assert bloc.puces == [] and bloc.lignes == []


@pytest.mark.parametrize("debut", ["Petit boulot", "Accompagnement"])
def test_pertinence_faible_ou_soft_skills_sans_missions(profil, contenu, debut):
    bloc = _bloc(construire_cv(profil, contenu, POSTE), "Expériences", debut)
    assert bloc.puces == []


def test_experience_normale_garde_ses_missions(profil, contenu):
    bloc = _bloc(construire_cv(profil, contenu, POSTE), "Expériences", "Stage Test")
    assert bloc.puces == ["Mission visible A", "Mission visible B"]


def test_periode_non_renseignee_exclue_avec_avertissement(profil, contenu):
    cv = construire_cv(profil, contenu.model_copy(update={"experiences": ["sans_date"]}), POSTE)
    assert cv.sections["Expériences"] == []
    assert any("Intérim sans date" in a for a in cv.avertissements)


def test_en_apprentissage_separe_et_en_dernier(profil, contenu):
    blocs = construire_cv(profil, contenu, POSTE).sections["Compétences"]
    assert blocs[-1].entete == (LIBELLES_COMPETENCES["en_apprentissage"],)
    maitrisees = [f for b in blocs[:-1] for f in b.fragments()]
    assert "Angular" not in maitrisees and ".NET" not in maitrisees


def test_projet_equipe_affiche_ma_part(profil, contenu):
    bloc = _bloc(construire_cv(profil, contenu, POSTE), "Projets", "Projet Binôme")
    assert (MA_PART, "Ma partie à moi") in bloc.lignes


def test_pdf_sans_marqueur_ni_image(dossier_pret, profil):
    generer_documents(dossier_pret, profil=profil)
    for nom in ("cv.pdf", "cv_ats.pdf"):
        lecteur = PdfReader(io.BytesIO(lire_octets(dossier_pret / nom)))
        texte = "".join(page.extract_text() for page in lecteur.pages)
        # CV mis en forme : comme le modèle, expériences en titres seuls ; la version ATS garde les missions
        attendu = "CAMILLE TEST" if nom == "cv.pdf" else "Mission visible A"
        assert attendu in (texte.upper() if nom == "cv.pdf" else texte)
        assert not [m for m in MARQUEURS if m in texte]
        assert all(len(page.images) == 0 for page in lecteur.pages)
