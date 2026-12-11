"""Le serveur de l'interface : chaque route décrite dans interface/API_attendue_par_l_interface.md. Sans réseau ni Claude."""

import io
import json
from urllib.parse import unquote

import pytest
import yaml

from app import sources
from app.securite import lire_texte
from app.serveur import app
from tests.test_recherche import FausseSource, offre
from tests.test_spontanees import entreprise


@pytest.fixture
def client(tmp_path, monkeypatch):
    resume = tmp_path / "resume_court.md"
    resume.write_text("- Profil de test, junior.", encoding="utf-8")
    monkeypatch.setattr("app.jugement.CHEMIN_RESUME", resume)
    monkeypatch.setattr("app.villes._communes",
                        lambda: [("Le Havre", "76", 166000, "le havre"), ("Le Mans", "72", 145000, "le mans"),
                                 ("Saint-Lô", "50", 19000, "saint lo"), ("Havrincourt", "62", 300, "havrincourt")])
    monkeypatch.setitem(sources.SOURCES, "la_bonne_alternance",
                        FausseSource([offre(id_="1", titre="Admin réseau"), offre(id_="2", titre="Dev web")],
                                     [entreprise()]))
    monkeypatch.setattr("app.sources.geocoder", lambda ville: (49.4958, 0.1312))
    return app.test_client()


RECHERCHE = {"types_contrat": ["alternance"], "disponibilite": "dès janvier 2027", "domaines": ["Réseaux"],
             "ville": "Le Havre", "rayon_km": 50, "mots_cles": "", "age_max_jours": 30, "romes": "M1810, M1805",
             "niveau_diplome": "Bac+5"}


def _ok(reponse, code=200):
    assert reponse.status_code == code, reponse.get_json()
    return reponse.get_json()


def _jusqu_au_tri(client):
    _ok(client.post("/api/recherche", json=RECHERCHE))
    _ok(client.post("/api/jugement/preparer"))
    jugement = [{"n": 1, "score": 15.5, "raison": "Réseau, junior", "niveau_requis": "junior"},
                {"n": 2, "score": 6, "raison": "Développement web pur", "niveau_requis": "junior"}]
    from app import jugement as module  # la fausse source n'a pas de vérification niveau 2 : aucun appel réseau

    (module.DONNEES / "jugement.json").write_text(json.dumps(jugement), encoding="utf-8")
    return _ok(client.post("/api/jugement/importer"))


# --- Interface et sécurité ----------------------------------------------------------

def test_page_servie(client):
    reponse = client.get("/")
    assert reponse.status_code == 200 and b"Assistant de candidature" in reponse.data
    assert b"demo: false" in reponse.data


def test_un_autre_site_ne_peut_rien_declencher(client):
    assert client.post("/api/tri/annuler", headers={"Origin": "https://site-malveillant.example"}).status_code == 403
    reponse = client.get("/api/reglages", headers={"Origin": "http://localhost:5500"})
    assert reponse.headers["Access-Control-Allow-Origin"] == "http://localhost:5500"


# --- Recherche ----------------------------------------------------------------------

def test_recherche_sans_disponibilite_refusee(client):
    assert _ok(client.get("/api/recherche"))["disponibilite"] == ""
    erreur = _ok(client.post("/api/recherche", json=RECHERCHE | {"disponibilite": "  "}), 400)["erreur"]
    assert "disponibilité" in erreur


def test_recherche_complete(client):
    bilan = _ok(client.post("/api/recherche", json=RECHERCHE))
    assert bilan == {"vues": 2, "deja_connues": 0, "doublons": 0, "ecartees": 0, "nouvelles": 2, "entreprises": 1, "erreurs": []}
    sauve = _ok(client.get("/api/recherche"))
    assert sauve["romes"] == "M1810,M1805" and sauve["domaines"] == ["Réseaux"] and sauve["niveau_diplome"] == "Bac+5"


