"""Catégorie à part : entreprises pour candidatures spontanées (recruteurs potentiels de La Bonne Alternance)."""

import sqlite3

import pytest

import yaml

from app.dossier import POSTE_SPONTANE, fichier, generer_documents, preparer_candidature_spontanee
from app.memoire import Memoire
from app.recherche import ParametresRecherche, lancer_recherche
from app.sources import la_bonne_alternance
from tests.test_recherche import LE_HAVRE, ROUEN, FausseSource, offre


def recruteur_lba(siret="35157713500087", nom="L'AUTRE INFORMATIQUE", lieu=LE_HAVRE, id_="rec1"):
    """Un « recruteur potentiel » tel que renvoyé par l'API (forme réelle observée)."""
    return {
        "identifier": {"id": id_},
        "workplace": {
            "siret": siret, "brand": nom, "legal_name": nom, "name": nom, "website": None, "description": None,
            "size": "0-0",
            "location": {"address": "51 RUE D IENA 76600 LE HAVRE",
                         "geopoint": {"coordinates": [lieu[1], lieu[0]], "type": "Point"}},
            "domain": {"idcc": 1486, "opco": "ATLAS", "naf": {"code": "62.01Z", "label": "Programmation informatique"}},
        },
        "apply": {"url": f"https://labonnealternance.apprentissage.beta.gouv.fr/emploi/recruteurs_lba/{siret}/x",
                  "phone": None, "recipient_id": None},
    }


def entreprise(**kw):
    return la_bonne_alternance.convertir_entreprise(recruteur_lba(**kw))


@pytest.fixture
def parametres():
    return ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="dès janvier 2027", rayon_km=30)


@pytest.fixture
def memoire(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        yield m


def _lancer(parametres, memoire, offres=(), entreprises=()):
    return lancer_recherche(parametres, sources=[FausseSource(offres, entreprises)], geocoder=lambda v: LE_HAVRE,
                            memoire=memoire)


def test_conversion_entreprise():
    e = entreprise()
    assert e.id == "siret:35157713500087" and e.nom == "L'AUTRE INFORMATIQUE"
    assert e.activite == "Programmation informatique (62.01Z)" and e.taille == "0-0"
    assert (e.lat, e.lon) == LE_HAVRE and e.url.startswith("https://labonnealternance")


def test_entreprises_dans_une_categorie_a_part(parametres, memoire):
    bilan = _lancer(parametres, memoire, offres=[offre()], entreprises=[entreprise()])
    assert [o.id for o in bilan.nouvelles] == ["la_bonne_alternance:abc"]
    assert [e.id for e in bilan.entreprises] == ["siret:35157713500087"]
    assert [r["id"] for r in memoire.entreprises("a_trier")] == ["siret:35157713500087"]
    assert memoire.offres("a_trier") == []  # jamais mélangées aux offres
    assert all(r["id"] != "siret:35157713500087" for r in memoire.offres("a_juger"))  # jamais envoyées au jugement


def test_entreprise_reconnue_par_siret(parametres, memoire):
    _lancer(parametres, memoire, entreprises=[entreprise(id_="rec1")])
    bilan = _lancer(parametres, memoire, entreprises=[entreprise(id_="autre-identifiant")])
    assert bilan.entreprises == [] and bilan.entreprises_deja_connues == 1


def test_entreprises_triees_par_distance_et_hors_rayon_ecartee(parametres, memoire):
    proche, loin = entreprise(siret="1", lieu=LE_HAVRE), entreprise(siret="2", lieu=ROUEN)
    bilan = _lancer(parametres.model_copy(update={"rayon_km": 100}), memoire,
                    entreprises=[entreprise(siret="3", lieu=(49.6, 0.3)), proche])
    assert [e.id for e in bilan.entreprises] == ["siret:1", "siret:3"]
    _lancer(parametres, memoire, entreprises=[loin])
    assert memoire.entreprises("ecartee_prefiltre")[0]["raison"].startswith("hors rayon")


def test_journal_compte_les_entreprises(parametres, memoire):
    _lancer(parametres, memoire, entreprises=[entreprise(siret="1"), entreprise(siret="2")])
    assert memoire.executions()[-1]["entreprises_nouvelles"] == 2


def test_base_existante_mise_a_niveau_sans_perte(tmp_path):
    chemin = tmp_path / "ancienne.db"
    with sqlite3.connect(chemin) as c:  # base créée avant la catégorie « entreprises »
        c.executescript("CREATE TABLE executions (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,"
                        " parametres TEXT, vues INTEGER, deja_connues INTEGER, ecartees_prefiltre INTEGER,"
                        " nouvelles INTEGER, erreurs TEXT);"
                        "INSERT INTO executions (date, vues) VALUES ('2026-10-16', 2);")
    with Memoire(chemin) as m:
        assert m.executions()[0]["vues"] == 2
        m.journaliser({}, 0, 0, 0, 0, [], entreprises_nouvelles=5)
        assert m.executions()[-1]["entreprises_nouvelles"] == 5


def test_dossier_spontane_dans_son_propre_dossier(tmp_path, parametres, memoire, profil, contenu):
    _lancer(parametres, memoire, entreprises=[entreprise()])
    dossier = preparer_candidature_spontanee("siret:35157713500087", racine=tmp_path / "spontanees",
                                             memoire=memoire, profil=profil, parametres=parametres)
    assert dossier.parent.name == "spontanees"
    offre_txt = fichier(dossier, "offre.txt").read_text(encoding="utf-8")
    assert offre_txt.startswith("CANDIDATURE SPONTANÉE")
    assert "Programmation informatique (62.01Z)" in offre_txt and "51 RUE D IENA" in offre_txt
    infos = yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))
    assert infos["type"] == "candidature_spontanee" and infos["poste"] == POSTE_SPONTANE
    assert infos["disponibilite"] == "dès janvier 2027"

    sans_missions = contenu.model_copy(update={"fiche": contenu.fiche.model_copy(update={"missions": []})})
    fichier(dossier, "contenu.yaml").write_text(yaml.safe_dump(sans_missions.model_dump(), allow_unicode=True), encoding="utf-8")
    generer_documents(dossier, profil=profil)
    assert "aucune mission publiée" in fichier(dossier, "fiche.md").read_text(encoding="utf-8")


def test_entreprise_inconnue(memoire):
    with pytest.raises(KeyError):
        preparer_candidature_spontanee("siret:000", memoire=memoire)


def test_ecarter_toutes_les_spontanees_puis_annuler(parametres, memoire):
    from app.tri import annuler, decider, entreprises_a_trier, rejeter_toutes_entreprises

    _lancer(parametres, memoire, entreprises=[entreprise(siret="11111111100011", id_="a"),
                                              entreprise(siret="22222222200022", id_="b"),
                                              entreprise(siret="33333333300033", id_="c")])
    decider("siret:33333333300033", "peut_etre", memoire)
    assert rejeter_toutes_entreprises(memoire) == 3  # « peut-être » compris
    assert entreprises_a_trier(memoire) == []
    # gardées en mémoire : une nouvelle recherche ne les repropose pas
    assert _lancer(parametres, memoire, entreprises=[entreprise(siret="11111111100011", id_="a")]).entreprises == []
    assert "3 candidature(s)" in annuler(memoire)  # un seul « Annuler » remet tout le lot
    assert {e["id"]: e["statut"] for e in entreprises_a_trier(memoire)}["siret:33333333300033"] == "peut_etre"
    assert len(entreprises_a_trier(memoire)) == 3
    assert rejeter_toutes_entreprises(memoire) == 3 and rejeter_toutes_entreprises(memoire) == 0
