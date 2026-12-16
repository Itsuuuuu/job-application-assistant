"""Catégorie à part : entreprises pour candidatures spontanées (recruteurs potentiels de La Bonne Alternance)."""

import sqlite3

import pytest

import yaml

from app.dossier import POSTE_SPONTANE, fichier, generer_documents, preparer_candidature_spontanee
from app.memoire import Memoire
from app.recherche import ParametresRecherche, lancer_recherche
from app.securite import lire_texte
from app.sources import la_bonne_alternance
from tests.test_recherche import LE_HAVRE, ROUEN, FausseSource, offre


def recruteur_lba(siret="35157713500087", nom="L'AUTRE INFORMATIQUE", lieu=LE_HAVRE, id_="rec1", taille="100-199"):
    """Un « recruteur potentiel » tel que renvoyé par l'API (forme réelle observée)."""
    return {
        "identifier": {"id": id_},
        "workplace": {
            "siret": siret, "brand": nom, "legal_name": nom, "name": nom, "website": None, "description": None,
            "size": taille,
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
    return ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="dès janvier 2027", rayon_km=30,
                               taille_min_entreprise=0)  # la règle de taille a ses propres tests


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
    assert e.activite == "Programmation informatique (62.01Z)" and e.taille == "100-199"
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
    offre_txt = lire_texte(fichier(dossier, "offre.txt"))
    assert offre_txt.startswith("CANDIDATURE SPONTANÉE")
    assert "Programmation informatique (62.01Z)" in offre_txt and "51 RUE D IENA" in offre_txt
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    assert infos["type"] == "candidature_spontanee" and infos["poste"] == POSTE_SPONTANE
    assert infos["disponibilite"] == "dès janvier 2027"

    sans_missions = contenu.model_copy(update={"fiche": contenu.fiche.model_copy(update={"missions": []})})
    fichier(dossier, "contenu.yaml").write_text(yaml.safe_dump(sans_missions.model_dump(), allow_unicode=True), encoding="utf-8")
    generer_documents(dossier, profil=profil)
    assert "aucune mission publiée" in lire_texte(fichier(dossier, "fiche.md"))


def test_entreprise_inconnue(memoire):
    with pytest.raises(KeyError):
        preparer_candidature_spontanee("siret:000", memoire=memoire)


def test_ecarter_toutes_les_spontanees_puis_annuler(parametres, memoire):
    from app.tri import annuler, decider, entreprises_a_trier, rejeter_toutes_entreprises

    _lancer(parametres, memoire, entreprises=[entreprise(siret="11111111100011", id_="a"),
                                              entreprise(siret="22222222200022", id_="b"),
                                              entreprise(siret="33333333300033", id_="c")])
    decider("siret:33333333300033", "peut_etre", memoire)
    assert rejeter_toutes_entreprises(memoire) == 2  # celle mise de côté (« peut-être ») reste
    assert [(e["id"], e["statut"]) for e in entreprises_a_trier(memoire)] == [("siret:33333333300033", "peut_etre")]
    # gardées en mémoire : une nouvelle recherche ne les repropose pas
    assert _lancer(parametres, memoire, entreprises=[entreprise(siret="11111111100011", id_="a")]).entreprises == []
    assert "2 candidature(s)" in annuler(memoire)  # un seul « Annuler » remet tout le lot
    assert {e["id"]: e["statut"] for e in entreprises_a_trier(memoire)}["siret:33333333300033"] == "peut_etre"
    assert len(entreprises_a_trier(memoire)) == 3
    assert rejeter_toutes_entreprises(memoire) == 2 and rejeter_toutes_entreprises(memoire) == 0


def test_peut_etre_met_de_cote_en_fin_de_liste(parametres, memoire):
    from app.tri import decider, entreprises_a_trier

    _lancer(parametres, memoire, entreprises=[entreprise(siret="11111111100011", id_="a"),
                                              entreprise(siret="22222222200022", id_="b")])
    premiere = entreprises_a_trier(memoire)[0]["id"]
    decider(premiere, "peut_etre", memoire)
    liste = entreprises_a_trier(memoire)
    assert len(liste) == 2 and (liste[-1]["id"], liste[-1]["statut"]) == (premiere, "peut_etre")


def test_effectif_lu_dans_la_tranche():
    from app.offres import Entreprise

    taille = lambda t: Entreprise(id="s:1", source="x", nom="E", adresse="", url="", taille=t).effectif_max
    assert (taille("50-99"), taille("100-199"), taille("0-0"), taille("")) == (99, 199, 0, None)
    assert taille("1 900 salariés") == 1900 and taille("environ 1\u202f500 salariés (à confirmer)") == 1500


def test_entreprises_de_moins_de_100_salaries_ecartees_avec_leur_raison(memoire):
    parametres = ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="dès janvier 2027",
                                     rayon_km=30)
    assert parametres.taille_min_entreprise == 100  # réglage par défaut
    bilan = _lancer(parametres, memoire, entreprises=[
        entreprise(siret="11111111100011", id_="a", taille="10-19"),
        entreprise(siret="22222222200022", id_="b", taille="0-0"),
        entreprise(siret="33333333300033", id_="c", taille="100-199"),
        entreprise(siret="44444444400044", id_="d", taille=""),  # taille inconnue : gardée
    ])
    assert {e.id for e in bilan.entreprises} == {"siret:33333333300033", "siret:44444444400044"}
    ecartee = memoire.ligne("entreprise", "siret:11111111100011")
    assert ecartee["statut"] == "ecartee_prefiltre" and ecartee["raison"] == "moins de 100 salariés (10-19)"


def test_lettre_spontanee_qui_oublie_le_stage_signalee(profil):
    from app.dossier import contrat_oublie

    profil.recherche.types_contrat = ["alternance", "stage"]
    spontanee = {"type": "candidature_spontanee"}
    assert contrat_oublie("Je cherche une alternance chez vous, ou un stage.", profil, spontanee) == []
    assert contrat_oublie("Je cherche une alternance, ou une période de stagiaire.", profil, spontanee) == []
    # le mail assume l'alternance : le stage n'est proposé que dans la lettre (règle n° 9 de l'utilisateur)
    assert contrat_oublie("Je cherche une alternance chez vous.", profil, spontanee, "mail") == []
    assert contrat_oublie("Je vous écris. Merci. Bonne journée. Je cherche un stage.", profil, spontanee, "mail") == [
        "Le mail ne dit pas dès le début que tu cherches : alternance."]
    assert contrat_oublie("Je cherche une alternance chez vous.", profil, {"type": "offre"}) == []  # offre : son contrat
    # un stage passé, cité plus haut, ne compte pas : la conclusion doit le proposer
    lettre = "Pendant mon stage à la DIRM, j'ai sécurisé des postes. " + "Phrase. " * 6 + "Je cherche une alternance."
    assert contrat_oublie(lettre, profil, spontanee) == [
        "La lettre ne parle pas de : stage. Ta candidature spontanée vise alternance en priorité, sinon stage."]