def test_villes(client):
    assert _ok(client.get("/api/villes?q=le")) == [{"nom": "Le Havre", "dep": "76"}, {"nom": "Le Mans", "dep": "72"}]
    noms = [v["nom"] for v in _ok(client.get("/api/villes?q=havr"))]
    assert noms == ["Havrincourt", "Le Havre"]  # d'abord « commence par », puis « un mot commence par »
    assert _ok(client.get("/api/villes?q=saint lo")) == []  # nom déjà exact : rien à proposer
    assert _ok(client.get("/api/villes?q=LÔ")) == [{"nom": "Saint-Lô", "dep": "50"}]


# --- Jugement, écartées, tri ------------------------------------------------------------

def test_jugement_puis_ecartees_et_reprise(client):
    assert _ok(client.post("/api/jugement/importer"), 400)["erreur"].startswith("Claude n'a pas encore")
    bilan = _jusqu_au_tri(client)
    assert bilan == {"retenues": 1, "ecartees": 1, "fermees": 0, "oubliees": 0, "erreurs": []}
    ecartees = _ok(client.get("/api/ecartees"))
    assert [e["raison"] for e in ecartees] == ["Développement web pur"]
    _ok(client.post(f"/api/ecartees/{ecartees[0]['id']}/reprendre"))
    assert len(_ok(client.get("/api/tri/offres"))) == 2


def test_tri_garder_annuler(client):
    _jusqu_au_tri(client)
    offre_ = _ok(client.get("/api/tri/offres"))[0]
    assert offre_["score"] == 15.5 and offre_["contrat"] == "alternance"
    assert _ok(client.get("/api/tri/entreprises"))[0]["nom"] == "L'AUTRE INFORMATIQUE"
    messages = _ok(client.post("/api/tri/decision", json={"id": offre_["id"], "decision": "garder"}))["messages"]
    assert messages[0].startswith("Dossier créé")
    dossiers = _ok(client.get("/api/dossiers"))
    assert [d["statut"] for d in dossiers] == ["attente_claude"] and dossiers[0]["type"] == "offre"
    assert _ok(client.get("/api/dossiers/consigne"))["nombre"] == 1
    _ok(client.post("/api/tri/annuler"))
    assert _ok(client.get("/api/dossiers")) == []
    assert _ok(client.post("/api/tri/annuler"), 400)["erreur"] == "Rien à annuler."


# --- Dossiers ----------------------------------------------------------------------

@pytest.fixture
def dossier_id(client, contenu):
    _jusqu_au_tri(client)
    offre_ = _ok(client.get("/api/tri/offres"))[0]
    _ok(client.post("/api/tri/decision", json={"id": offre_["id"], "decision": "garder"}))
    id_ = _ok(client.get("/api/dossiers"))[0]["id"]
    from app import dossier

    dossier.fichier(dossier.RACINE_CANDIDATURES / dossier.OFFRES / id_, "contenu.yaml").write_text(
        yaml.safe_dump(contenu.model_dump(), allow_unicode=True), encoding="utf-8")
    return id_


def test_detail_et_generation_partielle(client, dossier_id):
    detail = _ok(client.get(f"/api/dossiers/{dossier_id}"))
    assert detail["statut"] == "a_generer" and detail["cv_url"] is None and detail["lettre"] == ""
    resultat = _ok(client.post(f"/api/dossiers/{dossier_id}/generer", json={"elements": ["cv"]}))
    assert resultat["fichiers"] == ["cv.pdf", "fiche.md"]
    assert resultat["avertissements"][0] == "1 écart(s) avec ton profil à relire"
    detail = _ok(client.get(f"/api/dossiers/{dossier_id}"))
    assert detail["cv_url"].endswith(f"/fichiers/{dossier_id}/cv.pdf") and detail["cv_ats_url"] is None
    assert detail["fiche_markdown"].startswith("## Poste\n\n- **Entreprise** :") and "Écarts" not in detail["fiche_markdown"]
    assert detail["ecarts"] == ["Anglais courant demandé"]
    assert client.get(f"/fichiers/{dossier_id}/cv.pdf").data[:4] == b"%PDF"
    assert client.get(f"/fichiers/{dossier_id}/contenu.yaml").status_code == 404


