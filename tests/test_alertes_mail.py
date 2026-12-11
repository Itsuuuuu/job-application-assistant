"""Alertes emploi par mail : lecture seule de ta boîte, offres extraites par le code. Fausse boîte mail, aucun vrai accès."""

from datetime import date
from email.message import EmailMessage

import pytest

from app import envoi
from app.memoire import Memoire
from app.recherche import ParametresRecherche, lancer_recherche
from app.sources import alertes_mail

LE_HAVRE = (49.4944, 0.1079)


def mail(expediteur: str, html: str = "", texte: str = "", jour: str = "Fri, 17 Oct 2026 08:00:00 +0200") -> EmailMessage:
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"] = expediteur, "Nouvelles offres pour vous", jour
    if html:
        m.set_content("version texte")
        m.add_alternative(html, subtype="html")
    else:
        m.set_content(texte)
    return m


INDEED = mail("Indeed <alert@indeed.com>", """
<table><tr><td><a href="https://fr.indeed.com/rc/clk/dl?jk=0123456789abcdef&from=ja">Technicien support informatique H/F</a></td></tr>
<tr><td>Port Numérique</td></tr><tr><td>Le Havre (76)</td></tr><tr><td>Il y a 2 jours</td></tr>
<tr><td><a href="https://fr.indeed.com/rc/clk/dl?jk=fedcba9876543210">Alternance administrateur réseaux</a></td></tr>
<tr><td>Nouveau</td></tr><tr><td>Acme SAS</td></tr><tr><td>Rouen</td></tr>
<tr><td><a href="https://fr.indeed.com/jobs?q=informatique">Voir toutes les offres</a></td></tr>
<tr><td><a href="https://fr.indeed.com/unsubscribe">Se désabonner</a></td></tr></table>""")

LINKEDIN = mail("LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>", """
<div><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trk=eml"><img src="logo.png"></a></div>
<div><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trk=eml">Stage - Cybersécurité</a></div>
<div>Wavestone · Paris</div><div>Candidature simplifiée</div>""")

WTTJ = mail("Welcome to the Jungle <hello@welcometothejungle.com>", """
<p><a href="https://www.welcometothejungle.com/fr/companies/le-port-numerique/jobs/alternance-devops_le-havre">Alternance DevOps</a></p>
<p>Le Havre</p>""")

SAFRAN = mail("Safran <noreply@safran-group.com>", """
<p><a href="https://www.safran-group.com/fr/offres/france/le-havre/apprenti-informatique-fh-161234">Apprenti(e) informatique F/H</a></p>
<p>Safran Nacelles</p><p>Gonfreville-l'Orcher</p>""")

THALES = mail("Thales Recrutement <talents@thalesgroup.com>", """
<p><a href="https://careers.thalesgroup.com/fr/fr/job/R0123/Stage-reseaux">Stage réseaux et sécurité</a></p>
<p>Thales · Brest</p><p><a href="https://www.thalesgroup.com/fr">Notre groupe</a></p>""")

TEXTE = mail("APEC <offres@apec.fr>", texte="Ingénieur systèmes junior\nhttps://www.apec.fr/candidat/recherche-emploi.html/emploi/detail-offre/176543210W\n")


def test_offres_lues_dans_les_mails_d_alerte():
    indeed = alertes_mail.extraire(INDEED)
    assert [(o.id, o.titre, o.entreprise, o.ville) for o in indeed] == [
        ("alertes_mail:indeed:0123456789abcdef", "Technicien support informatique H/F", "Port Numérique", "Le Havre (76)"),
        ("alertes_mail:indeed:fedcba9876543210", "Alternance administrateur réseaux", "Acme SAS", "Rouen"),
    ]  # « Voir toutes les offres » et « Se désabonner » ne sont pas des offres
    assert indeed[0].contrat == "" and indeed[1].contrat == "alternance"
    assert indeed[0].date_publication == date(2026, 10, 17)
    assert "Alerte Indeed reçue le 2026-10-17" in indeed[0].description
    linkedin = alertes_mail.extraire(LINKEDIN)
    assert [(o.id, o.titre, o.entreprise, o.contrat) for o in linkedin] == [
        ("alertes_mail:linkedin:4012345678", "Stage - Cybersécurité", "Wavestone · Paris", "stage")]  # image du lien ignorée
    assert alertes_mail.extraire(WTTJ)[0].entreprise == "Le Port Numerique"
    safran = alertes_mail.extraire(SAFRAN)[0]
    assert (safran.id, safran.entreprise, safran.contrat) == ("alertes_mail:safran:161234", "Safran", "alternance")
    assert alertes_mail.extraire(TEXTE)[0].id == "alertes_mail:apec:176543210W"


