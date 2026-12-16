"""Étape 3 : fiche.md, mail.txt, lettre.pdf, et règle n°2 (aucun envoi automatique)."""

import io
from pathlib import Path
from urllib.parse import unquote

import pytest

import yaml
from pypdf import PdfReader

from app.dossier import (
    fichier,
    ecarts_technos,
    enregistrer_mail,
    generer_documents,
    lien_mailto,
    lire_mail,
    preparer_dossier,
    trouver_emails,
)
from app.securite import lire_octets, lire_texte

OFFRE_AVEC_CONTACT = "Stage full stack. Angular et Docker. Envoyez votre CV à rh.stage@entreprise-test.fr avant mars."
LIEN = "https://exemple.test/offre/42"


def _dossier(tmp_path, profil, contenu, offre=OFFRE_AVEC_CONTACT):
    dossier = preparer_dossier(offre, "Entreprise Test", "Stage full stack", LIEN, racine=tmp_path, profil=profil)
    fichier(dossier, "contenu.yaml").write_text(yaml.safe_dump(contenu.model_dump(), allow_unicode=True), encoding="utf-8")
    return dossier


def test_fiche_contient_tout(tmp_path, profil, contenu):
    dossier = _dossier(tmp_path, profil, contenu)
    generer_documents(dossier, profil=profil)
    fiche = lire_texte(fichier(dossier, "fiche.md"))
    for attendu in ("Stage full stack", "Entreprise Test", LIEN, "rh.stage@entreprise-test.fr",
                    "Entreprise industrielle", "Développer des outils internes", "Anglais courant demandé"):
        assert attendu in fiche
    assert "docker demandé : absent du profil" in fiche
    assert "angular demandé : en apprentissage" in fiche


def test_ecart_deja_signale_par_claude_pas_en_double(profil):
    assert ecarts_technos("Angular et Docker", profil, ["Angular : en apprentissage"]) == [
        "docker demandé : absent du profil (détecté par le code)"
    ]


def test_trouver_emails():
    assert trouver_emails("a@b.fr, puis A@B.fr et a@b.fr.") == ["a@b.fr", "A@B.fr"]
    assert trouver_emails("Candidature en ligne uniquement.") == []


def test_mail_complet_avec_destinataire(tmp_path, profil, contenu):
    dossier = _dossier(tmp_path, profil, contenu)
    generer_documents(dossier, profil=profil)
    assert lire_mail(dossier) == (
        "rh.stage@entreprise-test.fr", "Candidature en stage - Full stack - Camille Test",
        "Madame, Monsieur,\nVeuillez trouver mon CV.\nCamille Test\n00 00 00 00 00\ncamille@exemple.test",
    )  # objet et signature écrits par le code (règle n° 9 de l'utilisateur)
    assert "Pièces jointes : CV et lettre de motivation (un seul PDF), CV ATS" in lire_texte(fichier(dossier, "mail.txt"))


def test_sans_adresse_le_mail_le_signale(tmp_path, profil, contenu):
    dossier = _dossier(tmp_path, profil, contenu, offre="Stage full stack, candidature en ligne.")
    resultat = generer_documents(dossier, profil=profil)
    assert lire_mail(dossier)[0].startswith("[À COMPLÉTER")
    assert any("aucune adresse" in a for a in resultat.avertissements)
    assert lien_mailto(dossier).startswith("mailto:?subject=")


def test_mail_modifie_jamais_ecrase(tmp_path, profil, contenu):
    dossier = _dossier(tmp_path, profil, contenu)
    generer_documents(dossier, profil=profil)
    enregistrer_mail(dossier, "À : moi@test.fr\nObjet : Ma version\n\nTexte relu.")
    generer_documents(dossier, profil=profil)
    assert lire_mail(dossier) == ("moi@test.fr", "Ma version", "Texte relu.")


def test_mail_verifie_comme_la_lettre(tmp_path, profil, contenu):
    contenu.mail.corps = "Je maîtrise Kubernetes."
    resultat = generer_documents(_dossier(tmp_path, profil, contenu), profil=profil)
    assert any("kubernetes" in a and "mail" in a for a in resultat.avertissements)