def test_modifier_lettre_et_mail(client, dossier_id):
    _ok(client.post(f"/api/dossiers/{dossier_id}/generer"))
    assert _ok(client.get(f"/api/dossiers/{dossier_id}"))["statut"] == "a_relire"
    _ok(client.put(f"/api/dossiers/{dossier_id}/lettre", json={"texte": "Lettre relue."}))
    detail = _ok(client.get(f"/api/dossiers/{dossier_id}"))
    assert detail["statut"] == "modifie" and detail["lettre"] == "Lettre relue.\n"
    _ok(client.put(f"/api/dossiers/{dossier_id}/mail",
                   json={"destinataire": "rh@exemple.fr", "objet": "Candidature", "corps": "Bonjour,\nMerci."}))
    assert _ok(client.get(f"/api/dossiers/{dossier_id}"))["mail"]["destinataire"] == "rh@exemple.fr"
    lien = _ok(client.get(f"/api/dossiers/{dossier_id}/mailto"))["lien"]
    assert lien.startswith("mailto:rh@exemple.fr?subject=Candidature") and unquote(lien).endswith("Bonjour,\nMerci.")


def test_envoye_ajoute_au_suivi_une_seule_fois(client, dossier_id):
    _ok(client.post(f"/api/dossiers/{dossier_id}/statut", json={"statut": "envoye"}))
    _ok(client.post(f"/api/dossiers/{dossier_id}/statut", json={"statut": "envoye"}))
    suivi = _ok(client.get("/api/suivi"))
    assert len(suivi) == 1 and suivi[0]["etat"] == "envoyee" and suivi[0]["contrat"] == "alternance"
    assert _ok(client.post(f"/api/dossiers/{dossier_id}/statut", json={"statut": "expedie"}), 400)


def test_redaction_automatique(client, dossier_id, contenu, monkeypatch):
    from app import dossier

    dossier.fichier(dossier.RACINE_CANDIDATURES / dossier.OFFRES / dossier_id, "contenu.yaml").unlink()
    reponse = "```yaml\n" + yaml.safe_dump(contenu.model_dump(), allow_unicode=True) + "```"
    monkeypatch.setattr("app.redaction.lancer_claude", lambda consigne, modele, effort: (reponse, {"entree": 900, "sortie": 400}))
    _ok(client.put("/api/ia", json={"fournisseur": "claude_code", "mode": "api"}))
    assert _ok(client.post("/api/dossiers/rediger")) == {"ok": True, "nombre": 1, "erreurs": []}
    assert _ok(client.get("/api/dossiers"))[0]["statut"] == "a_relire"


def test_redaction_automatique_refuse_un_identifiant_invente(client, dossier_id, contenu, monkeypatch):
    from app import dossier

    dossier.fichier(dossier.RACINE_CANDIDATURES / dossier.OFFRES / dossier_id, "contenu.yaml").unlink()
    faux = contenu.model_dump() | {"projets": ["projet_invente"]}
    monkeypatch.setattr("app.redaction.lancer_claude", lambda c, modele, effort: (yaml.safe_dump(faux), {"entree": 1, "sortie": 1}))
    _ok(client.put("/api/ia", json={"fournisseur": "claude_code", "mode": "api"}))
    assert "absents du profil" in _ok(client.post("/api/dossiers/rediger"), 400)["erreur"]
    assert _ok(client.get("/api/dossiers"))[0]["statut"] == "attente_claude"


# --- Offre ajoutée à la main ----------------------------------------------------------

def test_offre_manuelle_par_fichier(client):
    texte = "Stage administrateur réseau chez Exemple SA au Havre. " * 5
    reponse = _ok(client.post("/api/offre-manuelle", content_type="multipart/form-data",
                              data={"fichier": (io.BytesIO(texte.encode()), "stage_reseau.txt")}))
    assert "Dossier 1 : écris contenu.yaml" in reponse["consigne"]
    dossier = _ok(client.get("/api/dossiers"))[0]
    assert dossier["id"] == reponse["dossier"] and dossier["statut"] == "attente_claude"


