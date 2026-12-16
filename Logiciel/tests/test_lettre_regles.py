"""Règles de l'utilisateur du 2026-12-16 pour les lettres : contrôles du code et correction automatique."""

from app.cv import Contenu
from app.dossier import controler_lettre, corps_lettre

OFFRE = {"type": "offre", "entreprise": "Entreprise Test", "poste": "Technicien support informatique",
         "contrat": "alternance", "disponibilite": "dès janvier 2027"}
CORPS = ("Étudiant à 42, je candidate au poste de technicien support informatique en alternance chez Entreprise Test. "
         + "J'ai mis en service des postes et assuré le support utilisateurs pendant mon stage. " * 14
         + "Disponible dès janvier 2027, au rythme de deux semaines en entreprise pour une semaine à l'école. "
         "Je vous prie d'agréer mes salutations distinguées.")


def lettre(corps=CORPS):
    return f"Madame, Monsieur,\n\n{corps}\n\nCamille Test"


def test_lettre_conforme_sans_avertissement(profil):
    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    assert 220 <= len(corps_lettre(lettre()).split()) <= 270
    assert controler_lettre(lettre(), profil, OFFRE) == []


def test_longueur_poste_disponibilite_rythme(profil):
    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    a = " ".join(controler_lettre(lettre("Je candidate chez vous."), profil, OFFRE))
    assert "mots dans le corps" in a and "poste" in a and "disponibilité" in a and "rythme" in a and "politesse" in a
    trop = lettre(CORPS + " J'ai aussi documenté les procédures pour les autres." * 10)
    assert any("jamais plus de 270" in x for x in controler_lettre(trop, profil, OFFRE))
    stage = controler_lettre(lettre(), profil, OFFRE | {"contrat": "stage"})
    assert any("Stage : la lettre impose un rythme" in x for x in stage)


def test_tirets_listes_outils_ia_tremplin_enfance_anglais_mail(profil):
    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    ajout = (" J'ai grandi avec les consoles portables - et depuis - j'aime ça. Projet conçu avec Claude Code et ChatGPT."
             " Ce poste sera un tremplin pour ensuite rejoindre la partie cyber. Mon anglais vient des séries en VO."
             " Écrivez-moi à camille.perso@gmail.com.\n- une puce")
    a = " ".join(controler_lettre(lettre(CORPS + ajout), profil, OFFRE))
    for attendu in ("tirets courts", "liste à puces", "outil d'IA (claude, chatgpt)", "tremplin", "anecdote d'enfance",
                    "VO pour ton anglais", "camille.perso@gmail.com"):
        assert attendu in a, attendu
    # l'offre parle elle-même de ChatGPT : le sujet peut être nommé comme elle le nomme, jamais Claude
    a = " ".join(controler_lettre(lettre(CORPS + " L'arrivée de ChatGPT pose la question des données."), profil, OFFRE,
                                  "Accompagner l'arrivée de ChatGPT"))
    assert "outil d'IA" not in a
    assert AES_OK(profil)


def AES_OK(profil):
    """Un sigle avec un tiret (AES-256) n'est pas une ponctuation."""
    return not any("tirets" in x for x in controler_lettre(lettre(CORPS + " Données chiffrées en AES-256."), profil, OFFRE))


def test_correction_gardee_seulement_si_meilleure(profil, contenu):
    from app.redaction import corriger_lettre

    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    courte = contenu.model_copy(update={"lettre": lettre("Je candidate chez vous, poste technicien support informatique."),
                                        "mail": None})  # le mail a son propre test
    appels = []

    def bonne(message, modele):
        appels.append(message)
        return lettre(), {"entree": 10, "sortie": 10}

    corrige = corriger_lettre(courte, profil, OFFRE, "", bonne, "sonnet")
    assert corrige.lettre == lettre() and "mots dans le corps" in appels[0] and "Camille Test" in appels[0]
    assert corriger_lettre(corrige, profil, OFFRE, "", bonne, "sonnet") is corrige and len(appels) == 1  # rien à corriger
    pire = lambda m, modele: ("Bonjour,\n\nRien.\n\nX", {"entree": 1, "sortie": 1})  # noqa: E731
    assert corriger_lettre(courte, profil, OFFRE, "", pire, "sonnet").lettre == courte.lettre
    assert isinstance(corrige, Contenu)


