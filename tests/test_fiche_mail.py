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
        "rh.stage@entreprise-test.fr", "Candidature : stage full stack",
        "Madame, Monsieur,\nVeuillez trouver mon CV.\nCamille Test",
    )
    assert "Pièces jointes : cv.pdf, lettre.pdf" in lire_texte(fichier(dossier, "mail.txt"))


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
    assert unquote(lien.split("body=")[1]) == "Madame, Monsieur,\nVeuillez trouver mon CV.\nCamille Test"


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
