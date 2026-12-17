"""Adresses des candidatures spontanées : trouvées sur une page, vérifiées par le code. Jamais inventées (règle n°1)."""

import json

import pytest
import yaml

from app import adresses
from app.dossier import fichier, lire_mail
from app.ia import ErreurIA, lancer_claude
from app.reglages import Reglages, enregistrer_reglages
from app.securite import ecrire_texte, lire_texte
from tests.test_envoi import copie, dossier_valide

PAGES = {
    "https://www.acme.fr/": "<p>Bienvenue</p>",
    "https://www.acme.fr/contact": "Écrivez-nous : contact [at] acme.fr ou recrutement@acme.fr. Photo : logo@2x.png",
    "https://www.acme.fr/recrutement": "ACME (Entreprise Test) — RH : rh@acme.fr",
    "https://annuaire.exemple/acme": "Annuaire : ACME (Entreprise Test), contact rh@acme.fr",
    "https://presse.exemple/communique": "ACME (Entreprise Test) : contact presse marie.durand-petit@acme.fr",
    "https://www.data-concept.fr/mentions": "Éditeur : SIREN 123 456 789. Écrire à support@data-concept.fr",
    "https://pasla.exemple/": "Société Bidule — contact@bidule.fr",
    "https://annuaire.exemple/vide": "Rien ici",
}


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(adresses, "lire_page", lambda url: PAGES.get(url, ""))


def ia(reponse):
    appels = []

    def lancer(consigne, **options):
        appels.append((consigne, options))
        return reponse, {}

    lancer.appels = appels
    return lancer


def test_adresses_lues_dans_une_page():
    assert adresses.emails_de(PAGES["https://www.acme.fr/contact"]) == ["contact@acme.fr", "recrutement@acme.fr"]
    assert adresses.meilleure(["contact@acme.fr", "recrutement@acme.fr"]) == "recrutement@acme.fr"
    assert adresses.meilleure(["jean.dupont@acme.fr"]) is None  # personnelle : jamais utilisée
    assert adresses.meilleure(["info@autre.fr", "contact@acme.fr"], "acme.fr") == "contact@acme.fr"


def test_site_connu_sans_ia(web):
    lancer = ia("ne doit pas servir")
    resultat = adresses.trouver({"nom": "Acme", "site": "https://www.acme.fr"}, lancer)
    assert resultat == {"email": "recrutement@acme.fr", "page": "https://www.acme.fr/contact",
                        "methode": "site de l'entreprise"}
    assert lancer.appels == []  # 0 token


def test_ia_recherche_web_puis_verification(web):
    lancer = ia('Voici : {"email": "rh@acme.fr", "url": "https://www.acme.fr/recrutement"}')
    resultat = adresses.trouver({"nom": "Acme", "adresse": "Le Havre", "id": "siret:123", "site": ""}, lancer)
    assert resultat["email"] == "rh@acme.fr" and resultat["methode"] == "recherche web (vérifiée)"
    consigne, options = lancer.appels[0]
    assert options == {"modele": "haiku", "delai": 300, "outils": "WebSearch,WebFetch"}
    assert "N'invente jamais" in consigne and "SIRET : 123" in consigne


def test_page_de_l_entreprise_mais_adresse_proposee_absente(web):
    """L'IA a trouvé la bonne page (SIREN cité) mais une adresse qui n'y est pas : on prend celle qui y est écrite."""
    resultat = adresses.trouver({"nom": "Data Concept", "id": "siret:12345678900011", "site": ""},
                                ia('{"email": "invente@autre.exemple", "url": "https://www.data-concept.fr/mentions"}'))
    assert resultat == {"email": "support@data-concept.fr", "page": "https://www.data-concept.fr/mentions",
                        "methode": "page trouvée par la recherche web (vérifiée)"}