def test_langue_exigee_par_l_offre(profil):
    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    profil.langues = profil.langues + [type(profil.langues[0])(langue="Anglais", niveau="B1")]
    assert any("Anglais" in x for x in controler_lettre(lettre(), profil, OFFRE, "Anglais indispensable."))
    assert not any("Anglais" in x for x in controler_lettre(lettre(), profil, OFFRE, "Sans langue étrangère."))


MAIL = ("Madame, Monsieur,\n\nÉtudiant à 42 Le Havre en RNCP 7, je candidate au poste de technicien support informatique en "
        "alternance chez Entreprise Test, dès janvier 2027, au rythme de deux semaines en entreprise pour une semaine "
        "à l'école.\n\n" + "J'ai mis en service des postes et assuré le support utilisateurs pendant mon stage. " * 5
        + "\n\nVous trouverez mon CV et ma lettre de motivation en pièces jointes. Je serais heureux d'en parler avec "
        "vous.\n\nCordialement,\nCamille Test\n00 00 00 00 00\ncamille@exemple.test")


def test_mail_conforme_objet_et_signature(profil):
    from app.dossier import corps_mail, objet_mail, signer_mail

    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    assert 90 <= len(corps_mail(MAIL, profil).split()) <= 130
    assert controler_lettre(MAIL, profil, OFFRE, nom="mail") == []
    assert objet_mail(OFFRE | {"poste": "Technicien support (H/F)"}, profil) == "Candidature en alternance - Technicien support - Camille Test"
    profil.recherche.types_contrat = ["alternance", "stage"]
    assert objet_mail({"type": "candidature_spontanee"}, profil) == (
        "Candidature spontanée en alternance - systèmes, réseaux et infrastructures - Camille Test")
    assert signer_mail("Bonjour,\nMerci.\nCordialement,\nCamille Test", profil).endswith(
        "Cordialement,\nCamille Test\n00 00 00 00 00\ncamille@exemple.test")


def test_mail_vague_court_sans_pieces_jointes(profil):
    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    a = " ".join(controler_lettre("Madame, Monsieur,\n\nJe cherche une alternance, ou à défaut un stage, dans les métiers "
                                  "du numérique.\n\nCamille Test", profil, OFFRE, nom="mail"))
    for attendu in ("mots (attendu : 90 à 130)", "poste visé", "début", "rythme", "pièces jointes", "assume l'alternance"):
        assert attendu in a, attendu


def test_correction_du_mail(profil, contenu):
    from app.cv import Mail
    from app.redaction import corriger_lettre

    profil.recherche.rythme_alternance = "2 semaines en entreprise / 1 semaine à l'école"
    bonne_lettre = lettre()
    depart = contenu.model_copy(update={"lettre": bonne_lettre, "mail": Mail(objet="x", corps="Madame, Monsieur,\n\nJe "
                                "cherche une alternance, ou à défaut un stage.\n\nCamille Test")})
    appels = []

    def lancer(message, modele):
        appels.append(message)
        return MAIL.replace("\n00 00 00 00 00\ncamille@exemple.test", ""), {"entree": 1, "sortie": 1}

    corrige = corriger_lettre(depart, profil, OFFRE, "Activité : Logistique", lancer, "sonnet")
    assert len(appels) == 1 and appels[0].startswith("Corrige ce mail") and "à défaut" in appels[0]
    assert "'activite': 'Logistique'" in appels[0] and corrige.mail.corps.startswith("Madame, Monsieur,\n\nÉtudiant")
    assert corrige.lettre == bonne_lettre


def test_tics_d_ecriture_ia(profil):
    from app.dossier import controler_lettre

    def tics(phrase):
        return [x for x in controler_lettre(MAIL.replace("Je serais heureux", phrase + " Je serais heureux"), profil, OFFRE,
                                            nom="mail") if "Tic d'écriture" in x]

    assert tics("") == []
    assert tics("Ce stage témoigne de ma rigueur.")  # tournure : dès la première
    assert tics("Non seulement j'ai déployé des postes, mais aussi des serveurs.")
    assert tics("J'ai voulu renforcer la sécurité.") == []  # un mot isolé n'est pas grave
    assert tics("J'ai voulu renforcer la sécurité, un point essentiel.")  # deux : grappe
    assert tics("J'ai configuré un accès SSH par clé.") == []