def test_route_renvoie_l_entreprise_et_le_poste(client):
    texte = "Entreprise : Acme Industrie\nPoste : Stage administrateur réseau\n" + "Missions variées au Havre. " * 8
    donnees = _ok(client.post("/api/offre-manuelle", content_type="multipart/form-data",
                              data={"fichier": (io.BytesIO(texte.encode()), "offre.txt")}))
    assert (donnees["entreprise"], donnees["poste"]) == ("Acme Industrie", "Stage administrateur réseau")
    assert donnees["automatique"] is False and "acme-industrie" in donnees["dossier"]



def test_avis_de_claude_sur_une_offre_donnee(client, monkeypatch):
    texte = "Entreprise : Acme Industrie\nPoste : Stage administrateur réseau\n" + "Missions variées au Havre. " * 8
    envoi = lambda: {"fichier": (io.BytesIO(texte.encode()), "offre.txt")}  # noqa: E731
    r = _ok(client.post("/api/offre-avis", content_type="multipart/form-data", data=envoi()))
    assert r["statut"] == "a_juger" and not r["automatique"] and "Juge les nouvelles offres" in r["consigne"]
    monkeypatch.setattr("app.automatique.mode_automatique", lambda: True)
    monkeypatch.setattr("app.automatique.lancer_claude", lambda *a, **k: (
        '[{"n": 1, "score": 16, "raison": "Réseau, junior", "niveau_requis": "junior"}]', {"entree": 1, "sortie": 1}))
    r = _ok(client.post("/api/offre-avis", content_type="multipart/form-data", data=envoi()))
    assert (r["statut"], r["score"], r["raison"]) == ("retenue", 16, "Réseau, junior")
    trie = [o for o in _ok(client.get("/api/tri/offres")) if o["id"] == r["id"]][0]
    assert trie["source_libelle"] == "offre donnée par toi"



def test_ecartees_avec_note_seuil_et_explication(client, monkeypatch):
    texte = "Entreprise : Acme Industrie\nPoste : Stage développeur\n" + "Missions variées au Havre. " * 8
    r = _ok(client.post("/api/offre-avis", content_type="multipart/form-data",
                        data={"fichier": (io.BytesIO(texte.encode()), "offre.txt")}))
    from app.memoire import Memoire
    with Memoire() as m:
        m.modifier("offre", r["id"], statut="ecartee", score=8, raison="Hors cible", niveau_requis="junior")
    e = [x for x in _ok(client.get("/api/ecartees")) if x["id"] == r["id"]][0]
    assert (e["score"], e["seuil"], e["explication"]) == (8, 12, None)
    demande = _ok(client.post(f"/api/ecartees/{r['id']}/explication"))  # copier-coller : la demande, masquée
    assert demande["explication"] is None and "8/20" in demande["consigne"]
    monkeypatch.setattr("app.automatique.mode_automatique", lambda: True)
    monkeypatch.setattr("app.ia.lancer_claude", lambda *a, **k: (
        '{"correspond": ["Stage"], "manque": ["Loin"], "relecture": "", "conclusion": "Non."}', {"entree": 1, "sortie": 1}))
    assert _ok(client.post(f"/api/ecartees/{r['id']}/explication"))["explication"]["manque"] == ["Loin"]
    assert [x for x in _ok(client.get("/api/ecartees")) if x["id"] == r["id"]][0]["explication"]["conclusion"] == "Non."


def test_offre_manuelle_refuse_linkedin_et_formats_inconnus(client):
    assert "LinkedIn" in _ok(client.post("/api/offre-manuelle", json={"lien": "https://www.linkedin.com/jobs/1"}), 400)["erreur"]
    erreur = _ok(client.post("/api/offre-manuelle", content_type="multipart/form-data",
                             data={"fichier": (io.BytesIO(b"x"), "offre.exe")}), 400)["erreur"]
    assert "Format non pris en charge" in erreur
    assert _ok(client.post("/api/offre-manuelle", json={}), 400)["erreur"] == "Donne un lien ou un fichier."


# --- Suivi, réglages, bilan, documents, IA ------------------------------------------------

