"""Import de candidatures spontanées préparées (argumentaires) par fichier JSON.

Les entreprises arrivent directement dans le tri « candidatures spontanées », avec leur argumentaire
pré-écrit ; quand l'utilisateur en garde une, le dossier reprend cette matière pour rédiger.
"""

import json

import pytest
import yaml

from app.dossier import fichier, preparer_candidature_spontanee
from app.import_offres import ErreurImport
from app.import_spontanees import importer_spontanees, lire_fichier_spontanees
from app.memoire import Memoire
from app.offres import Entreprise
from app.securite import lire_texte
from app.tri import entreprises_a_trier

ARGUMENTAIRE = ("Pôle SI et digital sur place, cybersécurité citée : entrer par l'infrastructure, "
                "évoluer ensuite vers la sécurité. Alternance dès janvier 2027, rythme 2 semaines "
                "en entreprise / 1 semaine à l'école imposé par l'école.")


def entreprise(**changements):
    base = {"nom": "Exemple Portuaire", "ville": "76600 Le Havre", "activite": "Autorité portuaire",
            "taille": "1 900 salariés", "site": "https://www.exemple.fr",
            "url": "https://www.exemple.fr/nous-rejoindre",
            "poste_vise": "Alternance systèmes et réseaux, pôle SI",
            "argumentaire": ARGUMENTAIRE, "canal": "Formulaire de candidature spontanée", "priorite": 1}
    return base | changements


def fichier_json(*entreprises):
    return json.dumps({"version": 1, "candidatures_spontanees": list(entreprises)}, ensure_ascii=False)


def test_import_puis_reimport_sans_doublon(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_spontanees(fichier_json(entreprise(), entreprise(nom="Autre Industrie", ville="Rouen",
                                                                           priorite=3)), m, zone=None)
        assert (bilan["recues"], bilan["nouvelles"], bilan["deja_connues"], bilan["completees"]) == (2, 2, 0, 0)
        trie = entreprises_a_trier(m)
        assert [e["nom"] for e in trie] == ["Exemple Portuaire", "Autre Industrie"]  # priorité 1 d'abord
        assert trie[0]["statut"] == "a_trier" and trie[0]["argumentaire"] == ARGUMENTAIRE
        assert trie[0]["poste_vise"].startswith("Alternance") and trie[0]["priorite"] == 1
        assert m.offres("a_juger") == []  # jamais envoyées au jugement

        encore = importer_spontanees(fichier_json(entreprise()), m, zone=None)
        assert (encore["nouvelles"], encore["deja_connues"], encore["completees"]) == (0, 1, 0)
        assert m.connexion.execute("SELECT COUNT(*) FROM entreprises").fetchone()[0] == 2


def test_completion_d_une_entreprise_deja_connue(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        # Repérée par la recherche (La Bonne Alternance), sans argumentaire, et déjà rejetée au tri.
        m.enregistrer_entreprise(Entreprise(id="siret:123", source="la_bonne_alternance", nom="EXEMPLE PORTUAIRE",
                                            adresse="1 quai Colbert 76600 LE HAVRE", url="https://lba.fr/123"),
                                 "rejetee")
        bilan = importer_spontanees(fichier_json(entreprise()), m, zone=None)
        assert (bilan["nouvelles"], bilan["completees"]) == (0, 1)
        ligne = m.entreprise("siret:123")
        assert ligne["argumentaire"] == ARGUMENTAIRE and ligne["priorite"] == 1
        assert ligne["statut"] == "rejetee"  # complétée, pas ressuscitée
        assert m.connexion.execute("SELECT COUNT(*) FROM entreprises").fetchone()[0] == 1


def test_fichier_invalide_refuse_en_entier(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        with pytest.raises(ErreurImport, match="entreprise n° 2, champ « url »"):
            importer_spontanees(fichier_json(entreprise(), entreprise(nom="Cassée", url="javascript:alert(1)")), m)
        assert m.connexion.execute("SELECT COUNT(*) FROM entreprises").fetchone()[0] == 0
        with pytest.raises(ErreurImport, match="pas un JSON lisible"):
            importer_spontanees("{ cassé", m)
        with pytest.raises(ErreurImport, match="version 2 inconnue"):
            importer_spontanees({"version": 2, "candidatures_spontanees": [entreprise()]}, m)
        with pytest.raises(ErreurImport):
            importer_spontanees(fichier_json(entreprise(priorite=9)), m)
        with pytest.raises(ErreurImport):
            importer_spontanees(fichier_json(entreprise(site="http://exemple.fr")), m)  # https seulement
    assert lire_fichier_spontanees(fichier_json(entreprise(champ_inconnu="ignoré"))).candidatures_spontanees


def test_argumentaire_dans_le_dossier_apres_garde(tmp_path, profil):
    with Memoire(tmp_path / "offres.db") as m:
        bilan = importer_spontanees(fichier_json(entreprise()), m, zone=None)
        dossier = preparer_candidature_spontanee(bilan["entreprises"][0]["id"], racine=tmp_path / "spontanees",
                                                 memoire=m, profil=profil)
        offre_txt = lire_texte(fichier(dossier, "offre.txt"))
        assert "ARGUMENTAIRE PRÉ-ÉCRIT" in offre_txt and ARGUMENTAIRE in offre_txt
        assert "absent des extraits du profil ne s'écrit pas" in offre_txt  # règle n°1
        assert "Poste visé : Alternance systèmes et réseaux, pôle SI" in offre_txt
        assert "Canal de candidature : Formulaire de candidature spontanée" in offre_txt
        infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
        assert infos["type"] == "candidature_spontanee"
        assert infos["poste"] == "Alternance systèmes et réseaux, pôle SI"  # poste visé repris
        assert infos["canal"] == "Formulaire de candidature spontanée"


def test_route_complete(tmp_path):
    import io

    from app.serveur import app

    client = app.test_client()
    envoi = lambda: {"fichier": (io.BytesIO(fichier_json(entreprise()).encode()), "spontanees.json")}  # noqa: E731
    r = client.post("/api/spontanees/importer", content_type="multipart/form-data", data=envoi())
    assert r.status_code == 200, r.get_json()
    bilan = r.get_json()
    assert (bilan["recues"], bilan["nouvelles"]) == (1, 1)

    trie = client.get("/api/tri/entreprises").get_json()
    assert trie[0]["nom"] == "Exemple Portuaire" and trie[0]["argumentaire"] == ARGUMENTAIRE
    assert trie[0]["priorite"] == 1 and trie[0]["canal"] == "Formulaire de candidature spontanée"

    encore = client.post("/api/spontanees/importer", content_type="multipart/form-data", data=envoi()).get_json()
    assert (encore["nouvelles"], encore["deja_connues"]) == (0, 1)
    refuse = client.post("/api/spontanees/importer",
                         json={"version": 1, "candidatures_spontanees": [entreprise(url="pas un lien")]})
    assert refuse.status_code == 400 and "rien n'a été importé" in refuse.get_json()["erreur"]
