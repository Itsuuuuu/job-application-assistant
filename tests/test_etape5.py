"""Étape 5 : jugement en lot, vérification niveau 2, tri avec annulation, validation et journal."""

import json
import os
import time

import pytest

from app.dossier import fichier
from app.jugement import importer_jugement, preparer_jugement
from app.memoire import Memoire
from app.reglages import Reglages
from app.tri import a_trier, annuler, decider, entreprises_a_trier
from app.validation import consigne_dossiers_en_attente, lister_dossiers, marquer, statut
from tests.test_recherche import FausseSource, offre
from tests.test_spontanees import entreprise


@pytest.fixture
def memoire(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        yield m


@pytest.fixture
def lot(tmp_path, memoire):
    """Trois offres à juger dans la mémoire, et un faux résumé de profil."""
    from app.recherche import ParametresRecherche, lancer_recherche

    parametres = ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="dès janvier 2027")
    offres = [offre(id_=str(i), titre=f"Poste {i}", description="mot " * 400) for i in (1, 2, 3)]
    lancer_recherche(parametres, sources=[FausseSource(offres, [entreprise()])], geocoder=lambda v: (49.4958, 0.1312),
                     memoire=memoire)
    resume = tmp_path / "resume_court.md"
    resume.write_text("- Profil de test, junior.", encoding="utf-8")
    return {"dossier": tmp_path / "donnees", "resume": resume}


def _juger(lot, memoire, jugements, reglages=None, verifier=lambda ligne: True):
    (lot["dossier"] / "jugement.json").write_text(json.dumps(jugements), encoding="utf-8")
    return importer_jugement(memoire, reglages or Reglages(), dossier=lot["dossier"], verifier=verifier)


def J(n, score, raison="Raison courte", niveau="junior"):
    return {"n": n, "score": score, "raison": raison, "niveau_requis": niveau}


# --- Lot ----------------------------------------------------------------------

def test_lot_compact_numeros_courts_et_descriptions_tronquees(lot, memoire):
    chemin, nombre = preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    texte = chemin.read_text(encoding="utf-8")
    assert nombre == 3 and "Profil de test" in texte
    assert "\n1 | Poste 1 | Entreprise A |" in texte and "la_bonne_alternance:1" not in texte
    assert max(len(l) for l in texte.splitlines()) <= 601
    assert "L'AUTRE INFORMATIQUE" not in texte  # les candidatures spontanées ne sont jamais jugées


def test_taille_du_lot_mesure_du_cout(lot, memoire):
    chemin, nombre = preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    assert len(chemin.read_text(encoding="utf-8")) / nombre < 800  # ≈ 200 tokens par offre au maximum


def test_plafond_du_jour(lot, memoire):
    _, nombre = preparer_jugement(memoire, Reglages(max_jugees_par_jour=2), chemin_resume=lot["resume"],
                                  dossier=lot["dossier"])
    assert nombre == 2
    _juger(lot, memoire, [J(1, 14), J(2, 6)])
    _, nombre = preparer_jugement(memoire, Reglages(max_jugees_par_jour=2), chemin_resume=lot["resume"],
                                  dossier=lot["dossier"])
    assert nombre == 0


# --- Import -------------------------------------------------------------------

def test_seuil_et_raisons(lot, memoire):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    bilan = _juger(lot, memoire, [J(1, 16), J(2, 12), J(3, 4, "Poste senior, 5 ans exigés", "senior")])
    assert bilan.retenues == ["la_bonne_alternance:1", "la_bonne_alternance:2"]
    ecartee = memoire.ligne("offre", "la_bonne_alternance:3")
    assert ecartee["statut"] == "ecartee" and ecartee["raison"] == "Poste senior, 5 ans exigés"
    assert ecartee["niveau_requis"] == "senior" and ecartee["score"] == 4


def test_jamais_juge_deux_fois(lot, memoire):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    _juger(lot, memoire, [J(1, 16)])
    bilan = _juger(lot, memoire, [J(1, 4)])
    assert memoire.ligne("offre", "la_bonne_alternance:1")["score"] == 16 and bilan.ecartees == []


