"""Sources ajoutées : La Bonne Boîte, Adzuna, pages carrières. Aucune vraie requête réseau : réponses simulées."""

import json

import pytest
import requests

from app.memoire import Memoire
from app.recherche import ParametresRecherche, lancer_recherche
from app.sources import a_utiliser, adzuna, carrieres, commun, himalayas, la_bonne_boite, remotive
from app.sources.commun import ErreurSource
from tests.test_spontanees import entreprise as entreprise_lba

LE_HAVRE = (49.4944, 0.1079)
PARIS = (48.8566, 2.3522)


class Reponse:
    def __init__(self, donnees=None, status=200, texte=None, headers=None):
        self.status_code, self._donnees, self.headers = status, donnees, headers or {}
        self.text = texte if texte is not None else json.dumps(donnees)
        self.ok = status < 400

    def json(self):
        return self._donnees

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture
def reseau(monkeypatch):
    """Remplace internet : `reseau.routes[motif] = réponse` ; chaque appel est noté dans `reseau.appels`."""

    class Reseau:
        routes, appels = {}, []

        def repondre(self, methode, url, **options):
            self.appels.append((methode, url, options))
            for motif, reponse in self.routes.items():
                if motif in url:
                    return reponse(url, options) if callable(reponse) else reponse
            raise requests.ConnectionError(f"pas de route simulée pour {url}")

    r = Reseau()
    r.routes, r.appels = {}, []
    monkeypatch.setattr(requests, "request", r.repondre)
    monkeypatch.setattr(requests, "get", lambda url, **o: r.repondre("GET", url, **o))
    monkeypatch.setattr(requests, "post", lambda url, **o: r.repondre("POST", url, **o))
    commun.commune_exacte.cache_clear()
    r.routes["geo.api.gouv.fr"] = lambda url, o: Reponse(
        {"Paris": [{"nom": "Paris", "centre": {"coordinates": [PARIS[1], PARIS[0]]}}],
         "Le Havre": [{"nom": "Le Havre", "centre": {"coordinates": [LE_HAVRE[1], LE_HAVRE[0]]}}],
         }.get(o["params"]["nom"], [{"nom": "Londinières", "centre": {"coordinates": [1.4, 49.8]}}]))
    return r


@pytest.fixture
def parametres():
    return ParametresRecherche(ville="Le Havre", types_contrat=["stage", "cdi"], disponibilite="dès janvier 2027",
                               rayon_km=30, mots_cles="", domaines=["Réseaux"], romes="M1810,M1801")


