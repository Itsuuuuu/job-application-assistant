"""CV mis en forme : reproduction du CV modèle, seules les couleurs et certains textes changent."""

import pytest
from pypdf import PdfReader


from app.charte import COULEURS_MODELE, contraste, palette
from app.cv_modele import chrome_disponible, donnees_cv, rendre_cv_modele
from app.profil import MARQUEURS, textes_du_profil

INFOS = {"entreprise": "Entreprise Test", "poste": "Admin réseau", "contrat": "alternance",
         "disponibilite": "dès janvier 2027", "type": "offre"}


@pytest.mark.parametrize("marque", [None, "#E2001A", "#FFD100", "#1B2A6B", "#00A651", "#FFFFFF", "#000000"])
def test_couleurs_lisibles(marque):
    c = palette(marque)
    assert set(c) == {"bandeau", "accent", "frise", "fond_gauche"}
    assert contraste("#FFFFFF", c["bandeau"]) >= 4.5  # texte blanc sur le bandeau
    if marque:
        assert contraste(c["accent"], c["bandeau"]) >= 3 or marque in ("#FFFFFF", "#000000")


def test_sans_couleur_on_garde_celles_du_modele():
    assert palette(None) == COULEURS_MODELE == {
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
    assert d["profil"].endswith("Très intéressé par cette expérience professionnelle en alternance chez Entreprise Test, "
                                "je suis disponible dès janvier 2027.")
    assert "forte appétence pour la cybersécurité" in d["profil"]
    stage = donnees_cv(profil, contenu, INFOS | {"contrat": "stage"})
    assert stage["titre"] == "Recherche stage - Admin réseau (dès janvier 2027)" and stage["rythme"] == ""


def test_spontanee_alternance_en_priorite_puis_stage(profil, contenu):
    """Candidature spontanée : les contrats du profil, dans son ordre ; le second « à défaut »."""
    profil.recherche.types_contrat = ["alternance", "stage"]
    d = donnees_cv(profil, contenu, INFOS | {"type": "candidature_spontanee"})
    assert d["titre"] == "Candidature spontanée en alternance ou en stage"
    assert d["profil"].endswith("Très intéressé par une expérience professionnelle chez Entreprise Test, "
                                "en alternance ou à défaut en stage, je suis disponible dès janvier 2027.")
    profil.recherche.types_contrat = ["alternance", "cdi"]  # le CDI ne se propose pas en spontanée
    d = donnees_cv(profil, contenu, INFOS | {"type": "candidature_spontanee"})
    assert d["titre"] == "Candidature spontanée en alternance" and "à défaut" not in d["profil"]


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


def test_texte_du_profil_fixe_l_ia_n_ajoute_rien(profil, contenu):
    fixe = donnees_cv(profil, contenu, INFOS)["profil"]
    bavard = contenu.model_copy(update={"profil_cv": "Je m'appuie sur mes projets pour contribuer à vos missions."})
    assert donnees_cv(profil, bavard, INFOS)["profil"] == fixe and "Je m'appuie" not in fixe
    assert fixe.count(".") <= 3 and len(fixe.split()) <= 45
    assert donnees_cv(profil, contenu, INFOS | {"profil_cv": "Mon texte."})["profil"] == "Mon texte."  # dernier mot


def test_aucun_tiret_long_dans_les_documents(profil, contenu):
    import re
    from pathlib import Path

    from app.cv import Contenu, sans_tiret_long
    from app.cv_modele import GABARIT, donnees_lettre

    assert sans_tiret_long("Un mot — une incise – et 2022–2024", ", ") == "Un mot, une incise, et 2022-2024"
    brut = contenu.model_dump() | {"lettre": "Je code — en Python.\n\nCamille Test", "titre_cv": "Admin – réseau",
                                   "mail": {"objet": "Candidature – Camille", "corps": "Bonjour — voici."}}
    propre = Contenu.model_validate(brut)
    assert (propre.lettre.split("\n")[0], propre.mail.objet, propre.mail.corps, propre.titre_cv) == (
        "Je code, en Python.", "Candidature - Camille", "Bonjour, voici.", "Admin - réseau")
    p = profil.model_copy(deep=True)
    p.experiences[0].titre = "Stage – Mairie"; p.hobbies = ["Musique — piano"]
    long = re.compile("[–—]")
    assert not long.search(str(donnees_cv(p, propre, INFOS)))
    assert not long.search(str(donnees_lettre("Un — deux.\n\nCamille Test", p, INFOS, "Objet – x", {})))
    for f in ("cv.html", "cv_neutre.html", "lettre.html"):
        html = (GABARIT / f).read_text(encoding="utf-8")
        assert not long.search(html) and "unicode-range: U+0-26, U+28-2C, U+2E-10FFFF" in html  # « - » et « ' » dessinés par Questrial
    assert "Aucun tiret long" in (Path(__file__).parent.parent / "code/app/consigne_redaction.md").read_text(encoding="utf-8")


def test_titre_court_seulement_avec_les_mots_de_l_offre(contenu):
    from app.dossier import verifier_titre

    offre = "Stage cybersécurité des transports"
    titre = lambda t: verifier_titre(contenu.model_copy(update={"titre_cv": t}), offre).titre_cv  # noqa: E731
    assert titre("Cybersécurité des transports") == "Cybersécurité des transports"
    assert titre("Directeur cybersécurité") is None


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


def test_apostrophe_simple_partout(profil, contenu):
    from app.cv import Contenu
    from app.cv_modele import donnees_lettre

    p = profil.model_copy(deep=True)
    p.softskills = ["Travail d’équipe"]
    brut = contenu.model_dump() | {"lettre": "J’ai l’envie.\n\nCamille Test", "mail": {"objet": "Offre d’alternance", "corps": "J’écris."}}
    propre = Contenu.model_validate(brut)
    assert (propre.lettre.split("\n")[0], propre.mail.objet, propre.mail.corps) == ("J'ai l'envie.", "Offre d'alternance", "J'écris.")
    cv, lettre = donnees_cv(p, propre, INFOS), donnees_lettre("J’ai l’envie.\n\nCamille Test", p, INFOS, "Offre d’alternance", {})
    assert cv["softskills"] == ["Travail d'équipe"]
    assert lettre["paragraphes"][0] == "J'ai l'envie." and "’" not in str(cv) + str(lettre)


def test_regle_typographique_de_tous_les_cv(tmp_path, profil, contenu):
    """Modèle, secours sans navigateur, CV ATS et lettre : tous les prochains documents suivent la même règle."""
    from app.cv import construire_cv, rendre_cv_ats, rendre_cv_humain, rendre_lettre

    p = profil.model_copy(deep=True)
    p.projets[0].faits = ["Outil d’équipe – un fait", *p.projets[0].faits]
    cv = construire_cv(p, contenu, "Admin réseau")
    texte = lambda f: "".join(x.extract_text() for x in PdfReader(tmp_path / f).pages)  # noqa: E731
    rendre_cv_humain(cv, tmp_path / "h.pdf"); rendre_cv_ats(cv, tmp_path / "a.pdf")
    rendre_lettre("Je code — j'apprends.\n\nCamille Test", p, tmp_path / "l.pdf")
    assert "d'équipe" in texte("h.pdf") and "d'équipe" in texte("a.pdf") and "j'apprends" in texte("l.pdf")
    assert not any(c in texte(f) for f in ("h.pdf", "a.pdf", "l.pdf") for c in "–—’")
    assert "d'équipe" in donnees_cv(p, contenu, INFOS)["projets"][0]["sous_titre"]  # données des trois modèles
