"""Onglet « Entretien » : annuaire officiel (0 token) puis recherche de l'IA sur ton clic, avec sources. Sans réseau."""

import json

import pytest

from app import entretien, securite
from app.dossier import fichier
from app.entretien import donnees_officielles as vraies_donnees_officielles  # avant le blocage du conftest

API = {"results": [{"nom_complet": "ACME INDUSTRIE", "siren": "123456789", "section_activite_principale": "J",
                    "activite_principale": "62.02A", "tranche_effectif_salarie": "21", "annee_tranche_effectif_salarie": "2023",
                    "categorie_entreprise": "PME", "date_creation": "2009-03-01", "etat_administratif": "A",
                    "nombre_etablissements_ouverts": 2, "siege": {"adresse": "1 RUE DU PORT 76600 LE HAVRE"},
                    "dirigeants": [{"nom": "DURAND", "prenoms": "ALEX", "qualite": "Président de SAS"}]}]}


class Reponse:
    ok = True

    def __init__(self, donnees):
        self.donnees = donnees

    def json(self):
        return self.donnees


REPONSE_IA = json.dumps({
    "site_officiel": "https://acme-industrie.fr", "en_bref": "Acme conçoit des logiciels portuaires.",
    "activite": ["Logiciels logistiques"],
    "chiffres": [{"texte": "80 salariés en 2025", "source": "https://acme-industrie.fr/a-propos"},
                 {"texte": "Chiffre sans source", "source": ""}],
    "actualites": [{"date": "2026-09", "texte": "Agence à Rouen", "source": "javascript:alert(1)"}],
    "culture": ["Petites équipes"], "concurrents": ["Beta"], "poste": ["API REST"],
    "ce_qu_elle_m_apporte": "Des API en production, avec revues de code.",
    "ce_que_je_lui_apporte": "J'ai conçu le Projet Solo de [CANDIDAT].",
    "questions_probables": [{"question": "Un projet dont vous êtes fier ?", "piste": "Projet Solo, signé [CANDIDAT]"}],
    "questions_a_poser": ["Comment se passe l'intégration ?"],
    "sources": ["https://acme-industrie.fr/a-propos", "javascript:alert(1)"]})


def test_annuaire_officiel():
    appels = []

    def get(url, params=None, **k):
        appels.append(params)
        return Reponse(API)

    o = vraies_donnees_officielles("Acme Industrie SAS", get=get)
    assert appels == [{"q": "Acme Industrie", "per_page": 1}]  # forme juridique retirée
    assert o["siren"] == "123456789" and o["effectif"] == "50 à 99 salariés (2023)"
    assert o["activite"] == "Information et communication – code NAF 62.02A" and o["categorie"] == "PME"
    assert o["dirigeants"] == ["Alex Durand (Président de SAS)"]
    assert o["lien"] == "https://annuaire-entreprises.data.gouv.fr/entreprise/123456789"
    assert vraies_donnees_officielles("", get=get) is None
    assert vraies_donnees_officielles("Inconnue", get=lambda *a, **k: Reponse({"results": []})) is None


def test_fiche_sans_invention_ni_lien_piege():
    f = entretien.lire_fiche("Voici : " + REPONSE_IA)
    assert [c.texte for c in f.chiffres] == ["80 salariés en 2025"]  # le chiffre sans source est retiré
    assert f.actualites == [] and f.sources == ["https://acme-industrie.fr/a-propos"]  # « javascript: » jamais gardé
    assert entretien.lire_fiche(REPONSE_IA.replace("https://acme-industrie.fr\"", "https://fr.indeed.com/acme\"")).site_officiel == ""
    with pytest.raises(ValueError, match="pas renvoyé"):
        entretien.lire_fiche("Désolé, je ne peux pas.")


def test_preparer_automatique(dossier_pret, monkeypatch):
    monkeypatch.setattr(entretien, "donnees_officielles", lambda *a, **k: {"nom": "ACME", "siren": "123456789"})
    envoye = {}

    def faux(message, modele, delai, outils):
        envoye.update(message=message, outils=outils, modele=modele)
        return REPONSE_IA, {"entree": 1, "sortie": 1}

    donnees = entretien.preparer(dossier_pret, lancer=faux)
    assert envoye["outils"] == "WebSearch,WebFetch" and envoye["modele"] == "sonnet"
    assert "ACME" in envoye["message"] and "extraits_profil.yaml" in envoye["message"]  # extraits, pas le profil entier
    assert donnees["fiche"]["en_bref"].startswith("Acme") and donnees["officielles"]["siren"] == "123456789"
    assert securite.est_chiffre(fichier(dossier_pret, "entretien.json"))
    assert entretien.lire(dossier_pret) == donnees


def test_copier_coller_masque_puis_relu(dossier_pret, profil, monkeypatch):
    monkeypatch.setattr("app.masque._identite.__defaults__", (profil,))
    message = entretien.consigne_copier_coller(dossier_pret)
    assert "Camille" not in message and "entretien.json" in message
    fichier(dossier_pret, "entretien.json").write_text(REPONSE_IA)  # écrit en clair par Claude Code
    donnees = entretien.lire(dossier_pret)
    assert donnees["fiche"]["questions_probables"][0]["piste"] == "Projet Solo, signé Camille Test"  # repère remis
    assert donnees["fiche"]["ce_que_je_lui_apporte"] == "J'ai conçu le Projet Solo de Camille Test."
    assert donnees["fiche"]["ce_qu_elle_m_apporte"].startswith("Des API")
    assert securite.est_chiffre(fichier(dossier_pret, "entretien.json"))
    assert entretien.lire(dossier_pret) == donnees  # relu tel quel ensuite


def test_routes(dossier_pret, monkeypatch):
    from app.serveur import app

    monkeypatch.setattr("app.serveur._dossier", lambda id_: dossier_pret)
    client = app.test_client()
    assert client.get("/api/dossiers/x/entretien").get_json() == {"entretien": None, "automatique": False}
    reponse = client.post("/api/dossiers/x/entretien").get_json()
    assert reponse["entretien"] is None and "recherche web" in reponse["consigne"]