def test_mailto_encode_accents_et_retours_a_la_ligne(tmp_path, profil, contenu):
    dossier = _dossier(tmp_path, profil, contenu)
    generer_documents(dossier, profil=profil)
    lien = lien_mailto(dossier)
    assert lien.startswith("mailto:rh.stage@entreprise-test.fr?subject=")
    assert " " not in lien and "\n" not in lien and "é" not in lien
    assert unquote(lien.split("body=")[1]) == "Madame, Monsieur,\nVeuillez trouver mon CV.\nCamille Test\n00 00 00 00 00\ncamille@exemple.test"


def test_lettre_pdf_suit_la_lettre_modifiee(tmp_path, profil, contenu):
    dossier = _dossier(tmp_path, profil, contenu)
    generer_documents(dossier, profil=profil)
    fichier(dossier, "lettre.md").write_text("Madame, Monsieur,\n\nVersion relue à la main.\n", encoding="utf-8")
    generer_documents(dossier, profil=profil)
    texte = "".join(p.extract_text() for p in PdfReader(io.BytesIO(lire_octets(fichier(dossier, "lettre.pdf")))).pages)
    assert "Version relue à la main." in texte and "camille test" in texte.lower()  # nom en capitales dans l'en-tête


def test_ancien_contenu_sans_fiche_ni_mail_accepte(tmp_path, profil, contenu):
    ancien = contenu.model_copy(update={"fiche": None, "mail": None})
    resultat = generer_documents(_dossier(tmp_path, profil, ancien), profil=profil)
    assert "mail.txt" not in [f.name for f in resultat.fichiers]
    assert sum("demande à Claude de la compléter" in a for a in resultat.avertissements) == 2


@pytest.mark.parametrize("fichier", sorted((Path(__file__).parent.parent / "code" / "app").glob("*.py")))
def test_regle2_aucun_module_d_envoi(fichier):
    """Règle n°2 : rien ne part sans ton clic. Seul app/envoi.py envoie (dossiers validés et cochés, voir test_envoi)."""
    if fichier.name == "envoi.py":
        return
    code = lire_texte(fichier)
    assert not [m for m in ("smtplib", "yagmail", "sendgrid", "imaplib") if m in code]


def test_alertes_mail_en_lecture_seule():
    """La lecture des alertes ne peut rien envoyer ni modifier : lecture seule, BODY.PEEK, aucune commande d'écriture."""
    import re

    code = (Path(__file__).parent.parent / "code" / "app" / "sources" / "alertes_mail.py").read_text(encoding="utf-8")
    assert "smtplib" not in code and "readonly=True" in code and "BODY.PEEK" in code
    assert not re.search(r"boite\.(store|expunge|copy|move|append|delete|uid)\(", code)  # commandes qui modifient la boîte


def test_formules_creuses_et_phrases_longues_signalees(profil):
    from app.dossier import verifier_lettre

    creuse = "Madame, Monsieur,\n\nDynamique et motivé, je me permets de vous écrire. N’hésitez pas à me contacter.\n\nCamille Test"
    avertissements = verifier_lettre(creuse, profil)
    formules = [a for a in avertissements if a.startswith("Formule creuse")]
    assert len(formules) == 1 and all(f in formules[0] for f in ("« dynamique »", "« motivé »", "« je me permets »",
                                                                  "« n'hésitez pas »"))  # apostrophe typographique comprise
    longue = "Madame, Monsieur,\n\n" + " ".join(["mot"] * 40) + ".\n\nCamille Test"
    assert any("plus de 35 mots" in a for a in verifier_lettre(longue, profil))
    propre = "Madame, Monsieur,\n\nJ'ai développé une API en Python et livré le projet en deux semaines.\n\nCamille Test"
    assert not [a for a in verifier_lettre(propre, profil) if "creuse" in a or "35 mots" in a]


# --- Motivations : seulement celles que tu as écrites --------------------------------------------------------------

def _avec_motivations(profil, textes, angle="reseaux_cyber"):
    p = profil.model_copy(deep=True)
    next(a for a in p.recherche.angles if a.id == angle).motivations = textes
    return p


def test_motivations_envoyees_seulement_pour_l_orientation(profil):
    from app.dossier import extraits_profil

    p = _avec_motivations(profil, ["Chercher la faille avant les autres."])
    e = extraits_profil(_avec_motivations(profil, ["Voir sous le capot.", "Chercher la faille."]), ["reseaux_cyber"])
    assert e["motivations"] == ["Voir sous le capot.", "Chercher la faille."] and "accroche" not in e
    assert extraits_profil(p, ["reseaux_cyber"])["motivations"] == ["Chercher la faille avant les autres."]
    assert not {"accroche", "motivations"} & set(extraits_profil(p, ["fullstack"]))
    assert not {"accroche", "motivations"} & set(extraits_profil(profil, ["reseaux_cyber"]))