def test_adresse_sur_la_page_d_une_autre_entreprise_refusee(web):
    resultat = adresses.trouver({"nom": "Acme", "id": "siret:99999999900011", "site": ""},
                                ia('{"email": "contact@bidule.fr", "url": "https://pasla.exemple/"}'))
    assert resultat["email"] is None and "autre entreprise" in resultat["raison"]


@pytest.mark.parametrize("reponse, raison", [
    ('{"email": "recrutement@acme.fr", "url": "https://annuaire.exemple/vide"}', "introuvable sur la page citée"),
    ('{"email": null}', "aucune adresse publiée trouvée"),
    ("je ne sais pas", "aucune adresse publiée trouvée"),
])
def test_adresse_inventee_ou_personnelle_refusee(web, reponse, raison):
    resultat = adresses.trouver({"nom": "Acme", "site": ""}, ia(reponse))
    assert resultat["email"] is None and raison in resultat["raison"]


def test_adresse_personnelle_jamais_gardee(web):
    """L'IA propose prenom.nom@ : refusée ; la page est bien celle de l'entreprise, on prend l'adresse RH qui y est."""
    resultat = adresses.trouver({"nom": "Acme", "site": ""},
                                ia('{"email": "marie.durand@acme.fr", "url": "https://www.acme.fr/recrutement"}'))
    assert resultat["email"] == "rh@acme.fr"


def test_adresse_d_un_annuaire_refusee(web):
    """Annuaire d'entreprises : l'adresse y est écrite et la page cite l'entreprise, mais ce n'est pas son site
    (une adresse ainsi recopiée était périmée : « 550 Recipient not found »)."""
    resultat = adresses.trouver({"nom": "Acme", "site": ""},
                                ia('{"email": "rh@acme.fr", "url": "https://annuaire.exemple/acme"}'))
    assert resultat["email"] is None and "annuaire ou tiers" in resultat["raison"]


def test_personne_nommee_dans_un_communique_refusee(web):
    resultat = adresses.trouver({"nom": "Acme", "site": ""},
                                ia('{"email": "marie.durand-petit@acme.fr", "url": "https://presse.exemple/communique"}'))
    assert resultat["email"] is None


@pytest.mark.parametrize("email, personnelle", [
    ("jean.dupont@acme.fr", True), ("marie.durand-petit@acme.fr", True), ("anne-marie.de-la-tour@acme.fr", True),
    ("dgrh.relations_ecoles@acme.fr", False), ("recrutement.normandie@acme.fr", False), ("contact-rh@acme.fr", False),
    ("rh@acme.fr", False), ("contact@acme.fr", False),
])
def test_adresses_de_personnes_et_de_services(email, personnelle):
    assert adresses._personnelle(email) is personnelle


@pytest.mark.parametrize("email, url, ok", [
    ("dgrh@banque.fr", "https://www.recrutement.banque.fr/nous-contacter/", True),
    ("rh@acme.fr", "https://acme.fr/contact", True),
    ("dn@groupe.com", "https://www.annuaire.fr/entreprise", False),
    ("presse@chaine.fr", "https://www.chainepro.fr/contenu-de-presse/1", False),
])
def test_meme_domaine(email, url, ok):
    assert adresses.meme_domaine(email, url) is ok


def test_seuls_la_recherche_web_et_la_lecture_de_pages_sont_permises():
    with pytest.raises(ErreurIA, match="Seules la recherche web"):
        lancer_claude("x", outils="WebSearch,Bash")


@pytest.fixture
def spontanees(dossier_pret, tmp_path, monkeypatch):
    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", tmp_path / "candidatures")
    a = dossier_valide(copie(dossier_pret, tmp_path, "../candidatures/candidatures_spontanees/a"),
                       destinataire="[À COMPLÉTER : pas d'adresse dans l'offre, candidater par le lien]")
    b = dossier_valide(copie(a, tmp_path, "../candidatures/candidatures_spontanees/b"), destinataire="")
    deja = dossier_valide(copie(a, tmp_path, "../candidatures/candidatures_spontanees/c"), destinataire="rh@ok.fr")
    return a, b, deja


