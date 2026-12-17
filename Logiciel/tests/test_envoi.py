"""Règle n°2 : rien ne part sans ton « Oui », et le bouton n'envoie QUE les candidatures spontanées.

Testé avec un faux serveur de mail (aucun vrai envoi)."""

import smtplib

import pytest
import yaml

from app import envoi, suivi
from app.dossier import enregistrer_mail_champs, fichier
from app.envoi import ErreurEnvoi
from app.securite import lire_texte
from app.validation import marquer, statut


class FauxSMTP:
    """Note les connexions et les mails au lieu de les envoyer."""

    envois, connexions = [], []
    mot_de_passe_attendu = "abcd efgh ijkl mnop".replace(" ", "")

    def __init__(self, serveur, port, **options):
        FauxSMTP.connexions.append((serveur, port))

    def starttls(self, **options):
        pass

    def login(self, adresse, mot_de_passe):
        if mot_de_passe != self.mot_de_passe_attendu:
            raise smtplib.SMTPAuthenticationError(535, b"refus")

    def send_message(self, message):
        FauxSMTP.envois.append(message)

    def quit(self):
        pass


@pytest.fixture
def smtp(monkeypatch):
    FauxSMTP.envois, FauxSMTP.connexions = [], []
    monkeypatch.setattr("smtplib.SMTP_SSL", FauxSMTP)
    monkeypatch.setattr("smtplib.SMTP", FauxSMTP)
    return FauxSMTP


@pytest.fixture
def boite(smtp):
    envoi.configurer("camille.test@gmail.com", "abcd efgh ijkl mnop")
    return smtp


def _pdf(pages):
    import io

    from pypdf import PdfWriter

    w, sortie = PdfWriter(), io.BytesIO()
    for _ in range(pages):
        w.add_blank_page(100, 100)
    w.write(sortie)
    return sortie.getvalue()


def dossier_valide(dossier, destinataire="rh@entreprise.fr", spontanee=True):
    """Une candidature rédigée, avec ses PDF et son mail (spontanée par défaut)."""
    for nom, pages in (("cv.pdf", 1), ("lettre.pdf", 1), ("cv_ats.pdf", 2)):
        fichier(dossier, nom).write_bytes(_pdf(pages))
    enregistrer_mail_champs(dossier, destinataire, "Candidature : stage", "Madame, Monsieur,\nMon CV est joint.")
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    infos["type"] = "candidature_spontanee" if spontanee else "offre"
    fichier(dossier, "infos.yaml").write_text(yaml.safe_dump(infos, allow_unicode=True), encoding="utf-8")
    return dossier


def copie(dossier, tmp_path, nom):
    """Un deuxième dossier indépendant à partir du premier."""
    import shutil

    cible = tmp_path / "offres" / nom
    shutil.copytree(dossier, cible)
    return cible


# --- Boîte mail --------------------------------------------------------------------------

def test_configuration_mot_de_passe_au_trousseau_jamais_dans_un_fichier(smtp):
    with pytest.raises(ErreurEnvoi, match="mot de passe d'application"):
        envoi.configurer("camille.test@gmail.com", "mauvais")
    message = envoi.configurer("camille.test@gmail.com", "abcd efgh ijkl mnop")
    assert "Connexion réussie à smtp.gmail.com" in message and smtp.connexions[-1] == ("smtp.gmail.com", 465)
    assert smtp.envois == []  # vérifier la connexion n'envoie rien
    assert "abcd" not in lire_texte(envoi.CHEMIN_CONFIG)
    etat = envoi.etat()
    assert etat["pret"] is True and "abcd" not in str(etat)
    assert etat["aide_mot_de_passe"] == "https://myaccount.google.com/apppasswords"
    envoi.oublier()
    assert envoi.etat()["pret"] is False


def test_serveur_inconnu_demande(smtp):
    with pytest.raises(ErreurEnvoi, match="indique-le"):
        envoi.configurer("moi@inconnu.example", "x")
    envoi.configurer("moi@inconnu.example", "abcdefghijklmnop", serveur="smtp.inconnu.example", port=587)
    assert smtp.connexions[-1] == ("smtp.inconnu.example", 587)