def test_suivi_crud(client):
    cree = _ok(client.post("/api/suivi", json={"entreprise": "Havre Cloud", "poste": "Stage DevOps",
                                              "date_envoi": "2026-10-12", "contrat": "stage", "type": "offre"}))
    assert cree["etat"] == "envoyee" and cree["reponse"] == "aucune"
    maj = _ok(client.put(f"/api/suivi/{cree['id']}", json={"etat": "entretien", "reponse": "positive"}))
    assert (maj["etat"], maj["reponse"]) == ("entretien", "positive")
    _ok(client.delete(f"/api/suivi/{cree['id']}"))
    assert _ok(client.get("/api/suivi")) == []


def test_reglages_sur_20(client):
    assert _ok(client.get("/api/reglages")) == {"seuil": 12, "max_jugees_par_jour": 50, "max_dossiers_par_jour": 5,
                                                "max_adresses_par_jour": 3, "sources_desactivees": [],
                                                "modele_cv": "bandeau"}
    assert _ok(client.put("/api/reglages", json={"seuil": 13.5, "max_jugees_par_jour": 20, "max_dossiers_par_jour": 3}))["seuil"] == 13.5
    assert _ok(client.put("/api/reglages", json={"seuil": 25, "max_jugees_par_jour": 20, "max_dossiers_par_jour": 3}), 400)


def test_bilan(client):
    _jusqu_au_tri(client)
    assert _ok(client.get("/api/bilan")) == {"jugees": 2, "retenues": 1, "ecartees_claude": 1, "gardees": 0,
                                             "dossiers_crees": 0, "dossiers_generes": 0}


def test_documents_et_objectifs_dans_le_jugement(client):
    texte = "Je vise l'administration réseau et la cybersécurité, en alternance, près du Havre. " * 2
    _ok(client.post("/api/documents", content_type="multipart/form-data",
                    data={"categorie": "objectif", "fichiers": [(io.BytesIO(texte.encode()), "Ce_que_je_vise.txt")]}))
    document = _ok(client.get("/api/documents"))[0]
    assert document["categorie"] == "objectif" and document["utilise"] is True and document["taille"] == len(texte.encode())
    _ok(client.post("/api/recherche", json=RECHERCHE))
    _ok(client.post("/api/jugement/preparer"))
    from app import jugement

    lot = lire_texte((jugement.DONNEES / "lot_a_juger.md"))
    assert "## Ce que je vise" in lot and "Domaines : Réseaux." in lot and "cybersécurité" in lot
    _ok(client.put(f"/api/documents/{document['id']}", json={"utilise": False}))
    _ok(client.delete(f"/api/documents/{document['id']}"))
    assert _ok(client.get("/api/documents")) == []


def test_ia_mode_manuel(client, monkeypatch):
    monkeypatch.setattr("app.ia.cle_definie", lambda fournisseur: False)  # pas d'accès au vrai Trousseau
    # Claude Code n'est pas installé pendant les tests : le mode copier-coller est choisi tout seul
    assert _ok(client.get("/api/ia")) == {"fournisseur": "claude_code", "modele": "", "url_base": "", "mode": "manuel",
                                          "cle_definie": False}
    assert _ok(client.put("/api/ia", json={"fournisseur": "claude_code", "mode": "manuel"}))["mode"] == "manuel"
    assert _ok(client.post("/api/ia/tester"))["message"] == "Mode copier-coller : rien à tester ici."
    assert "automatique" in _ok(client.post("/api/dossiers/rediger"), 400)["erreur"]


def test_ia_cle_jamais_renvoyee(client, monkeypatch):
    cles = {}
    monkeypatch.setattr("app.serveur.enregistrer_cle", lambda f, c: cles.update({f: c}))
    monkeypatch.setattr("app.ia.cle_definie", lambda f: f in cles)
    etat = _ok(client.put("/api/ia", json={"fournisseur": "mistral", "mode": "manuel", "cle_api": "secret-123"}))
    assert etat["cle_definie"] is True and "secret-123" not in json.dumps(etat) and cles == {"mistral": "secret-123"}


def test_ia_non_branchee_jamais_enregistree_en_connexion_directe(client):
    avant = _ok(client.get("/api/ia"))
    refus = _ok(client.put("/api/ia", json={"fournisseur": "google", "mode": "api", "modele": "qsd"}), 400)
    assert "Gemini n'est pas encore branché" in refus["erreur"]
    assert _ok(client.get("/api/ia")) == avant  # rien n'a changé


