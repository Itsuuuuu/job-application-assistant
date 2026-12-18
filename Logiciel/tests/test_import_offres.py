"""Import d'offres trouvées dans un navigateur (Indeed, Welcome to the Jungle…) par fichier JSON.

Le logiciel ne lit pas ces sites lui-même : les offres copiées dans le fichier entrent dans le circuit
normal (dédoublonnage, jugement en lot, tri, puis dossier seulement pour les gardées).
"""

import json

import pytest

from app.import_offres import ErreurImport, importer_offres, libelle_source, lire_fichier_offres
from app.memoire import Memoire
from app.offres import Offre

DESCRIPTION = ("Vous administrez les postes Linux et Windows, le réseau local et les sauvegardes, "
               "avec l'équipe infrastructure. Alternance de deux semaines en entreprise, une semaine à l'école.")


def offre(**changements):
    base = {"titre": "Alternance administrateur systèmes et réseaux", "entreprise": "Havre Cloud SAS",
            "ville": "Le Havre", "contrat": "apprentissage",
            "url": "https://fr.indeed.com/viewjob?jk=abc123&utm_source=partage",
            "description": DESCRIPTION, "date_publication": "2026-12-10", "debut": "janvier 2027"}
    return base | changements


def fichier(*offres, source="Indeed"):
    return json.dumps({"version": 1, "source": source, "offres": list(offres)}, ensure_ascii=False)