# --- Ce qui peut partir ---------------------------------------------------------------------

def test_seules_les_spontanees_pretes_partent(dossier_pret, tmp_path):
    d = dossier_valide(dossier_pret)
    assert envoi.probleme(d) is None  # rédigée : pas besoin de la valider une par une, ton « Oui » suffit
    offre = dossier_valide(copie(d, tmp_path, "offre"), spontanee=False)
    assert envoi.probleme(offre) == "candidature à une offre : tu l'envoies toi-même depuis ta messagerie"
    marquer(offre, "valide")
    assert envoi.probleme(offre).startswith("candidature à une offre")  # même validée
    sans_adresse = dossier_valide(copie(d, tmp_path, "c"), destinataire="[adresse à trouver]")
    assert "pas d'adresse mail" in envoi.probleme(sans_adresse)
    sans_cv = copie(d, tmp_path, "d")
    fichier(sans_cv, "cv.pdf").unlink()
    assert envoi.probleme(sans_cv) == "CV et lettre pas encore générés"
    pas_redigee = copie(d, tmp_path, "e")
    fichier(pas_redigee, "contenu.yaml").unlink()
    assert envoi.probleme(pas_redigee) == "pas encore rédigée"
    supprimee = copie(d, tmp_path, "f")
    marquer(supprimee, "supprime")
    assert envoi.probleme(supprimee) == "supprimée"


def test_apercu_avant_le_oui(dossier_pret, tmp_path, monkeypatch):
    racine = tmp_path / "candidatures"
    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", racine)
    a = dossier_valide(copie(dossier_pret, tmp_path, "../candidatures/candidatures_spontanees/a"))
    dossier_valide(copie(a, tmp_path, "../candidatures/candidatures_spontanees/b"), destinataire="")
    dossier_valide(copie(a, tmp_path, "../candidatures/candidatures/offre"), spontanee=False)
    apercu = envoi.apercu()
    assert apercu["pretes"] == [{"id": "a", "entreprise": "Entreprise Test", "destinataire": "rh@entreprise.fr",
                                 "page": "", "source": ""}]  # adresse écrite à la main : pas de source
    assert [b["id"] for b in apercu["bloquees"]] == ["b"]  # l'offre n'apparaît pas du tout
    assert apercu["bloquees"][0]["formulaire"] == ""


def test_apercu_donne_la_source_de_l_adresse(dossier_pret, tmp_path, monkeypatch):
    """Adresse trouvée par la recherche : le panneau montre le site d'où elle vient, pour que tu en juges."""
    from app.securite import ecrire_texte

    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", tmp_path / "candidatures")
    a = dossier_valide(copie(dossier_pret, tmp_path, "../candidatures/candidatures_spontanees/a"))
    chemin = fichier(a, "infos.yaml")
    infos = yaml.safe_load(lire_texte(chemin)) | {"adresse_trouvee": {"email": "rh@entreprise.fr",
                                                                       "page": "https://www.entreprise.fr/contact"}}
    ecrire_texte(chemin, yaml.safe_dump(infos, allow_unicode=True))
    pretes = envoi.apercu()["pretes"]
    assert (pretes[0]["source"], pretes[0]["page"]) == ("entreprise.fr", "https://www.entreprise.fr/contact")


def test_apercu_signale_le_formulaire(dossier_pret, tmp_path, monkeypatch):
    """Entreprise qui demande son formulaire : l'interface le dit au lieu de « pas d'adresse »."""
    from app.securite import ecrire_texte

    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", tmp_path / "candidatures")
    b = dossier_valide(copie(dossier_pret, tmp_path, "../candidatures/candidatures_spontanees/b"), destinataire="")
    chemin = fichier(b, "infos.yaml")
    infos = yaml.safe_load(lire_texte(chemin)) | {"canal": "Page carrières de l'entreprise"}
    ecrire_texte(chemin, yaml.safe_dump(infos, allow_unicode=True))
    assert envoi.apercu()["bloquees"][0]["formulaire"] == "Page carrières de l'entreprise"


def test_rien_sans_boite_configuree(dossier_pret):
    with pytest.raises(ErreurEnvoi, match="Configure d'abord ta boîte mail"):
        envoi.envoyer([dossier_valide(dossier_pret)], attendre=True)