def test_tester_n_enregistre_rien(client):
    avant = _ok(client.get("/api/ia"))
    essai = _ok(client.post("/api/ia/tester", json={"fournisseur": "google", "mode": "api", "modele": "qsd"}), 400)
    assert "pas encore branché" in essai["erreur"]
    assert _ok(client.post("/api/ia/tester", json={"fournisseur": "google", "mode": "manuel"}))["message"].startswith(
        "Mode copier-coller")
    assert _ok(client.get("/api/ia")) == avant  # la saisie testée n'a jamais été enregistrée


def test_claude_lance_sans_l_environnement_de_l_app(monkeypatch):
    from app import ia

    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://proxy-de-l-app")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "x")
    env = ia.env_propre()
    assert not [k for k in env if k.startswith(("CLAUDE", "ANTHROPIC"))] and "PATH" in env


def test_claude_non_connecte_message_precis(monkeypatch):
    from types import SimpleNamespace

    from app import ia

    monkeypatch.setattr(ia.shutil, "which", lambda nom: "/usr/local/bin/claude")
    monkeypatch.setattr(ia.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout='{"loggedIn": false}', returncode=0))
    with pytest.raises(ia.ErreurIA, match="claude auth login"):
        ia.lancer_claude("Bonjour")


def test_reponse_claude_lue_malgre_les_lignes_de_journal(monkeypatch):
    from types import SimpleNamespace

    from app import ia

    sortie = ('{"type": "result", "is_error": false, "result": "connexion OK", '
              '"usage": {"input_tokens": 9, "cache_creation_input_tokens": 377, "output_tokens": 53}}\n'
              "Client.listTools() called but server does not advertise tools capability\n")
    appels = []

    def faux_run(commande, **options):
        appels.append((commande, options))
        if commande[:3] == ["claude", "auth", "status"]:
            return SimpleNamespace(stdout='{"loggedIn": true}', returncode=0)
        return SimpleNamespace(stdout=sortie, stderr="", returncode=0)

    monkeypatch.setattr(ia.shutil, "which", lambda nom: "/usr/local/bin/claude")
    monkeypatch.setattr(ia.subprocess, "run", faux_run)
    assert ia.lancer_claude("Bonjour", modele="haiku") == ("connexion OK", {"entree": 386, "sortie": 53})
    commande, options = appels[-1]
    assert "--system-prompt" in commande and "--strict-mcp-config" in commande and commande[commande.index("--tools") + 1] == ""
    assert "logiciel_cv" not in options["cwd"]  # dossier neutre : le CLAUDE.md du projet n'est pas chargé


def test_usage_et_estimations(client, dossier_id, monkeypatch):
    from app import dossier, usage

    dossier.fichier(dossier.RACINE_CANDIDATURES / dossier.OFFRES / dossier_id, "contenu.yaml").unlink()  # le dossier attend la rédaction
    etat = _ok(client.get("/api/usage"))
    assert etat["estimation"]["redaction"]["dossiers"] == 1 and etat["estimation"]["redaction"]["tokens"] > 4000
    assert etat["estimation"]["redaction"]["pct_session"] is None  # rien mesuré encore
    assert etat["estimation"]["jugement"] == {"offres": 0, "tokens": 0, "pct_session": None}

    def fausse_question(consigne, modele, delai):
        usage.enregistrer({"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.41, "resetsAt": 1}}})
        return "OK", {"entree": 386, "sortie": 5}

    monkeypatch.setattr("app.ia.lancer_claude", fausse_question)
    _ok(client.put("/api/ia", json={"fournisseur": "claude_code", "mode": "api"}))
    assert _ok(client.post("/api/usage/actualiser"))["session_pct"] == 41


def test_fichier_trop_lourd_refuse(client):
    gros = io.BytesIO(b"x" * (20 * 1024 * 1024 + 1))
    r = client.post("/api/offre-manuelle", content_type="multipart/form-data", data={"fichier": (gros, "offre.txt")})
    assert r.status_code == 413 and "20 Mo" in r.get_json()["erreur"]
