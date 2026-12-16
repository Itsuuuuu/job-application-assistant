"""Statuts qui avancent tout seuls : jugement après recherche, rédaction après « Garder », offres pourvues, suivi."""

import json
from datetime import date, timedelta

import pytest
import yaml

from app import automatique, suivi
from app.dossier import fichier
from app.memoire import Memoire
from app.recherche import ParametresRecherche, lancer_recherche
from app.reglages import Reglages
from app.tri import decider
from app.validation import lister_dossiers, statut
from tests.test_recherche import LE_HAVRE, FausseSource, offre


@pytest.fixture
def memoire(tmp_path):
    with Memoire(tmp_path / "offres.db") as m:
        yield m


@pytest.fixture
def offres_a_juger(tmp_path, memoire, monkeypatch):
    resume = tmp_path / "resume_court.md"
    resume.write_text("- Profil de test.", encoding="utf-8")
    monkeypatch.setattr("app.jugement.CHEMIN_RESUME", resume)
    parametres = ParametresRecherche(ville="Le Havre", types_contrat=["alternance"], disponibilite="dès janvier 2027")
    lancer_recherche(parametres, sources=[FausseSource([offre(id_="1", titre="Admin réseau"), offre(id_="2", titre="Vendeur")])],
                     geocoder=lambda v: LE_HAVRE, memoire=memoire)
    return memoire


def faux_claude(reponse):
    appels = []

    def lancer(message, modele=""):
        appels.append((message, modele))
        return reponse, {"entree": 500, "sortie": 60}
    return lancer, appels


def test_jugement_automatique(offres_a_juger):
    jugements = [{"n": 1, "score": 16, "raison": "Réseau", "niveau_requis": "junior"},
                 {"n": 2, "score": 3, "raison": "Hors domaine", "niveau_requis": "junior"}]
    lancer, appels = faux_claude("Voici le jugement :\n" + json.dumps(jugements) + "\nBonne journée")
    bilan = automatique.juger_automatiquement(offres_a_juger, Reglages(), lancer=lancer)
    assert bilan.retenues == ["la_bonne_alternance:1"] and bilan.ecartees == ["la_bonne_alternance:2"]
    assert appels[0][1] == "haiku" and "Admin réseau" in appels[0][0]
    assert automatique.juger_automatiquement(offres_a_juger, Reglages(), lancer=lancer) is None  # plus rien à juger
    assert offres_a_juger.bilan()["tokens_jugement"] == 560


def test_jugement_automatique_reponse_illisible(offres_a_juger):
    lancer, _ = faux_claude("Désolé, je ne peux pas.")
    with pytest.raises(ValueError, match="liste JSON"):
        automatique.juger_automatiquement(offres_a_juger, Reglages(), lancer=lancer)
    assert len(offres_a_juger.offres("a_juger")) == 2  # rien de perdu : elles restent à juger


def test_offres_pourvues_fermees_une_fois_par_jour(offres_a_juger):
    m = offres_a_juger
    m.modifier("offre", "la_bonne_alternance:1", statut="retenue")
    verifiees = []

    def verifier(ligne):
        verifiees.append(ligne["id"])
        return False

    assert automatique.reverifier_offres(m, verifier) == ["la_bonne_alternance:1"]
    assert m.ligne("offre", "la_bonne_alternance:1")["statut"] == "fermee"
    m.modifier("offre", "la_bonne_alternance:1", statut="retenue")
    assert automatique.reverifier_offres(m, verifier) == [] and verifiees == ["la_bonne_alternance:1"]  # déjà vue aujourd'hui


def test_offre_gardee_pourvue_avertit_dans_le_dossier(offres_a_juger, tmp_path, profil):
    m = offres_a_juger
    m.modifier("offre", "la_bonne_alternance:1", statut="retenue")
    decider("la_bonne_alternance:1", "garder", m, racine=tmp_path / "mes_cv", profil=profil)
    automatique.reverifier_offres(m, lambda ligne: False)
    assert m.ligne("offre", "la_bonne_alternance:1")["statut"] == "gardee"  # le dossier reste à toi
    ecarts = lister_dossiers(tmp_path / "mes_cv")[0]["ecarts"]
    assert ecarts[0].startswith("L'offre n'est plus en ligne")