@pytest.fixture
def memoire(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        yield m


@pytest.fixture
def cles(monkeypatch):
    for nom in ("FT_CLIENT_ID", "FT_CLIENT_SECRET", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.setenv(nom, f"valeur-{nom.lower()}")


# --- Choix des sources ---------------------------------------------------------------------

def test_sources_choisies_selon_contrats_cles_et_interrupteurs(monkeypatch, cles):
    monkeypatch.setenv("LBA_API_KEY", "x" * 30)
    noms = lambda contrats, coupees=(): [s.NOM for s in a_utiliser(contrats, list(coupees))[0]]
    assert noms(["alternance"]) == ["la_bonne_alternance", "adzuna"]  # La Bonne Boîte : stage et CDI seulement
    assert noms(["stage"]) == ["la_bonne_boite", "adzuna"]
    assert noms(["stage", "alternance"], ["adzuna"]) == ["la_bonne_alternance", "la_bonne_boite"]


def test_source_facultative_sans_cle_ignoree_en_silence(monkeypatch):
    sources, messages = a_utiliser(["alternance", "stage", "cdi"], [])
    assert sources == []  # aucune clé, aucune page carrières suivie
    assert messages == ["La Bonne Alternance n'est pas configurée : va dans Réglages > Configuration."]


# --- La Bonne Boîte ----------------------------------------------------------------------

ITEM_LBB = {"siret": "35157713500087", "company_name": "L'AUTRE INFORMATIQUE", "city": "Le Havre", "postcode": "76600",
            "naf": "6201Z", "naf_label": "Programmation informatique", "headcount_min": "1", "headcount_max": "2",
            "location": {"lat": 49.49, "lon": 0.11}, "rome": "M1805"}


def test_la_bonne_boite_jeton_reutilise_et_entreprises(reseau, cles, parametres):
    reseau.routes["access_token"] = Reponse({"access_token": "J1", "expires_in": 1499})
    reseau.routes["labonneboite"] = Reponse({"hits": 1, "items": [ITEM_LBB]})
    for _ in range(2):
        offres, entreprises = la_bonne_boite.chercher(parametres, *LE_HAVRE)
    jetons = [a for a in reseau.appels if "access_token" in a[1]]
    assert len(jetons) == 1  # un seul jeton pour deux recherches
    assert jetons[0][2]["data"]["scope"] == "search office api_labonneboitev2"
    recherche = [a for a in reseau.appels if "labonneboite" in a[1]][0][2]
    assert recherche["params"]["rome"] == ["M1810", "M1801"] and recherche["params"]["distance"] == 30
    assert recherche["headers"]["Authorization"] == "Bearer J1"
    e = entreprises[0]
    assert offres == [] and e.id == "siret:35157713500087" and e.taille == "1-2"
    assert e.activite == "Programmation informatique (6201Z)" and e.url.endswith("/etablissement/35157713500087")


def test_meme_entreprise_par_deux_sources_une_seule_fois(reseau, cles, parametres, memoire):
    from tests.test_recherche import FausseSource

    reseau.routes["access_token"] = Reponse({"access_token": "J1", "expires_in": 1499})
    reseau.routes["labonneboite"] = Reponse({"items": [ITEM_LBB]})
    bilan = lancer_recherche(parametres, sources=[FausseSource([], [entreprise_lba()]), la_bonne_boite],
                             geocoder=lambda v: LE_HAVRE, memoire=memoire)
    assert [e.id for e in bilan.entreprises] == ["siret:35157713500087"] and bilan.entreprises_deja_connues == 1


def test_identifiants_refuses_message_clair(reseau, cles):
    reseau.routes["access_token"] = Reponse({"error": "invalid_client"}, status=401)
    ok, message = la_bonne_boite.tester({"FT_CLIENT_ID": "a", "FT_CLIENT_SECRET": "b"})
    assert not ok and "refuse la clé" in message and "associée à ton application" in message


# --- Adzuna --------------------------------------------------------------------------------

def annonce(id_, titre, lat=49.49, lon=0.11):
    return {"id": id_, "title": titre, "company": {"display_name": "Port Numérique"},
            "location": {"display_name": "Le Havre, Seine-Maritime"}, "latitude": lat, "longitude": lon,
            "description": "Support et <b>réseau</b>.", "redirect_url": f"https://www.adzuna.fr/details/{id_}",
            "created": "2026-10-10T08:00:00Z"}


def test_adzuna_une_requete_par_contrat_et_contrat_lu_dans_l_intitule(reseau, cles, parametres):
    reseau.routes["adzuna"] = lambda url, o: Reponse({"results": [
        annonce("1", "Stage technicien réseau"), annonce("2", "Administrateur systèmes"),
        annonce("3", "Alternance technicien support")]})
    offres, _ = adzuna.chercher(parametres, *LE_HAVRE)
    requetes = [a[2]["params"] for a in reseau.appels if "adzuna" in a[1]]
    assert len(requetes) == 2  # stage + cdi
    assert requetes[0]["what_and"] == "stage" and requetes[1]["permanent"] == 1
    assert requetes[0]["what_or"] == "Réseaux" and requetes[0]["where"] == "Le Havre" and requetes[0]["distance"] == 30
    assert [(o.id, o.contrat) for o in offres] == [("adzuna:1", "stage"), ("adzuna:2", "stage"),
                                                    ("adzuna:3", "alternance")]  # ids vus une seule fois
    assert offres[0].description == "Support et réseau ." and offres[0].date_publication.isoformat() == "2026-10-10"


def test_adzuna_quota_et_sujet_vide(reseau, cles, parametres):
    reseau.routes["adzuna"] = Reponse({}, status=429, headers={"retry-after": "60"})
    with pytest.raises(ErreurSource, match="quota atteint"):
        adzuna.chercher(parametres, *LE_HAVRE)
    parametres.domaines = []
    monkey_profil = pytest.MonkeyPatch()
    monkey_profil.setattr("app.profil.charger_profil", lambda: (_ for _ in ()).throw(ValueError("pas de profil")))
    try:
        with pytest.raises(ErreurSource, match="mots-clés ou un domaine"):
            adzuna.chercher(parametres, *LE_HAVRE)
    finally:
        monkey_profil.undo()


# --- Pages carrières ------------------------------------------------------------------------

@pytest.mark.parametrize("lien, attendu", [
    ("https://boards.greenhouse.io/doctolib", ("greenhouse", "doctolib")),
    ("https://job-boards.eu.greenhouse.io/qonto/jobs/123", ("greenhouse", "qonto")),
    ('<script src="https://boards.greenhouse.io/embed/job_board/js?for=alan"></script>', ("greenhouse", "alan")),
    ("https://jobs.lever.co/mirakl", ("lever", "mirakl")),
    ("https://jobs.eu.lever.co/swile/abc", ("lever", "eu:swile")),
    ("https://jobs.ashbyhq.com/pennylane", ("ashby", "pennylane")),
    ("https://ledger.recruitee.com/o/stage", ("recruitee", "ledger")),
    ("https://acme.jobs.personio.de/job/42", ("personio", "acme")),
    ("https://www.welcometothejungle.com/fr/companies/x", None),
])
def test_outil_reconnu_d_apres_le_lien(lien, attendu):
    assert carrieres.reconnaitre(lien) == attendu


def test_ajout_depuis_la_page_carrieres_du_site(reseau):
    reseau.routes["acme.fr/carrieres"] = Reponse(texte='<iframe src="https://jobs.lever.co/acme?embed"></iframe>')
    reseau.routes["api.lever.co/v0/postings/acme"] = Reponse([{"id": "a1", "text": "Stage réseau"}])
    entree = carrieres.ajouter("https://acme.fr/carrieres", "Acme")
    assert entree["id"] == "lever:acme" and entree["offres"] == 1 and entree["nom"] == "Acme"
    assert [e["id"] for e in carrieres.lister()] == ["lever:acme"]
    carrieres.ajouter("https://jobs.lever.co/acme", "Acme bis")  # même entreprise : remplacée, pas doublée
    assert [e["nom"] for e in carrieres.lister()] == ["Acme bis"]
    carrieres.supprimer("lever:acme")
    assert carrieres.lister() == []


def test_page_sans_outil_connu_refusee(reseau):
    reseau.routes["exemple.fr"] = Reponse(texte="<html>Nos offres : écrivez-nous</html>")
    with pytest.raises(ValueError, match="Ajoute plutôt ses offres à la main"):
        carrieres.ajouter("https://exemple.fr/jobs")


def test_lieu_et_contrat_des_annonces(reseau):
    assert carrieres.situer("Paris, France", "", False)[:2] == PARIS
    assert carrieres.situer("London", "GB", False)[2] == "lieu hors de France (London)"
    assert carrieres.situer("London", "", False)[2] == "lieu hors de France ou inconnu (London)"  # pas « Londinières »
    assert carrieres.situer("Remote - France", "", False) == (None, None, "")
    assert carrieres.situer("", "", True) == (None, None, "")  # télétravail sans lieu
    assert carrieres.situer("Abu Dhabi, UAE", "", True)[2] == "lieu hors de France ou inconnu (Abu Dhabi, UAE)"
    assert carrieres.contrat("Software Engineer Intern", "") == "stage"
    assert carrieres.contrat("Développeur", "Intern") == "stage"
    assert carrieres.contrat("Alternance - Admin systèmes", "FullTime") == "alternance"
    assert carrieres.contrat("Développeur", "Contract") == "cdd"
    assert carrieres.contrat("Développeur", "FullTime") == "cdi"


def test_recherche_pages_carrieres_prefiltre_et_page_en_panne(reseau, memoire, tmp_path):
    carrieres._ecrire([{"id": "ashby:acme", "nom": "Acme", "outil": "ashby", "identifiant": "acme", "lien": "x"},
                       {"id": "greenhouse:panne", "nom": "Panne", "outil": "greenhouse", "identifiant": "panne",
                        "lien": "y"}])
    reseau.routes["posting-api/job-board/acme"] = Reponse({"jobs": [
        {"id": "1", "title": "Stage administrateur réseau", "location": "Le Havre", "employmentType": "Intern",
         "jobUrl": "https://jobs.ashbyhq.com/acme/1", "descriptionPlain": "Réseaux et Linux."},
        {"id": "2", "title": "Stage data", "location": "London", "employmentType": "Intern",
         "address": {"postalAddress": {"addressCountry": "United Kingdom"}}},
        {"id": "3", "title": "Stage caché", "location": "Le Havre", "isListed": False},
    ]})
    reseau.routes["boards-api.greenhouse.io/v1/boards/panne"] = Reponse({}, status=500)
    parametres = ParametresRecherche(ville="Le Havre", types_contrat=["stage"], disponibilite="maintenant", rayon_km=30)
    bilan = lancer_recherche(parametres, sources=[carrieres], geocoder=lambda v: LE_HAVRE, memoire=memoire)
    assert [o.id for o in bilan.nouvelles] == ["ashby:acme:1"] and bilan.nouvelles[0].entreprise == "Acme"
    assert [r for _, r in bilan.ecartees] == ["lieu hors de France (London)"]
    assert any("Page carrières Panne" in e and "erreur 500" in e for e in bilan.erreurs)


# --- Écran Sources ---------------------------------------------------------------------------

def test_ecran_sources_cles_jamais_renvoyees(client_sources, monkeypatch, tmp_path):
    monkeypatch.setattr("app.sources.adzuna.tester", lambda c: (c["ADZUNA_APP_KEY"] == "bonne-cle", "Clé refusée."))
    sources = {s["id"]: s for s in client_sources.get("/api/sources").get_json()}
    assert list(sources) == ["la_bonne_alternance", "la_bonne_boite", "fonction_publique", "carrieres", "adzuna",
                             "himalayas", "remotive", "alertes_mail"]
    assert sources["adzuna"]["etat"] == "facultatif" and sources["la_bonne_alternance"]["etat"] == "a_faire"
    assert [c["nom"] for c in sources["adzuna"]["cles"]] == ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
    refus = client_sources.put("/api/sources/adzuna", json={"cles": {"ADZUNA_APP_ID": "abcdef", "ADZUNA_APP_KEY": "mauvaise"}})
    assert refus.status_code == 400 and "refusée" in refus.get_json()["erreur"]
    ok = client_sources.put("/api/sources/adzuna", json={"cles": {"ADZUNA_APP_ID": "abcdef", "ADZUNA_APP_KEY": "bonne-cle"}})
    assert ok.status_code == 200 and "bonne-cle" not in ok.get_data(as_text=True)  # la clé ne revient jamais
    import keyring

    assert keyring.get_password("assistant-candidature-cles", "ADZUNA_APP_KEY") == "bonne-cle"
    assert not (tmp_path / ".env").exists()
    coupe = client_sources.put("/api/sources/adzuna", json={"actif": False}).get_json()
    assert {s["id"]: s for s in coupe["sources"]}["adzuna"]["actif"] is False
    assert client_sources.get("/api/reglages").get_json()["sources_desactivees"] == ["adzuna"]


@pytest.fixture
def client_sources():
    from app.serveur import app

    app.config["TESTING"] = True
    return app.test_client()


# --- Fonction publique (open data), Himalayas, Remotive ---------------------------------------

CSV_FP = ("Organisme de rattachement;Référence;Versant;Métier;Statut du poste;Nature de l'emploi;Durée du contrat;"
          "Intitulé du poste;Localisation du poste;Lieu d'affectation;Niveau d'études;Niveau d'expérience min. requis;"
          "Date de vacance de l'emploi;Date de début de publication par défaut;Date de fin de publication par défaut;"
          "Date de première publication;Spécialisation;Télétravail;Management;Employeur;Catégorie;Temps Plein;"
          "Durée du poste;Langues;Niveaux;Lieu d'affectation (sans géolocalisation);Avis de vacances au JO;"
          "Compétences attendues;Documents à transmettre;Nature de contrat\n"
          "Ville du Havre;O076;FPT;Administrateur systèmes et réseaux;Vacant;Emploi ouvert aux contractuels;;"
          "Apprenti administrateur réseaux (H/F);Seine-Maritime (76);Hôtel de ville : 76600 Le Havre;;;;01/09/2026;"
          "31/12/2026;01/09/2026;;Oui;;Ville du Havre;Catégorie B;Oui;;;;Le Havre;;\"Réseaux, Linux\nsupervision\";;\n"
          "Ville de Caen;O014;FPT;Cuisinier;Vacant;Titulaires;;Cuisinier (H/F);Calvados (14);14000 Caen;;;;"
          "01/09/2026;31/12/2026;01/09/2026;;;;;Catégorie C;Oui;;;;Caen;;Cuisine;;\n"
          "Ville de Rouen;O075;FPT;Technicien réseaux;Vacant;Titulaires;;Technicien réseaux;Seine-Maritime (76);"
          "76000 Rouen;;;;01/01/2026;31/01/2026;01/01/2026;;;;;Catégorie B;Oui;;;;Rouen;;Réseaux;;\n")


class FauxFlux:
    def __init__(self, texte):
        import io

        self.raw = io.BytesIO(texte.encode("utf-8"))

    def raise_for_status(self):
        pass


def test_fonction_publique_flux_cache_sujet_et_lieu(monkeypatch, reseau, parametres):
    from datetime import date

    from app.sources import fonction_publique

    telechargements = []
    monkeypatch.setattr(fonction_publique, "url_du_fichier", lambda: "https://static.data.gouv.fr/offres.csv")
    monkeypatch.setattr(fonction_publique.requests, "get",
                        lambda url, **o: telechargements.append(url) or FauxFlux(CSV_FP))
    monkeypatch.setattr(fonction_publique, "date", type("D", (), {"today": staticmethod(lambda: date(2026, 10, 18))}))
    monkeypatch.setattr(fonction_publique, "commune_par_code_postal", lambda cp: LE_HAVRE if cp == "76600" else None)
    publiees = fonction_publique.offres_publiees()
    assert [o["ref"] for o in publiees] == ["O076", "O014"]  # l'offre de Rouen n'est plus publiée
    assert publiees[0]["competences"] == "Réseaux, Linux\nsupervision"  # texte sur plusieurs lignes bien lu
    fonction_publique.offres_publiees()
    assert len(telechargements) == 1  # gardé une semaine : un seul téléchargement
    offres, _ = fonction_publique.chercher(parametres, *LE_HAVRE)  # domaine « Réseaux »
    assert [(o.id, o.contrat, o.lat) for o in offres] == [("fonction_publique:O076", "alternance", LE_HAVRE[0])]
    assert offres[0].url == "https://choisirleservicepublic.gouv.fr/offre-emploi/reference-O076/"
    assert "Compétences attendues : Réseaux, Linux supervision" in offres[0].description


def test_himalayas_france_contrat_et_seniorite(reseau, parametres):
    reseau.routes["himalayas.app"] = lambda url, o: Reponse({"jobs": [
        {"title": "Junior Network Engineer", "companyName": "Acme", "guid": "https://himalayas.app/j/1",
         "applicationLink": "https://himalayas.app/j/1/apply", "description": "<p>Réseaux</p>", "pubDate": "1792087770",
         "seniority": ["Entry-level"]},
        {"title": "Senior Network Engineer", "companyName": "Acme", "guid": "https://himalayas.app/j/2",
         "applicationLink": "https://himalayas.app/j/2/apply", "seniority": ["Senior"]}]})
    offres, _ = himalayas.chercher(parametres, *LE_HAVRE)
    requetes = [a[2]["params"] for a in reseau.appels if "himalayas" in a[1]]
    assert [(r["employment_type"], r["q"]) for r in requetes] == [("Intern", "network"), ("Full Time", "network")]
    assert requetes[0]["country"] == "France"
    assert [o.id for o in offres] == ["himalayas:https://himalayas.app/j/1", "himalayas:https://himalayas.app/j/2"]
    assert offres[0].url == "https://himalayas.app/j/1/apply" and offres[1].ecart == "poste senior ou de direction"


def test_mots_traduits_pour_les_sites_en_anglais():
    from app.sources.commun import mots_en_anglais

    assert mots_en_anglais(["Réseaux", "Cybersécurité", "Linux", "Développement web"]) == [
        "network", "security", "cybersecurity", "Linux", "web developer"]


def test_remotive_une_lecture_toutes_les_6_heures_et_lieu(reseau, parametres):
    reseau.routes["remotive.com"] = Reponse({"jobs": [
        {"id": 1, "title": "Network Support Engineer", "company_name": "A", "category": "Customer Service", "tags": [],
         "job_type": "full_time", "candidate_required_location": "Europe", "url": "https://remotive.com/j/1",
         "publication_date": "2026-10-10T08:00:00"},
        {"id": 2, "title": "Network intern", "company_name": "B", "category": "Réseaux", "job_type": "internship",
         "candidate_required_location": "USA Only", "url": "https://remotive.com/j/2"},
        {"id": 3, "title": "Designer", "company_name": "C", "category": "Design", "candidate_required_location": "France"}]})
    offres, _ = remotive.chercher(parametres, *LE_HAVRE)
    remotive.chercher(parametres, *LE_HAVRE)
    assert len([a for a in reseau.appels if "remotive" in a[1]]) == 1  # gardé 6 heures
    assert [(o.id, o.contrat, o.ecart) for o in offres] == [("remotive:1", "cdi", ""),
                                                             ("remotive:2", "stage", "télétravail réservé à : USA Only")]


def test_himalayas_offre_reservee_a_un_autre_pays():
    from app.sources import himalayas

    base = {"title": "DevSecOps Engineer Internship", "companyName": "Metasys", "guid": "g1", "description": "Remote."}
    assert himalayas.convertir(base | {"locationRestrictions": ["United States"]}, "stage").ecart.startswith("réservée aux résidents de : United States")
    assert himalayas.convertir(base | {"locationRestrictions": ["France"]}, "stage").ecart == ""
    assert himalayas.convertir(base | {"locationRestrictions": ["Spain", "France", "Italy"]}, "stage").ecart == ""
    assert himalayas.convertir(base | {"locationRestrictions": []}, "stage").ecart == ""  # ouverte à tous


def test_communes_en_un_seul_telechargement(monkeypatch, tmp_path):
    """300 codes postaux ne font plus 300 requêtes : une seule liste, gardée sur le disque 30 jours."""
    from functools import lru_cache

    from app.sources import commun

    appels = []
    liste = [{"nom": "Montivilliers", "codesPostaux": ["76290"], "centre": {"coordinates": [0.19, 49.54]}, "population": 15000},
             {"nom": "Le Havre", "codesPostaux": ["76600", "76610"], "centre": {"coordinates": [0.11, 49.49]}, "population": 166000},
             {"nom": "Fontaine-la-Mallet", "codesPostaux": ["76290"], "centre": {"coordinates": [0.14, 49.53]}, "population": 2700}]
    monkeypatch.setattr(commun, "COMMUNES", tmp_path / "communes.json.gz")
    monkeypatch.setattr(commun.requests, "get", lambda url, **o: appels.append(url) or Reponse(liste))
    monkeypatch.setattr(commun, "_table", lru_cache(maxsize=1)(commun._table.vraie))  # la vraie (conftest la coupe)
    assert commun._table()[0]["76290"] == (49.54, 0.19)  # la plus peuplée du code postal
    par_code, par_nom = commun._table()
    assert par_code["76610"] == (49.49, 0.11) and par_nom["le havre"] == (49.49, 0.11) and len(appels) == 1


def test_communes_un_echec_reseau_n_est_pas_garde(monkeypatch):
    """Panne passagère : un second essai ; panne longue : requêtes une par une, et nouvel essai 5 minutes plus tard."""
    from app.sources import commun

    reponses = [None, ({"76600": (49.49, 0.11)}, {})]
    monkeypatch.setattr(commun, "_table", commun._table.vraie_table)
    monkeypatch.setattr(commun, "_TABLE", {})
    monkeypatch.setattr(commun.time, "sleep", lambda s: None)
    monkeypatch.setattr(commun, "_charger_table", lambda: reponses.pop(0))
    assert commun._table()[0]["76600"] == (49.49, 0.11)  # réussi au second essai

    monkeypatch.setattr(commun, "_TABLE", {})
    monkeypatch.setattr(commun, "_charger_table", lambda: None)
    assert commun._table() is None and "echec" in commun._TABLE
    monkeypatch.setattr(commun, "_charger_table", lambda: ({"76600": (1, 2)}, {}))
    assert commun._table() is None  # pas de nouvel essai à chaque offre
    commun._TABLE["echec"] -= 301
    assert commun._table()[0]["76600"] == (1, 2)  # retenté 5 minutes plus tard


def test_domaines_a_plusieurs_mots_cherches_par_leurs_mots():
    """« Systèmes et Linux » n'est jamais écrit tel quel dans une offre : on cherche « linux », « système »…"""
    from types import SimpleNamespace

    from app.sources.commun import correspond_au_sujet, domaines_en_mots, liste_du_sujet

    p = SimpleNamespace(mots_cles="", domaines=["Systèmes et Linux", "Cybersécurité", "Support et infrastructure"])
    mots = liste_du_sujet(p)
    assert "linux" in mots and "Cybersécurité" in mots and "support informatique" in mots
    assert correspond_au_sujet("Administrateur Linux H/F", mots)
    assert not correspond_au_sujet("Agent d'accueil", mots)
    assert domaines_en_mots(["Mon domaine à moi"]) == ["Mon domaine à moi"]  # inconnu : gardé tel quel