def test_motivation_inventee_signalee(profil):
    from app.dossier import motivation_inventee

    lettre = ("Ce hackathon a confirmé mon intérêt pour la digitalisation. Je code en Python. "
              "Cela correspond à mon objectif de rapprocher le digital du terrain.")
    assert len(motivation_inventee(lettre, profil, ["reseaux_cyber"])) == 2
    assert motivation_inventee("Je code en Python. Je souhaite rejoindre votre équipe.", profil, ["reseaux_cyber"]) == []
    ecrites = _avec_motivations(profil, ["Chercher et trouver la faille avant les personnes malintentionnées."])
    assert len(motivation_inventee(lettre, ecrites, ["reseaux_cyber"])) == 2  # écrire une motivation n'autorise pas les autres
    fidele = "Mon objectif : trouver la faille avant une personne malintentionnée, et chercher à comprendre."
    assert motivation_inventee(fidele, ecrites, ["reseaux_cyber"]) == []
    assert motivation_inventee(fidele, ecrites, ["fullstack"])  # écrite pour une autre orientation


def test_motivation_inventee_dans_les_avertissements(dossier_pret, profil, contenu, monkeypatch):
    from app.dossier import fichier, generer_documents
    from app.securite import ecrire_texte

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    ecrire_texte(fichier(dossier_pret, "lettre.md"), "Madame, Monsieur,\n\nVotre offre confirme mon intérêt pour le spatial.\n")
    avertissements = generer_documents(dossier_pret, profil=profil).avertissements
    assert any("Motivation que tu n'as pas écrite" in a for a in avertissements)


def test_style_imite_mais_jamais_source_de_faits(profil):
    from app.dossier import extraits_profil
    from app.profil import textes_du_profil

    p = profil.model_copy(update={"style": ["Phrases simples, comme à l'oral."]})
    assert extraits_profil(p, ["reseaux_cyber"])["style"] == ["Phrases simples, comme à l'oral."]
    assert "style" not in extraits_profil(profil, ["reseaux_cyber"])
    assert "Phrases simples, comme à l'oral." not in textes_du_profil(p)


def test_tournures_d_ia_signalees(profil):
    from app.dossier import verifier_lettre

    texte = "Ce projet m’a confronté aux enjeux au cœur de la sécurité, ce qui illustre ma capacité à apprendre."
    assert all(f in " ".join(verifier_lettre(texte, profil)) for f in ("m'a confronté", "au cœur de", "illustre ma capacité"))


def test_lettre_trop_courte_signalee(profil):
    from app.dossier import MOTS_MINI_LETTRE, verifier_lettre

    assert any("courte" in a for a in verifier_lettre("Je code en Python.", profil, min_mots=MOTS_MINI_LETTRE))
    assert not any("courte" in a for a in verifier_lettre("Je code en Python.", profil, nom="mail"))


def test_lecon_pretee_signalee():
    from app.dossier import lecons_pretees

    lettre = "J’ai codé en Python. Cet outil m’a appris à protéger des données dans un système réparti. Je suis disponible."
    assert len(lecons_pretees(lettre)) == 1 and "système réparti" in lecons_pretees(lettre)[0]
    assert lecons_pretees("J'ai appris le Python à 42.") == []


def test_lettre_nomme_l_entreprise_et_pas_de_projet_en_cours(profil):
    from app.dossier import A_IDENTIFIER, verifier_citations

    p = profil.model_copy(deep=True)
    p.projets[0].nom = "Rainfall (en cours)"
    a = verifier_citations("Je travaille sur Rainfall et je candidate chez vous.", p, "Thales SA")
    assert len(a) == 2 and "Thales" in a[0] and "Rainfall" in a[1]
    assert verifier_citations("Je candidate chez Thales.", p, "Thales SA") == []
    assert verifier_citations("Je candidate.", p, A_IDENTIFIER) == []


def test_projet_en_cours_envoye_sans_ses_faits(profil):
    from app.dossier import extraits_profil

    p = profil.model_copy(deep=True)
    p.projets[0].nom = "Rainfall (en cours)"
    item = next(x for x in extraits_profil(p, [])["projets"] if x["id"] == p.projets[0].id)
    assert item["cv_seulement"] and "faits" not in item and "technos" not in item