def test_redaction_en_arriere_plan_jusqu_a_a_relire(dossier_pret, contenu, profil, monkeypatch):
    fichier(dossier_pret, "contenu.yaml").unlink()
    monkeypatch.setattr("app.redaction.charger_profil", lambda: profil)
    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", dossier_pret.parent.parent)
    lancer, appels = faux_claude(yaml.safe_dump(contenu.model_dump(), allow_unicode=True))
    automatique.rediger_en_arriere_plan(attendre=True, lancer=lancer)
    # lettre et mail trop courts : une correction courte pour chacun ; la réponse hors sujet est refusée, ils restent
    assert statut(dossier_pret) == "a_relire" and len(appels) == 3
    assert appels[1][0].startswith("Corrige cette lettre") and appels[2][0].startswith("Corrige ce mail")


def test_suivi_relance_puis_cloture(tmp_path):
    with Memoire(tmp_path / "s.db") as m:
        aujourd_hui = date(2026, 12, 1)
        recent = suivi.ajouter("A", date_envoi=(aujourd_hui - timedelta(days=12)).isoformat(), memoire=m)
        ancien = suivi.ajouter("B", date_envoi=(aujourd_hui - timedelta(days=50)).isoformat(), memoire=m)
        repondu = suivi.ajouter("C", date_envoi=(aujourd_hui - timedelta(days=50)).isoformat(), memoire=m)
        suivi.mettre_a_jour(repondu["id"], reponse="positive", memoire=m)
        par_id = {s["id"]: s for s in suivi.lister(m, aujourd_hui)}
    assert par_id[recent["id"]]["a_relancer"] is True and par_id[recent["id"]]["etat"] == "envoyee"
    assert par_id[ancien["id"]]["etat"] == "cloturee"
    assert par_id[repondu["id"]]["etat"] == "envoyee"  # une réponse arrivée : jamais clôturé d'office


def test_mail_ouvert_propose_envoye(dossier_pret, profil):
    from app.dossier import generer_documents

    from app.validation import marquer

    assert lister_dossiers(dossier_pret.parent.parent)[0]["envoi_a_confirmer"] is False  # pas encore de documents
    generer_documents(dossier_pret, profil=profil)
    ligne = lister_dossiers(dossier_pret.parent.parent)[0]
    assert ligne["envoi_a_confirmer"] is True and "documents sont prêts" in ligne["envoi_raison"]  # la cloche
    automatique.remarquer_ouverture_mail(dossier_pret)
    assert "mail a été ouvert" in lister_dossiers(dossier_pret.parent.parent)[0]["envoi_raison"]
    marquer(dossier_pret, "envoye")
    assert lister_dossiers(dossier_pret.parent.parent)[0]["envoi_a_confirmer"] is False


def test_copier_coller_ne_lance_rien(monkeypatch, offres_a_juger):
    assert automatique.apres_recherche(offres_a_juger) == []  # mode automatique coupé : pas d'appel à l'IA


def test_redaction_en_effort_reduit(monkeypatch, dossier_pret):
    from app import redaction
    from app.dossier import fichier

    recu = {}
    fichier(dossier_pret, "contenu.yaml").unlink()
    monkeypatch.setattr(redaction, "lancer_claude", lambda m, modele, effort: recu.update(effort=effort) or ("pas du yaml: [", {"entree": 1, "sortie": 1}))
    redaction.rediger_tous(racine=dossier_pret.parent.parent)
    assert recu == {"effort": "low"}


def test_ancien_claude_code_sans_option_effort(monkeypatch):
    from types import SimpleNamespace

    from app import ia

    commandes = []

    def run(commande, **k):
        commandes.append(commande)
        if "--effort" in commande:
            return SimpleNamespace(returncode=1, stdout="", stderr="error: unknown option '--effort'")
        return SimpleNamespace(returncode=0, stderr="", stdout='{"type":"result","result":"ok","usage":{"input_tokens":1,"output_tokens":1}}\n')

    monkeypatch.setattr(ia, "verifier_connexion", lambda: None)
    monkeypatch.setattr(ia.shutil, "which", lambda n: "/claude")
    monkeypatch.setattr(ia.subprocess, "run", run)
    assert ia.lancer_claude("Bonjour", effort="low")[0] == "ok" and len(commandes) == 2