def test_expediteur_ajoute_par_toi():
    assert alertes_mail.extraire(THALES) == []  # inconnu : rien, sauf si tu l'ajoutes
    offres = alertes_mail.extraire(THALES, ["thalesgroup.com"])
    assert [o.titre for o in offres] == ["Stage réseaux et sécurité"] and offres[0].id.startswith("alertes_mail:autre:")


class FausseBoite:
    """Boîte IMAP simulée : note chaque commande, refuse tout ce qui n'est pas de la lecture."""

    commandes = []
    mails = [INDEED, SAFRAN]

    def __init__(self, hote, port, **o):
        FausseBoite.commandes = [("connexion", hote, port)]

    def login(self, adresse, mot_de_passe):
        self.commandes.append(("login", adresse))

    def select(self, dossier, readonly=False):
        self.commandes.append(("select", dossier, readonly))
        return "OK", [b"2"]

    def search(self, charset, *criteres):
        self.commandes.append(("search",) + criteres)
        trouves = {"indeed.com": b"1", "safran-group.com": b"2"}.get(criteres[3].strip('"'), b"")
        return "OK", [trouves]

    def fetch(self, numero, quoi):
        self.commandes.append(("fetch", numero, quoi))
        return "OK", [(b"1", bytes(self.mails[int(numero) - 1]))]

    def logout(self):
        self.commandes.append(("logout",))

    def __getattr__(self, nom):  # store, expunge, copy, move, append… : jamais
        raise AssertionError(f"Commande d'écriture interdite : {nom}")


@pytest.fixture
def boite(monkeypatch):
    monkeypatch.setattr("smtplib.SMTP_SSL", lambda *a, **k: type("S", (), {"login": lambda *a: None, "quit": lambda *a: None})())
    monkeypatch.setattr("imaplib.IMAP4_SSL", FausseBoite)
    envoi.configurer("camille.test@gmail.com", "abcdefghijklmnop", lire_alertes=True)
    return FausseBoite


def test_lecture_seule_des_14_derniers_jours(boite):
    config, mdp = alertes_mail._config()
    mails = alertes_mail.lire_mails(config, mdp, aujourd_hui=date(2026, 10, 18))
    assert len(mails) == 2
    commandes = boite.commandes
    assert commandes[0] == ("connexion", "imap.gmail.com", 993)
    assert ("select", "INBOX", True) in commandes  # lecture seule
    assert all(c[2] == "(BODY.PEEK[])" for c in commandes if c[0] == "fetch")  # rien n'est marqué comme lu
    recherches = [c for c in commandes if c[0] == "search"]
    assert recherches[0] == ("search", "SINCE", "04-Oct-2026", "FROM", '"indeed.com"')
    assert commandes[-1] == ("logout",)


def test_recherche_complete_puis_doublons(boite, tmp_path):
    # Mails de test datés d'octobre 2026 : âge maximal large pour que le test ne dépende pas du jour où il tourne.
    parametres = ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="maintenant", rayon_km=30,
                                     age_max_jours=3650)
    with Memoire(tmp_path / "offres.db") as memoire:
        premiere = lancer_recherche(parametres, sources=[alertes_mail], geocoder=lambda v: LE_HAVRE, memoire=memoire)
        assert sorted(o.titre for o in premiere.nouvelles) == [
            "Alternance administrateur réseaux", "Apprenti(e) informatique F/H",
            "Technicien support informatique H/F"]  # contrat inconnu : gardé, Claude jugera
        seconde = lancer_recherche(parametres, sources=[alertes_mail], geocoder=lambda v: LE_HAVRE, memoire=memoire)
        assert seconde.nouvelles == [] and seconde.deja_connues == 3  # mêmes mails relus : rien de nouveau


def test_source_coupee_sans_boite_ou_sans_la_case(monkeypatch):
    assert not alertes_mail.configuree()
    monkeypatch.setattr("smtplib.SMTP_SSL", lambda *a, **k: type("S", (), {"login": lambda *a: None, "quit": lambda *a: None})())
    envoi.configurer("camille.test@gmail.com", "abcdefghijklmnop")  # envoi seulement
    assert not alertes_mail.configuree()


def test_via_le_site_de_l_alerte():
    assert alertes_mail.site_de("alertes_mail:indeed:0123") == "Indeed"
    assert alertes_mail.site_de("alertes_mail:autre:abc") == "alerte mail"