@pytest.mark.parametrize("ligne, message", [
    (J(9, 5), "inconnu"),
    (J(1, 21), "Ligne refusée"),
    (J(1, 5, "x" * 200), "Ligne refusée"),
    (J(1, 5, niveau="expert"), "Ligne refusée"),
])
def test_lignes_invalides_refusees(lot, memoire, ligne, message):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    bilan = _juger(lot, memoire, [ligne])
    assert message in bilan.erreurs[0]


def test_offres_oubliees_restent_a_juger(lot, memoire):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    bilan = _juger(lot, memoire, [J(1, 16)])
    assert bilan.oubliees == ["la_bonne_alternance:2", "la_bonne_alternance:3"]
    assert {o["id"] for o in memoire.offres("a_juger")} == set(bilan.oubliees)


def test_json_invalide_message_clair(lot, memoire):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    (lot["dossier"] / "jugement.json").write_text("Voici le jugement : [", encoding="utf-8")
    bilan = importer_jugement(memoire, Reglages(), dossier=lot["dossier"])
    assert "pas du JSON valide" in bilan.erreurs[0]


# --- Niveau 2 -----------------------------------------------------------------

def test_offre_retenue_mais_pourvue_passe_en_fermee(lot, memoire):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    bilan = _juger(lot, memoire, [J(1, 16), J(2, 16)], verifier=lambda l: l["id"] != "la_bonne_alternance:2")
    assert bilan.retenues == ["la_bonne_alternance:1"] and bilan.fermees == ["la_bonne_alternance:2"]
    assert memoire.ligne("offre", "la_bonne_alternance:2")["raison"].startswith("offre pourvue")


def test_verification_lba_par_l_api(monkeypatch):
    from app.sources import la_bonne_alternance as lba

    reponses = {"ouverte": (200, {"offer": {"status": "Active"}}), "pourvue": (200, {"offer": {"status": "Filled"}}),
                "disparue": (404, {}), "panne": (503, {})}

    class R:
        def __init__(self, code, d):
            self.status_code, self._d, self.ok = code, d, code < 400

        def json(self):
            return self._d

    monkeypatch.setenv("LBA_API_KEY", "cle")
    monkeypatch.setattr(lba.requests, "get", lambda url, **k: R(*reponses[url.rsplit("/", 1)[1]]))
    assert [lba.offre_ouverte(f"la_bonne_alternance:{c}") for c in reponses] == [True, False, False, None]


# --- Tri ----------------------------------------------------------------------

@pytest.fixture
def retenues(lot, memoire):
    preparer_jugement(memoire, Reglages(), chemin_resume=lot["resume"], dossier=lot["dossier"])
    _juger(lot, memoire, [J(1, 14.5), J(2, 18), J(3, 2)])
    return memoire


def test_fiches_a_trier_par_score(retenues):
    fiches = a_trier(retenues)
    assert [f["id"] for f in fiches] == ["la_bonne_alternance:2", "la_bonne_alternance:1"]
    assert fiches[0]["score"] == 18 and fiches[1]["score"] == 14.5 and fiches[0]["raison"] and len(fiches[0]["resume"]) <= 300
    assert [e["id"] for e in entreprises_a_trier(retenues)] == ["siret:35157713500087"]


def test_garder_cree_le_dossier(retenues, tmp_path, profil):
    messages = decider("la_bonne_alternance:2", "garder", retenues, racine=tmp_path / "c", profil=profil)
    assert messages[0].startswith("Dossier créé")
    ligne = retenues.ligne("offre", "la_bonne_alternance:2")
    assert ligne["statut"] == "gardee" and os.path.isdir(ligne["dossier"])
    assert "Poste 2" in open(fichier(ligne["dossier"], "offre.txt"), encoding="utf-8").read()