def test_completer_met_l_adresse_dans_le_mail_et_respecte_le_plafond(web, spontanees):
    a, b, deja = spontanees
    assert [d.name for d in adresses.sans_adresse()] == ["a", "b"]  # c a déjà une adresse
    enregistrer_reglages(Reglages(max_adresses_par_jour=1))
    adresses.completer(ia('{"email": "rh@acme.fr", "url": "https://www.acme.fr/recrutement"}'))
    assert lire_mail(a)[0] == "rh@acme.fr"
    infos = yaml.safe_load(lire_texte(fichier(a, "infos.yaml")))
    assert infos["adresse_trouvee"] == {"email": "rh@acme.fr", "page": "https://www.acme.fr/recrutement",
                                        "methode": "recherche web (vérifiée)"}
    assert lire_mail(b)[0] == ""  # plafond du jour : 1
    enregistrer_reglages(Reglages(max_adresses_par_jour=5))
    lancer = ia('{"email": null}')
    adresses.completer(lancer)
    assert len(lancer.appels) == 1  # a n'est jamais recherchée deux fois
    assert "aucune adresse publiée trouvée" in adresses.progres()["non_trouvees"][0]
    assert adresses.sans_adresse() == []  # b cherchée sans succès : laissée pour toi


def test_copier_coller_consigne_puis_import_verifie(web, spontanees):
    a, b, _ = spontanees
    consigne = adresses.consigne_copier_coller()
    assert '"a"' in consigne and '"b"' in consigne and "adresses.json" in consigne
    adresses.FICHIER_MANUEL.parent.mkdir(parents=True, exist_ok=True)
    adresses.FICHIER_MANUEL.write_text(json.dumps({
        "a": {"email": "rh@acme.fr", "url": "https://www.acme.fr/recrutement"},
        "b": {"email": "rh@acme.fr", "url": "https://annuaire.exemple/acme"}}), encoding="utf-8")
    bilan = adresses.importer()
    assert bilan == {"trouvees": ["a : rh@acme.fr"], "refusees": ["b : rh@acme.fr"]}  # b : lue sur un annuaire
    assert lire_mail(a)[0] == "rh@acme.fr" and lire_mail(b)[0] == ""


def test_canal_formulaire_pas_de_recherche_d_adresse(spontanees):
    """Entreprise importée avec un argumentaire dont le canal est un formulaire : on n'y candidate pas par mail,
    donc ni recherche d'adresse (35 000 tokens) ni envoi groupé. Un canal qui donne une adresse reste cherché."""
    a, b, _ = spontanees
    for dossier, canal in ((a, "Formulaire de candidature spontanée du site carrières"), (b, "recrutement@exemple.fr")):
        infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml"))) | {"canal": canal}
        ecrire_texte(fichier(dossier, "infos.yaml"), yaml.safe_dump(infos, allow_unicode=True))
    assert [d.name for d in adresses.sans_adresse()] == ["b"]


def test_adresse_deja_refusee_jamais_reprise(web, spontanees):
    """Un mail revenu « adresse inexistante » : la même adresse retrouvée plus tard n'est pas remise dans « À »."""
    a, b, _ = spontanees
    chemin = fichier(a, "infos.yaml")
    infos = yaml.safe_load(lire_texte(chemin)) | {"adresses_refusees": [{"email": "rh@acme.fr", "raison": "550"}]}
    ecrire_texte(chemin, yaml.safe_dump(infos, allow_unicode=True))
    enregistrer_reglages(Reglages(max_adresses_par_jour=1))
    adresses.completer(ia('{"email": "rh@acme.fr", "url": "https://www.acme.fr/recrutement"}'))
    assert not lire_mail(a)[0].startswith("rh@")
    assert "déjà refusée" in adresses.progres()["non_trouvees"][0]