def test_import_puis_reimport_sans_doublon(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_offres(fichier(offre()), m)
        assert bilan == {"recues": 1, "nouvelles": 1, "deja_vues": 0, "doublons": 0, "ecartees": 0,
                         "offres": bilan["offres"]}
        ligne = m.connexion.execute("SELECT * FROM offres").fetchone()
        assert (ligne["statut"], ligne["contrat"], ligne["ville"], ligne["debut"]) == \
            ("a_juger", "alternance", "Le Havre", "janvier 2027")
        assert ligne["source"] == "navigateur:indeed"
        assert ligne["url"] == "https://fr.indeed.com/viewjob?jk=abc123"  # suivi retiré, identifiant gardé
        assert libelle_source(ligne["source"]) == "Indeed (trouvée dans le navigateur)"

        # Le même fichier, puis le même lien avec d'autres paramètres de suivi : jamais jugée deux fois.
        assert importer_offres(fichier(offre()), m)["deja_vues"] == 1
        autre_lien = offre(url="https://fr.indeed.com/viewjob?utm_medium=email&jk=abc123#bas")
        assert importer_offres(fichier(autre_lien), m)["deja_vues"] == 1
        assert m.connexion.execute("SELECT COUNT(*) FROM offres").fetchone()[0] == 1


def test_doublons_dans_le_fichier_et_avec_une_autre_source(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        m.enregistrer(Offre(id="adzuna:1", source="adzuna", titre="Alternance administrateur systèmes et réseaux H/F",
                            entreprise="Havre Cloud", ville="Le Havre", contrat="alternance",
                            url="https://adzuna.fr/1", description="Autre texte, même offre."), "retenue")
        bilan = importer_offres(fichier(offre(), offre(titre="Alternance technicien support",
                                                       entreprise="Seine Télécom",
                                                       url="https://www.welcometothejungle.com/fr/companies/x/jobs/y"),
                                        offre(titre="Alternance technicien support",
                                              entreprise="Seine Télécom",
                                              url="https://www.welcometothejungle.com/fr/companies/x/jobs/y"),
                                        source="Welcome to the Jungle"), m)
        assert (bilan["nouvelles"], bilan["doublons"]) == (1, 2)
        assert "même offre déjà vue" in bilan["offres"][0]["raison"]
        assert bilan["offres"][2]["raison"] == "déjà dans ce fichier"


def test_evidences_ecartees_avec_raison_sans_jugement(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_offres(fichier(
            offre(titre="Directeur infrastructure", url="https://exemple.fr/1"),
            offre(titre="Alternance support", entreprise="Acme", url="https://exemple.fr/2",
                  description="You must reside in the United States. " + DESCRIPTION),
            offre(titre="Alternance support", entreprise="Fermée SA", url="https://exemple.fr/3", ouverte=False),
        ), m)
        assert (bilan["nouvelles"], bilan["ecartees"]) == (0, 3)
        raisons = [o["raison"] for o in bilan["offres"]]
        assert raisons[0] == "poste senior ou de direction"
        assert "hors de France" in raisons[1] and raisons[2] == "offre fermée"
        statuts = {l[0] for l in m.connexion.execute("SELECT statut FROM offres")}
        assert statuts == {"ecartee_prefiltre"}  # visibles dans les écartées, jamais envoyées à Claude


def test_fichier_invalide_refuse_en_entier(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        with pytest.raises(ErreurImport, match="offre n° 2, champ « url »"):
            importer_offres(fichier(offre(), offre(url="javascript:alert(1)")), m)
        assert m.connexion.execute("SELECT COUNT(*) FROM offres").fetchone()[0] == 0  # aucun import partiel
        with pytest.raises(ErreurImport, match="pas un JSON lisible"):
            importer_offres("{ cassé", m)
        with pytest.raises(ErreurImport, match="version 2 inconnue"):
            importer_offres({"version": 2, "offres": [offre()]}, m)
        with pytest.raises(ErreurImport):
            importer_offres({"offres": [offre(description="trop court")]}, m)


def test_formes_simples_et_nettoyage(tmp_path):
    # Une liste seule, une offre seule, du HTML dans la description : tout est nettoyé, rien n'est deviné.
    assert len(lire_fichier_offres([offre()]).offres) == 1
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_offres(offre(entreprise="", contrat="???",
                                      description=f"<p>{DESCRIPTION}</p><script>alert(1)</script>"), m)
        ligne = m.connexion.execute("SELECT * FROM offres").fetchone()
        assert bilan["nouvelles"] == 1
        assert ligne["entreprise"] == "À identifier" and ligne["contrat"] == ""  # inconnu : Claude en juge
        assert "<" not in ligne["description"]


def test_route_import_puis_jugement_en_lot(tmp_path, monkeypatch):
    """Par l'interface : le fichier JSON entre, le jugement en lot est préparé, les retenues vont au tri."""
    import io

    from app.serveur import app

    resume = tmp_path / "resume_court.md"
    resume.write_text("- Profil de test, junior, réseaux.", encoding="utf-8")
    monkeypatch.setattr("app.jugement.CHEMIN_RESUME", resume)
    client = app.test_client()
    envoi = lambda: {"fichier": (io.BytesIO(fichier(offre()).encode()), "offres_indeed.json")}  # noqa: E731
    r = client.post("/api/offres/importer", content_type="multipart/form-data", data=envoi())
    assert r.status_code == 200, r.get_json()
    bilan = r.get_json()
    assert (bilan["nouvelles"], bilan["automatique"]) == (1, False)
    assert "Juge les nouvelles offres" in bilan["consigne"]

    from app import jugement as module

    (module.DONNEES / "jugement.json").write_text(
        json.dumps([{"n": 1, "score": 15, "raison": "Réseau, junior", "niveau_requis": "junior"}]), encoding="utf-8")
    assert client.post("/api/jugement/importer").get_json()["retenues"] == 1
    trie = client.get("/api/tri/offres").get_json()
    assert trie[0]["source_libelle"] == "Indeed (trouvée dans le navigateur)"
    assert trie[0]["lien"] == "https://fr.indeed.com/viewjob?jk=abc123"

    encore = client.post("/api/offres/importer", content_type="multipart/form-data", data=envoi()).get_json()
    assert (encore["nouvelles"], encore["deja_vues"], encore["consigne"]) == (0, 1, None)
    refuse = client.post("/api/offres/importer", json={"offres": [offre(url="pas un lien")]})
    assert refuse.status_code == 400 and "rien n'a été importé" in refuse.get_json()["erreur"]


def test_distance_et_rayon_comme_la_recherche(tmp_path, monkeypatch):
    """Même rayon que « Rechercher des offres » : au-delà, écartée avec sa raison ; ville inconnue, gardée sans distance."""
    lieux = {"Le Havre": (49.4944, 0.1079), "Montivilliers": (49.5453, 0.1880), "Caen": (49.1829, -0.3707)}
    monkeypatch.setattr("app.import_offres.situer", lambda ville: lieux.get(ville))
    zone = ((49.4944, 0.1079), 30)
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_offres(fichier(
            offre(ville="Montivilliers", url="https://fr.indeed.com/viewjob?jk=1", entreprise="A"),
            offre(ville="Caen", url="https://fr.indeed.com/viewjob?jk=2", entreprise="B"),
            offre(ville="Télétravail", url="https://fr.indeed.com/viewjob?jk=3", entreprise="C")), m, zone=zone)
        etats = {o["entreprise"]: (o["statut"], o["raison"], o["distance_km"]) for o in bilan["offres"]}
        assert etats["A"][0] == "a_juger" and 5 < etats["A"][2] < 10
        assert etats["B"][0] == "ecartee_prefiltre" and etats["B"][1].startswith("hors rayon (")
        assert etats["C"] == ("a_juger", "", None)
        assert (bilan["nouvelles"], bilan["ecartees"]) == (2, 1)
        assert m.connexion.execute("SELECT distance_km FROM offres WHERE entreprise = 'A'").fetchone()[0] == etats["A"][2]


def test_situer_les_ecritures_de_ville(monkeypatch):
    import app.import_offres as io
    from app.sources import commun

    situer = io.situer.vraie  # la vraie (conftest la coupe)
    monkeypatch.setattr(commun, "commune_par_code_postal", lambda cp: (1.0, 2.0) if cp == "76600" else None)
    monkeypatch.setattr(commun, "commune_exacte", lambda nom: (3.0, 4.0) if nom == "Le Havre" else None)
    assert situer("76600 Le Havre") == (1.0, 2.0)
    assert situer("Le Havre (76)") == situer("Le Havre, France") == situer("Le Havre - Port") == (3.0, 4.0)
    assert situer("Le Havre Cedex 9") == (3.0, 4.0)
    assert situer("Télétravail") is None and situer("") is None


def test_offre_hors_rayon_gardee_quand_meme(tmp_path, monkeypatch, profil):
    """Bouton « Créer la candidature » sur une ligne du bilan d'import : une offre écartée d'emblée (hors rayon)
    reste dans la base avec son texte ; la garder crée son dossier, comme dans le tri."""
    import yaml

    from app.securite import lire_texte
    from app.tri import decider

    monkeypatch.setattr("app.import_offres.situer", lambda ville: {"Paris": (48.8566, 2.3522)}.get(ville))
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_offres(fichier(offre(ville="Paris", contrat="stage", url="https://fr.indeed.com/viewjob?jk=9")),
                                m, zone=((49.4944, 0.1079), 30))
        loin = bilan["offres"][0]
        assert loin["statut"] == "ecartee_prefiltre" and loin["raison"].startswith("hors rayon (")
        decider(loin["id"], "garder", memoire=m, racine=tmp_path / "cv", profil=profil)
        assert m.ligne("offre", loin["id"])["statut"] == "gardee"
        infos = yaml.safe_load(lire_texte(next((tmp_path / "cv").rglob("infos.yaml"))))
        assert infos["entreprise"] == "Havre Cloud SAS"
