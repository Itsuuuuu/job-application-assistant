"""Étape 4 : source La Bonne Alternance, nettoyage, pré-filtre, cache SQLite et journal. Sans internet."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from app.memoire import Memoire
from app.offres import nettoyer, prefiltrer, tronquer
from app.recherche import ParametresRecherche, charger_parametres, lancer_recherche
from app.sources import ErreurSource, la_bonne_alternance

LE_HAVRE = (49.4958, 0.1312)
ROUEN = (49.4431, 1.0993)  # environ 70 km du Havre


def job_lba(id_="abc", titre="Alternant développeur", entreprise="Entreprise A", lieu=LE_HAVRE,
            description="<p>Missions&nbsp;: <b>Python</b> &amp; Linux</p>", jours=3, statut="Active"):
    """Une offre telle que renvoyée par l'API La Bonne Alternance (forme de la doc officielle)."""
    return {
        "identifier": {"id": id_, "partner_job_id": f"p-{id_}", "partner_label": "La bonne alternance"},
        "workplace": {"name": entreprise, "brand": None, "legal_name": None,
                      "location": {"address": "76600 Le Havre", "geopoint": {"type": "Point", "coordinates": [lieu[1], lieu[0]]}}},
        "apply": {"url": f"https://labonnealternance.fr/offre/{id_}", "phone": None, "recipient_id": None},
        "contract": {"start": "2027-01-04T00:00:00.000Z", "type": ["Apprentissage"]},
        "offer": {"title": titre, "description": description, "status": statut,
                  "publication": {"creation": (date.today() - timedelta(days=jours)).isoformat() + "T08:00:00.000Z"}},
    }


def offre(**kw):
    return la_bonne_alternance.convertir(job_lba(**kw))


@pytest.fixture
def parametres():
    return ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="dès janvier 2027", rayon_km=30)