def test_le_bouton_seul_envoie_toutes_les_spontanees_pretes_et_rien_d_autre(boite, dossier_pret, tmp_path, monkeypatch):
    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", tmp_path / "candidatures")
    a = dossier_valide(copie(dossier_pret, tmp_path, "../candidatures/candidatures_spontanees/a"))
    offre = dossier_valide(copie(a, tmp_path, "../candidatures/candidatures/offre"), spontanee=False)
    marquer(offre, "valide")
    envoi.envoyer(attendre=True, pause=lambda s: None)
    assert [m["To"] for m in boite.envois] == ["rh@entreprise.fr"]
    assert statut(a) == "envoye" and statut(offre) == "valide"
    with pytest.raises(ErreurEnvoi, match="Aucune candidature spontanée prête"):
        envoi.envoyer(attendre=True)


# --- Envoi --------------------------------------------------------------------------------------

def test_envoi_groupe_pieces_jointes_pause_suivi_et_trace(boite, dossier_pret, tmp_path):
    a = dossier_valide(dossier_pret)
    b = dossier_valide(copie(a, tmp_path, "b"), destinataire="contact@autre.fr")
    pas_valide = dossier_valide(copie(a, tmp_path, "c"), spontanee=False)  # une offre : jamais par ce bouton
    pauses = []
    resultat = envoi.envoyer([a, b, pas_valide], attendre=True, pause=pauses.append)
    assert resultat["refuses"] == ["c : candidature à une offre : tu l'envoies toi-même depuis ta messagerie"]
    assert [m["To"] for m in boite.envois] == ["rh@entreprise.fr", "contact@autre.fr"]
    assert pauses == [30]  # une pause entre deux mails, pas avant le premier
    mail = boite.envois[0]
    assert mail["Bcc"] == "camille.test@gmail.com" and mail["Subject"] == "Candidature : stage"
    assert mail["From"] == "Camille Test <camille.test@gmail.com>"
    # deux pièces jointes : le CV puis la lettre dans un seul PDF, et le CV ATS à part
    import io

    from pypdf import PdfReader

    pieces = list(mail.iter_attachments())
    assert [p.get_filename() for p in pieces] == ["Camille_Test_CV_et_lettre_Entreprise_Test.pdf",
                                                  "Camille_Test_CV_ATS_Entreprise_Test.pdf"]
    assert [len(PdfReader(io.BytesIO(p.get_content())).pages) for p in pieces] == [2, 2]
    assert "Mon CV est joint." in mail.get_body().get_content()
    for d in (a, b):
        assert statut(d) == "envoye" and fichier(d, "envoye.eml").exists()
    assert statut(pas_valide) != "envoye" and not fichier(pas_valide, "envoye.eml").exists()
    assert sorted(l["entreprise"] for l in suivi.lister()) == ["Entreprise Test", "Entreprise Test"]
    assert envoi.envoyes_aujourd_hui() == 2 and envoi.progres()["envoyes"] == [a.name, "b"]


def test_plafond_par_jour(boite, dossier_pret, tmp_path):
    envoi.configurer("camille.test@gmail.com", "", max_par_jour=1)
    a = dossier_valide(dossier_pret)
    b = dossier_valide(copie(a, tmp_path, "b"))
    resultat = envoi.envoyer([a, b], attendre=True, pause=lambda s: None)
    assert len(boite.envois) == 1 and resultat["refuses"] == ["b : plafond du jour atteint, à envoyer demain"]
    with pytest.raises(ErreurEnvoi, match="plafond du jour"):
        envoi.envoyer([b], attendre=True, pause=lambda s: None)


def test_un_mail_refuse_n_arrete_pas_les_autres(boite, dossier_pret, tmp_path, monkeypatch):
    a = dossier_valide(dossier_pret)
    b = dossier_valide(copie(a, tmp_path, "b"))
    vrai = FauxSMTP.send_message

    def capricieux(self, message):
        if not FauxSMTP.envois and not getattr(capricieux, "deja", False):
            capricieux.deja = True
            raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"inconnu")})
        vrai(self, message)

    monkeypatch.setattr(FauxSMTP, "send_message", capricieux)
    envoi.envoyer([a, b], attendre=True, pause=lambda s: None)
    assert len(boite.envois) == 1 and statut(a) != "envoye" and statut(b) == "envoye"
    assert "non envoyé" in envoi.progres()["erreurs"][0]