def test_garder_une_entreprise_va_dans_spontanees(retenues, tmp_path, profil):
    decider("siret:35157713500087", "garder", retenues, racine=tmp_path / "c", profil=profil)
    assert "/c/candidatures_spontanees/" in retenues.ligne("entreprise", "siret:35157713500087")["dossier"]


def test_plafond_de_dossiers(retenues, tmp_path, profil):
    reglages = Reglages(max_dossiers_par_jour=1)
    decider("la_bonne_alternance:2", "garder", retenues, reglages=reglages, racine=tmp_path / "c", profil=profil)
    messages = decider("la_bonne_alternance:1", "garder", retenues, reglages=reglages, racine=tmp_path / "c", profil=profil)
    assert "Plafond" in messages[0] and retenues.ligne("offre", "la_bonne_alternance:1")["dossier"] is None


def test_annuler_le_dernier_choix(retenues, tmp_path, profil):
    decider("la_bonne_alternance:1", "rejeter", retenues)
    decider("la_bonne_alternance:2", "garder", retenues, racine=tmp_path / "c", profil=profil)
    dossier = retenues.ligne("offre", "la_bonne_alternance:2")["dossier"]
    assert "Dossier retiré" in annuler(retenues)
    assert retenues.ligne("offre", "la_bonne_alternance:2")["statut"] == "retenue" and not os.path.exists(dossier)
    annuler(retenues)
    assert retenues.ligne("offre", "la_bonne_alternance:1")["statut"] == "retenue"
    assert annuler(retenues) == "Rien à annuler."


def test_annuler_garde_un_dossier_deja_redige(retenues, tmp_path, profil):
    decider("la_bonne_alternance:2", "garder", retenues, racine=tmp_path / "c", profil=profil)
    dossier = retenues.ligne("offre", "la_bonne_alternance:2")["dossier"]
    open(fichier(dossier, "contenu.yaml"), "w").close()
    assert "conservé" in annuler(retenues) and os.path.exists(dossier)


def test_decision_inconnue(retenues):
    with pytest.raises(ValueError):
        decider("la_bonne_alternance:1", "envoyer", retenues)


# --- Validation ---------------------------------------------------------------

def test_statuts_de_validation(dossier_pret, profil):
    racine = dossier_pret.parent.parent  # candidatures/ (offres/ est dedans)
    fichier(dossier_pret, "contenu.yaml").rename(fichier(dossier_pret, "contenu.tmp"))
    assert statut(dossier_pret) == "attente_claude"
    assert "Traite mes offres gardées" in consigne_dossiers_en_attente(racine)
    fichier(dossier_pret, "contenu.tmp").rename(fichier(dossier_pret, "contenu.yaml"))
    assert statut(dossier_pret) == "a_generer"

    from app.dossier import generer_documents
    generer_documents(dossier_pret, profil=profil)
    assert statut(dossier_pret) == "a_relire"
    futur = time.time() + 10
    os.utime(fichier(dossier_pret, "lettre.md"), (futur, futur))
    assert statut(dossier_pret) == "modifie"
    marquer(dossier_pret, "valide")
    assert lister_dossiers(racine)[0]["statut"] == "valide"
    assert "Anglais courant demandé" in lister_dossiers(racine)[0]["ecarts"]


def test_supprime_n_efface_aucun_fichier(dossier_pret):
    avant = sorted(str(f.relative_to(dossier_pret)) for f in dossier_pret.rglob("*"))
    marquer(dossier_pret, "supprime")
    assert statut(dossier_pret) == "supprime" and sorted(str(f.relative_to(dossier_pret)) for f in dossier_pret.rglob("*")) == avant
    with pytest.raises(ValueError):
        marquer(dossier_pret, "envoye_automatiquement")


# --- Journal ------------------------------------------------------------------

def test_journal_de_l_entonnoir(retenues, tmp_path, profil):
    decider("la_bonne_alternance:2", "garder", retenues, racine=tmp_path / "c", profil=profil)
    assert retenues.bilan() == {"jugees": 3, "retenues": 2, "ecartees_claude": 1, "gardees": 1, "dossiers_crees": 1}