@pytest.fixture
def memoire(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        yield m


# --- Nettoyage --------------------------------------------------------------

def test_nettoyer_retire_html_et_entites():
    assert nettoyer("<p>Missions&nbsp;: <b>Python</b> &amp; Linux</p><br/>Suite") == "Missions : Python & Linux Suite"


def test_tronquer_a_600_sans_couper_un_mot():
    texte = ("mot " * 300).strip()
    court = tronquer(texte)
    assert len(court) <= 601 and court.endswith("…") and not court[:-1].endswith(" m")
    assert tronquer("court") == "court"


# --- Source La Bonne Alternance ----------------------------------------------

def test_conversion_au_format_commun():
    o = offre()
    assert o.id == "la_bonne_alternance:abc" and o.contrat == "alternance"
    assert o.description == "Missions : Python & Linux"
    assert (o.lat, o.lon) == LE_HAVRE
    assert o.date_publication == date.today() - timedelta(days=3)
    assert o.debut == "2027-01-04" and o.url.endswith("/abc")


class FausseReponse:
    def __init__(self, code, donnees=None, headers=None):
        self.status_code, self._donnees, self.headers = code, donnees, headers or {}
        self.ok, self.text = code < 400, ""

    def json(self):
        return self._donnees


def test_appel_api_avec_cle_et_parametres(monkeypatch, parametres):
    appels = {}

    def faux_get(url, params, headers, timeout):
        appels.update(params=params, headers=headers)
        return FausseReponse(200, {"jobs": [job_lba()], "recruiters": []})

    monkeypatch.setenv("LBA_API_KEY", "cle-de-test")
    monkeypatch.setattr(la_bonne_alternance.requests, "get", faux_get)
    offres, entreprises = la_bonne_alternance.chercher(parametres.model_copy(update={"romes": "M1805"}), *LE_HAVRE)
    assert [o.id for o in offres] == ["la_bonne_alternance:abc"] and entreprises == []
    assert appels["headers"] == {"Authorization": "Bearer cle-de-test"}
    assert appels["params"]["radius"] == 30 and appels["params"]["romes"] == "M1805"
    la_bonne_alternance.chercher(parametres, *LE_HAVRE)  # sans codes métiers : tous les métiers
    assert "romes" not in appels["params"]


@pytest.mark.parametrize("code, message", [(401, "refuse la clé"), (429, "quota atteint"), (500, "erreur 500")])
def test_erreurs_api_explicites(monkeypatch, parametres, code, message):
    monkeypatch.setenv("LBA_API_KEY", "cle-de-test")
    monkeypatch.setattr(la_bonne_alternance.requests, "get", lambda *a, **k: FausseReponse(code, headers={"retry-after": "30"}))
    with pytest.raises(ErreurSource, match=message):
        la_bonne_alternance.chercher(parametres, *LE_HAVRE)


def test_pas_d_appel_si_alternance_non_recherchee(parametres):
    assert la_bonne_alternance.chercher(parametres.model_copy(update={"types_contrat": ["stage"]}), *LE_HAVRE) == ([], [])


# --- Pré-filtre ---------------------------------------------------------------

def _raisons(offres, **kw):
    reglages = dict(types_contrat=["alternance"], centre=LE_HAVRE, rayon_km=30, age_max_jours=45) | kw
    gardees, ecartees = prefiltrer(offres, **reglages)
    return [o.id for o in gardees], [r for _, r in ecartees]


def test_prefiltre_garde_une_bonne_offre():
    assert _raisons([offre()]) == (["la_bonne_alternance:abc"], [])


@pytest.mark.parametrize("o, reglages, debut_raison", [
    (offre(), {"types_contrat": ["stage"]}, "contrat alternance non recherché"),
    (offre(statut="Filled"), {}, "offre fermée"),
    (offre(lieu=ROUEN), {}, "hors rayon"),
    (offre(jours=90), {}, "trop ancienne"),
    (offre(), {"mots_cles": "cybersécurité, réseau"}, "aucun mot-clé trouvé"),
])
def test_prefiltre_chaque_regle(o, reglages, debut_raison):
    gardees, raisons = _raisons([o], **reglages)
    assert gardees == [] and raisons[0].startswith(debut_raison)


def test_prefiltre_mots_cles_sans_accents_ni_majuscules():
    assert _raisons([offre(titre="Alternant Cybersécurité")], mots_cles="cybersecurite")[0]


def test_prefiltre_doublon_meme_entreprise_meme_intitule():
    gardees, raisons = _raisons([offre(id_="1"), offre(id_="2", description="Autre texte")])
    assert gardees == ["la_bonne_alternance:1"] and raisons == ["doublon (même offre publiée sur un autre site)"]


# --- Mémoire et recherche complète ---------------------------------------------

class FausseSource:
    """Une source sans réseau, avec les mêmes attributs qu'un vrai module de app/sources."""

    NOM, LIBELLE, CONTRATS, ESSENTIELLE = "fausse", "Fausse source", {"alternance", "stage", "cdi"}, False

    def __init__(self, offres, entreprises=()):
        self.offres, self.entreprises = offres, entreprises

    def configuree(self):
        return True

    def chercher(self, parametres, lat, lon):
        return list(self.offres), list(self.entreprises)


def _lancer(parametres, memoire, offres):
    return lancer_recherche(parametres, sources=[FausseSource(offres)], geocoder=lambda ville: LE_HAVRE, memoire=memoire)


def test_une_offre_n_est_jamais_traitee_deux_fois(parametres, memoire):
    premiere = _lancer(parametres, memoire, [offre(id_="1"), offre(id_="2", titre="Autre poste")])
    seconde = _lancer(parametres, memoire, [offre(id_="1"), offre(id_="2", titre="Autre poste")])
    assert len(premiere.nouvelles) == 2
    assert seconde.nouvelles == [] and seconde.deja_connues == 2


def test_meme_texte_sous_un_autre_identifiant_reconnu(parametres, memoire):
    _lancer(parametres, memoire, [offre(id_="1")])
    bilan = _lancer(parametres, memoire, [offre(id_="republiee")])
    assert bilan.nouvelles == [] and bilan.deja_connues == 1


def test_ecartees_gardees_avec_leur_raison(parametres, memoire):
    _lancer(parametres, memoire, [offre(id_="loin", lieu=ROUEN)])
    ecartees = memoire.offres("ecartee_prefiltre")
    assert [e["id"] for e in ecartees] == ["la_bonne_alternance:loin"] and ecartees[0]["raison"].startswith("hors rayon")


def test_journal_et_parametres_enregistres(parametres, memoire):
    _lancer(parametres, memoire, [offre(id_="1"), offre(id_="loin", lieu=ROUEN)])
    _lancer(parametres, memoire, [offre(id_="1")])
    journal = [(e["vues"], e["deja_connues"], e["ecartees_prefiltre"], e["nouvelles"]) for e in memoire.executions()]
    assert journal == [(2, 0, 1, 1), (1, 1, 0, 0)]
    assert charger_parametres().disponibilite == "dès janvier 2027"


def test_source_en_panne_n_arrete_pas_la_recherche(parametres, memoire):
    class Panne:
        def chercher(self, *a):
            raise ErreurSource("source en panne")

    bilan = lancer_recherche(parametres, sources=[Panne(), FausseSource([offre()])], geocoder=lambda v: LE_HAVRE,
                             memoire=memoire)
    assert bilan.erreurs == ["source en panne"] and len(bilan.nouvelles) == 1


def test_offre_stockee_avec_description_courte(parametres, memoire):
    longue = offre(description="mot " * 400)
    _lancer(parametres, memoire, [longue])
    ligne = memoire.offres("a_juger")[0]
    assert len(ligne["description_courte"]) <= 601 and len(ligne["description"]) > 1000


def test_cle_absente_message_clair(monkeypatch, tmp_path):
    from app.sources import commun

    monkeypatch.delenv("LBA_API_KEY", raising=False)
    monkeypatch.setattr(commun, "CODE", tmp_path)
    with pytest.raises(ErreurSource, match="Obtenir ma clé"):
        commun.cle_api("LBA_API_KEY")
    (tmp_path / ".env").write_text("LBA_API_KEY=colle_ta_cle_ici\n", encoding="utf-8")  # fichier d'exemple copié tel quel
    with pytest.raises(ErreurSource, match="Obtenir ma clé"):
        commun.cle_api("LBA_API_KEY")


def test_env_jamais_dans_git():
    # .gitignore à la racine du dépôt, au-dessus de Logiciel/ (à côté de Lancer/)
    lignes = (Path(__file__).resolve().parents[2] / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in lignes and "donnees/" in lignes and "sauvegardes/" in lignes
    assert {"mes_documents/", "mes_cv/", "Logiciel/mes_projets/*"} <= set(lignes)  # données personnelles



def test_meme_offre_sur_deux_sites_une_seule_fois(parametres, memoire):
    """Même entreprise (forme juridique en plus), même intitulé (« H/F » en plus), autre site, autre texte."""
    lba = offre(id_="1", titre="Administrateur systèmes et réseaux", entreprise="Port Numérique")
    autre = offre(id_="2", titre="Administrateur Systèmes et Réseaux (H/F)", entreprise="PORT NUMERIQUE SAS")
    autre.id, autre.source, autre.description = "adzuna:99", "adzuna", "Un autre texte, repris par un agrégateur."
    assert lba.cle_doublon == autre.cle_doublon and lba.empreinte != autre.empreinte
    premiere = _lancer(parametres, memoire, [lba])
    seconde = _lancer(parametres, memoire, [autre])
    assert [o.id for o in premiere.nouvelles] == ["la_bonne_alternance:1"]
    assert seconde.nouvelles == [] and seconde.doublons == 1


def test_doublon_dans_la_meme_recherche_la_premiere_source_gagne(parametres, memoire):
    lba = offre(id_="1", titre="Technicien support H/F", entreprise="Acme")
    autre = offre(id_="2", titre="Technicien support", entreprise="ACME SARL")
    autre.id, autre.source = "adzuna:2", "adzuna"
    bilan = _lancer(parametres, memoire, [lba, autre])
    assert [o.id for o in bilan.nouvelles] == ["la_bonne_alternance:1"]
    assert [r for _, r in bilan.ecartees] == ["doublon (même offre publiée sur un autre site)"]


def test_entreprise_inconnue_jamais_fusionnee(parametres, memoire):
    a = offre(id_="1", titre="Technicien support", entreprise="Entreprise non précisée")
    b = offre(id_="2", titre="Technicien support", entreprise="Entreprise non précisée")
    b.description = "Autre texte."
    assert len(_lancer(parametres, memoire, [a, b]).nouvelles) == 2


def test_poste_senior_ecarte_sans_claude(parametres, memoire):
    bilan = _lancer(parametres, memoire, [offre(id_="1", titre="Senior DevOps Engineer"),
                                          offre(id_="2", titre="Lead développeur"), offre(id_="3", titre="Technicien")])
    assert [o.id for o in bilan.nouvelles] == ["la_bonne_alternance:3"]
    assert [r for _, r in bilan.ecartees] == ["poste senior ou de direction"] * 2


def test_base_neuve_ouverte_par_plusieurs_requetes_en_meme_temps(tmp_path):
    """Premier lancement : l'interface fait plusieurs demandes à la fois ; la mise à niveau ne doit pas échouer.

    La collision est une question de hasard : on la rejoue sur dix bases neuves, huit ouvertures simultanées chacune.
    """
    import sqlite3
    import threading

    erreurs = []
    for essai in range(10):
        chemin = tmp_path / f"offres_{essai}.db"
        ancienne = sqlite3.connect(chemin)  # base d'une ancienne version : colonnes ajoutées depuis absentes
        ancienne.executescript("CREATE TABLE executions (id INTEGER PRIMARY KEY, date TEXT NOT NULL, parametres TEXT,"
                               " vues INTEGER, deja_connues INTEGER, ecartees_prefiltre INTEGER, nouvelles INTEGER,"
                               " erreurs TEXT);")
        ancienne.close()
        depart = threading.Barrier(8)

        def ouvrir():
            depart.wait()
            try:
                Memoire(chemin).connexion.close()
            except Exception as e:  # noqa: BLE001
                erreurs.append(e)

        fils = [threading.Thread(target=ouvrir) for _ in range(8)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
    assert erreurs == []


def test_ancienne_cle_en_clair_passe_au_trousseau(tmp_path):
    """Version précédente : clé dans code/.env. Elle est rangée dans le trousseau, puis le fichier disparaît."""
    import keyring

    from app.sources.commun import cle_facultative

    (tmp_path / ".env").write_text("LBA_API_KEY=ma-vraie-cle-123\n", encoding="utf-8")
    assert cle_facultative("LBA_API_KEY") == "ma-vraie-cle-123"
    assert keyring.get_password("assistant-candidature-cles", "LBA_API_KEY") == "ma-vraie-cle-123"
    assert not (tmp_path / ".env").exists()


# --- Règles de l'utilisateur : résidence hors de France, stage de fin d'études en pré-embauche ----------------------

@pytest.mark.parametrize("texte, attendu", [
    ("You must reside in the United States for the whole internship.", "united states"),
    ("Candidates located within the US only.", "us"),
    ("Only open to candidates based in Canada or Mexico.", "canada"),
    ("Être résidant au Royaume-Uni et autorisation de travail au Royaume-Uni.", "royaume uni"),
    ("Pays de résidence : Belgique.", "belgique"),
    ("Remote, open to candidates located in Europe or the United States.", ""),  # l'Europe est acceptée
    ("Must be based in France, in our Paris office.", ""),
    ("Vous serez basé au Havre, au sein de notre équipe.", ""),
    ("Accompagner les résidents de l'établissement.", ""),  # un EHPAD, pas une exigence de lieu
    ("Join us! We are based in a friendly team.", ""),
])
def test_residence_hors_france(texte, attendu):
    from app.offres import residence_hors_france

    assert residence_hors_france(texte) == attendu


def test_stage_pre_embauche_et_palier():
    from app.offres import palier_du_dessous, stage_pre_embauche

    assert stage_pre_embauche("Tous nos stages de fin d'études s'inscrivent dans une logique de pré-embauche.")
    assert stage_pre_embauche("Final year internship, with a view to hiring.")
    assert not stage_pre_embauche("Stage de fin d'études de 6 mois.") and not stage_pre_embauche("Pré-embauche possible.")
    assert [palier_du_dessous(n) for n in (17, 14, 13.5, 10, 8)] == [13.5, 13.5, 9.5, 9.5, 8]


def test_jugement_applique_les_deux_regles(tmp_path):
    import json

    from app.jugement import importer_jugement, preparer_jugement
    from app.reglages import Reglages
    from app.securite import ecrire_texte, lire_texte

    resume = tmp_path / "resume.md"
    resume.write_text("- Profil de test.", encoding="utf-8")
    usa = offre(id_="usa", titre="Stage cyber", description="You must reside in the United States.")
    pre = offre(id_="pre", titre="Stage réseau", description="Tous nos stages de fin d'études s'inscrivent dans une "
                "logique de pré-embauche.")
    ok = offre(id_="ok", titre="Stage admin", description="Stage au Havre.")
    with Memoire(tmp_path / "o.db") as m:
        for o in (usa, pre, ok):
            m.enregistrer(o, "a_juger")
        _, n = preparer_jugement(m, Reglages(), chemin_resume=resume, dossier=tmp_path)
        assert n == 2 and m.ligne("offre", usa.id)["statut"] == "ecartee"
        assert "united states" in m.ligne("offre", usa.id)["raison"]
        assert "reside" not in lire_texte(tmp_path / "lot_a_juger.md")  # jamais envoyée à l'IA
        lot = json.loads(lire_texte(tmp_path / "lot_correspondance.json"))
        ecrire_texte(tmp_path / "jugement.json", json.dumps(
            [{"n": int(k), "score": 16, "raison": "Bon profil", "niveau_requis": "junior"} for k in lot]))
        importer_jugement(m, Reglages(), dossier=tmp_path, verifier=lambda ligne: None)
        a, b = m.ligne("offre", pre.id), m.ligne("offre", ok.id)
        assert (a["score"], b["score"]) == (13.5, 16) and a["raison"].startswith("Stage de fin d'études en pré-embauche")


def test_liens_dangereux_jamais_gardes():
    from app.offres import Entreprise, Offre, lien_web

    assert lien_web("javascript:alert(1)") == "" and lien_web(" JavaScript:x") == "" and lien_web("data:text/html,x") == ""
    assert lien_web("https://exemple.fr/offre") == "https://exemple.fr/offre"
    o = Offre(id="x:1", source="x", titre="T", entreprise="E", ville="", contrat="stage", url="javascript:alert(1)", description="")
    e = Entreprise(id="s:1", source="x", nom="E", adresse="", url="javascript:x", site="vbscript:y")
    assert o.url == "" and (e.url, e.site) == ("", "")