# --- Routes ------------------------------------------------------------------------------------

def test_routes_envoi(boite, monkeypatch):
    from app.serveur import app

    client = app.test_client()
    etat = client.get("/api/envoi").get_json()
    assert etat["pret"] is True and etat["progres"]["en_cours"] is False
    refus = client.put("/api/envoi/config", json={"adresse": "pas-une-adresse"})
    assert refus.status_code == 400 and "invalide" in refus.get_json()["erreur"]
    vide = client.post("/api/envoi", json={})
    assert vide.status_code == 400 and "Aucune candidature spontanée prête" in vide.get_json()["erreur"]
    assert client.get("/api/envoi/apercu").get_json() == {"pretes": [], "bloquees": [], "reste_aujourd_hui": 10}


def test_certificats_verifies_avec_certifi():
    """Le Python de python.org sur Mac n'a pas les autorités du système : sans certifi, iCloud est refusé."""
    import ssl

    from app.envoi import contexte_tls

    c = contexte_tls()
    assert c.verify_mode == ssl.CERT_REQUIRED and c.check_hostname and c.cert_store_stats()["x509_ca"] > 100


def test_sans_cv_ats_pas_d_envoi(boite, dossier_pret):
    a = dossier_valide(dossier_pret)
    fichier(a, "cv_ats.pdf").unlink()
    assert envoi.probleme(a) == "cv_ats.pdf manquant (génère les documents)"


def test_corriger_le_nom_d_un_dossier(dossier_pret, monkeypatch):
    """Dossier « À identifier » : le nom corrigé va dans les infos, la fiche et le suivi ; les documents ne bougent pas."""
    from app.dossier import A_IDENTIFIER
    from app.serveur import app
    from app.validation import _infos, lister_dossiers, renommer

    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", dossier_pret.parent.parent)
    monkeypatch.setattr("app.validation.tous_les_dossiers", lambda racine=None: [dossier_pret])
    from app.securite import ecrire_texte

    dossier_valide(dossier_pret, spontanee=False)
    ecrire_texte(fichier(dossier_pret, "fiche.md"), "## Poste\n\n- **Entreprise** : À identifier\n- **Poste** : Stage\n"
                 "\n## Entreprise\n\n- Une entreprise.\n")
    suivi.ajouter_depuis_dossier(dossier_pret)
    mail_avant = lire_texte(fichier(dossier_pret, "mail.txt"))

    for vide in ("", "   ", A_IDENTIFIER):
        with pytest.raises(ValueError, match="nom de l'entreprise"):
            renommer(dossier_pret, vide)
    renommer(dossier_pret, "  Entreprise   Corrigée ", "Stage développeur")
    infos = _infos(dossier_pret)
    assert (infos["entreprise"], infos["poste"]) == ("Entreprise Corrigée", "Stage développeur")
    fiche = lire_texte(fichier(dossier_pret, "fiche.md"))
    assert "- **Entreprise** : Entreprise Corrigée\n- **Poste** : Stage développeur\n" in fiche
    assert "- Une entreprise." in fiche
    assert [(l["entreprise"], l["poste"]) for l in suivi.lister()] == [("Entreprise Corrigée", "Stage développeur")]
    assert lire_texte(fichier(dossier_pret, "mail.txt")) == mail_avant

    renommer(dossier_pret, "Autre Nom")  # poste vide : on garde l'ancien
    assert _infos(dossier_pret)["poste"] == "Stage développeur"

    r = app.test_client().put(f"/api/dossiers/{dossier_pret.name}/nom", json={"entreprise": "Par la route", "poste": ""})
    assert r.status_code == 200 and lister_dossiers()[0]["entreprise"] == "Par la route"
    assert app.test_client().put(f"/api/dossiers/{dossier_pret.name}/nom", json={"entreprise": ""}).status_code == 400
