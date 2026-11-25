"""CV mis en forme : reproduction du CV modèle, seules les couleurs et certains textes changent."""

import pytest
from pypdf import PdfReader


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
        "bandeau": "#2C3137", "accent": "#C4CBD3", "frise": "#9AA3AD", "fond_gauche": "#F1F2F4"}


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
        assert all(i in autorises or i.startswith("Ma part :") for i in p["puces"])
    assert d["prenom"] + " " + d["nom"] == profil.identite.nom
    texte = str(d)
    assert not [m for m in MARQUEURS if m in texte]


def test_paragraphe_et_titre(profil, contenu):
    d = donnees_cv(profil, contenu, INFOS, angle="reseaux_cyber")
    assert d["titre"] == "Recherche alternance - Admin réseau"
    assert d["profil"].endswith("Activement à la recherche d'une alternance chez Entreprise Test, disponible dès janvier 2027.")
    assert "forte appétence pour la cybersécurité" in d["profil"]
    stage = donnees_cv(profil, contenu, INFOS | {"contrat": "stage"})
    assert stage["titre"] == "Recherche stage - Admin réseau (dès janvier 2027)" and stage["rythme"] == ""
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
    assert d["titre"] == "Recherche stage - Développeur full stack"


@pytest.mark.parametrize("texte, poste, attendu", [
    ("Type contrat Stage. Durée 4-6 mois", "Développeur", "stage"),
    ("Contrat d'apprentissage de 2 ans", "Technicien", "alternance"),
    ("Poste en CDI", "Administrateur", "cdi"),
    ("Rien de précisé", "Alternance admin réseau", "alternance"),
])
def test_contrat_devine(texte, poste, attendu):
    from app.dossier import deviner_contrat

    assert deviner_contrat(texte, poste) == attendu


# --- Le CV adapté à l'entreprise : titre, phrase de profil, compétences choisies ---------------------------------

@pytest.mark.parametrize("poste, attendu", [
    ("Stage - Comment sécuriser nos moyens de transports et garantir le maintien de le",
     "Recherche stage - Comment sécuriser nos moyens de transports et garantir le maintien"),
    ("Stage Assistant(e) Chef(fe) de Projet Digitalisation F/H", "Recherche stage - Assistant(e) Chef(fe) de Projet Digitalisation"),
    ("Stage - Cybersécurité des SI industriels : comment maîtriser les risques liés à",
     "Recherche stage - Cybersécurité des SI industriels : comment maîtriser les risques"),
    ("Administrateur.rice Systèmes et Réseaux H/F (H/F)", "Recherche stage - Administrateur.rice Systèmes et Réseaux")])
def test_titre_propre(poste, attendu):
    from app.cv_modele import titre_vise

    assert titre_vise({"poste": poste, "contrat": "stage"}) == attendu


def test_competences_choisies_mot_pour_mot(profil, contenu):
    lignes = profil.competences["developpement"]
    choisi = contenu.model_copy(update={"competences_choisies": {"developpement": [lignes[-1], "Cobol inventé"]}})
    blocs = {b["titre"]: b["elements"] for b in donnees_cv(profil, choisi, INFOS)["competences"]}
    assert blocs["Développement / Scripting"] == [lignes[-1]]  # la ligne inventée n'apparaît pas
    vide = contenu.model_copy(update={"competences_choisies": {"developpement": ["Cobol inventé"]}})
    blocs = {b["titre"]: b["elements"] for b in donnees_cv(profil, vide, INFOS)["competences"]}
    assert blocs["Développement / Scripting"] == lignes[:4]


def test_phrase_de_profil_verifiee(profil, contenu):
    from app.dossier import verifier_accroche

    def garde(phrase, offre="Offre : administrer des serveurs Linux."):
        c, av = verifier_accroche(contenu.model_copy(update={"profil_cv": phrase}), profil, offre)
        return c.profil_cv, av

    bonne = "Mes projets en Python répondent à vos besoins d'outils internes."
    assert garde(bonne) == (bonne, [])
    for mauvaise in ("Votre mission confirme mon intérêt pour le spatial.",  # motivation inventée
                     "J'ai administré 350 serveurs en Python.",  # nombre absent
                     "J'utilise Kubernetes au quotidien."):  # techno absente
        gardee, av = garde(mauvaise)
        assert gardee is None and "non gardée" in av[0], mauvaise
    assert bonne in donnees_cv(profil, contenu.model_copy(update={"profil_cv": bonne}), INFOS)["profil"]
    assert donnees_cv(profil, contenu, INFOS | {"profil_cv": "Mon texte."})["profil"] == "Mon texte."  # dernier mot


def test_titre_court_seulement_avec_les_mots_de_l_offre(profil, contenu):
    from app.dossier import verifier_accroche

    offre = "Stage cybersécurité des transports"
    ok, _ = verifier_accroche(contenu.model_copy(update={"titre_cv": "Cybersécurité des transports"}), profil, offre)
    non, _ = verifier_accroche(contenu.model_copy(update={"titre_cv": "Directeur cybersécurité"}), profil, offre)
    assert ok.titre_cv == "Cybersécurité des transports" and non.titre_cv is None


def test_colonne_de_gauche_fixe(profil, contenu):
    a = donnees_cv(profil, contenu, INFOS)
    b = donnees_cv(profil, contenu.model_copy(update={"experiences": contenu.experiences[::-1]}), INFOS)
    for champ in ("contact", "formation", "softskills", "experiences", "hobbies"):
        assert a[champ] == b[champ]


def test_changer_le_texte_du_profil(dossier_pret, profil, monkeypatch):
    from app import dossier as d

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    monkeypatch.setattr(d, "charger_profil", lambda *a: profil)
    auto = d.profil_du_cv(dossier_pret)
    assert not auto["modifie"] and "Entreprise Test" in auto["texte"]
    assert d.changer_profil(dossier_pret, "  Mon   texte. ") == {"texte": "Mon texte.", "modifie": True}
    assert d.changer_profil(dossier_pret, "") == auto
    with pytest.raises(ValueError, match="trop long"):
        d.changer_profil(dossier_pret, "x" * 601)
