"""Offre ajoutée à la main (bouton ou glisser-déposer) : l'entreprise et le poste sont lus par le code (0 token),
seulement s'ils sont écrits dans l'offre. Rien n'est deviné : sinon « À identifier », l'IA les trouvera en rédigeant."""

import json

import yaml

from app import lecture
from app.dossier import A_IDENTIFIER, fichier, preparer_offre_manuelle
from app.securite import lire_texte

PAGE = """<html><head><title>Alternance développeur Python H/F - Carrières</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
  {"@type": "WebPage", "name": "Carrières"},
  {"@type": ["JobPosting"], "title": "Alternance développeur Python H/F",
   "hiringOrganization": {"@type": "Organization", "name": "Acme Industrie"}}]}</script>
<script type="application/ld+json">{ cassé </script></head>
<body><h1>Alternance développeur Python</h1><p>""" + "Vous développez des API REST pour nos clients portuaires. " * 6 + "</p></body></html>"


def test_offre_structuree_de_la_page():
    assert lecture.offre_structuree(PAGE) == {"poste": "Alternance développeur Python H/F", "entreprise": "Acme Industrie"}
    assert lecture.offre_structuree("<html><body>Rien</body></html>") == {}
    titre, texte = lecture._texte_html(PAGE)
    assert texte.startswith("Poste : Alternance développeur Python H/F\nEntreprise : Acme Industrie\n")
    assert lecture.identifier(titre, texte) == ("Acme Industrie", "Alternance développeur Python H/F")


def test_identifier_par_les_lignes_ou_le_titre():
    texte = "OFFRE D'ALTERNANCE\nSociété : Havre Cloud SAS\nIntitulé du poste : Technicien systèmes et réseaux\nMissions…"
    assert lecture.identifier("offre", texte) == ("Havre Cloud SAS", "Technicien systèmes et réseaux")
    assert lecture.identifier("Stage DevOps chez Seine Télécom | Jobs", "Vous automatisez…") == ("Seine Télécom", "Stage DevOps")
    assert lecture.identifier("offre stage", "Nous recherchons un stagiaire. Poste à pourvoir en mars.") == ("", "")


def test_dossier_nomme_d_apres_l_offre(tmp_path, profil):
    texte = "Entreprise : Acme Industrie\nPoste : Alternance développeur Python\n" + "Vous développez des API. " * 10
    dossier = preparer_offre_manuelle("offre_42", texte, racine=tmp_path, profil=profil)
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    assert (infos["entreprise"], infos["poste"]) == ("Acme Industrie", "Alternance développeur Python")
    assert infos["a_identifier"]  # l'IA vérifie quand même en rédigeant
    inconnu = preparer_offre_manuelle("offre 43", "Vous développez des API. " * 10, racine=tmp_path, profil=profil)
    infos = yaml.safe_load(lire_texte(fichier(inconnu, "infos.yaml")))
    assert (infos["entreprise"], infos["poste"]) == (A_IDENTIFIER, "offre 43")



def test_l_ia_ne_remplace_pas_un_nom_trouve_par_a_identifier(dossier_pret, profil, monkeypatch):
    from app.dossier import _ecrire_yaml, generer_documents

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    chemin = fichier(dossier_pret, "infos.yaml")
    _ecrire_yaml(chemin, yaml.safe_load(lire_texte(chemin)) | {"a_identifier": True})
    contenu = yaml.safe_load(fichier(dossier_pret, "contenu.yaml").read_text(encoding="utf-8"))
    contenu["fiche"] |= {"nom_entreprise": A_IDENTIFIER, "poste": "Stage développeur full stack"}
    fichier(dossier_pret, "contenu.yaml").write_text(yaml.safe_dump(contenu, allow_unicode=True), encoding="utf-8")
    generer_documents(dossier_pret, profil=profil)
    infos = yaml.safe_load(lire_texte(chemin))
    assert (infos["entreprise"], infos["poste"]) == ("Entreprise Test", "Stage développeur full stack")
    assert "a_identifier" not in infos


# --- « Avoir l'avis de Claude » : l'offre donnée passe par le jugement puis par le tri ------------------------------

OFFRE_DONNEE = "Entreprise : Acme Industrie\nPoste : Alternance développeur Python\n" + "Vous développez des API REST. " * 10


def test_offre_donnee_jugee_puis_triee(tmp_path, profil, monkeypatch):
    from app import automatique
    from app.memoire import Memoire
    from app.reglages import Reglages
    from app.tri import a_trier, decider, offre_donnee

    resume = tmp_path / "resume_court.md"
    resume.write_text("- Profil de test, junior.", encoding="utf-8")
    monkeypatch.setattr("app.jugement.CHEMIN_RESUME", resume)
    monkeypatch.setattr("app.jugement.DONNEES", tmp_path)
    with Memoire(tmp_path / "offres.db") as m:
        r = offre_donnee("offre", OFFRE_DONNEE, "https://acme.fr/offre", memoire=m)
        assert (r["statut"], r["entreprise"], r["titre"], r["deja_vue"]) == ("a_juger", "Acme Industrie",
                                                                              "Alternance développeur Python", False)
        reponse = json.dumps([{"n": 1, "score": 15, "raison": "Python et API, en alternance", "niveau_requis": "junior"}])
        automatique.juger_automatiquement(m, Reglages(), lancer=lambda *a, **k: (reponse, {"entree": 1, "sortie": 1}))
        assert [o["id"] for o in a_trier(m)] == [r["id"]]
        encore = offre_donnee("offre", OFFRE_DONNEE, memoire=m)  # jamais jugée deux fois
        assert encore["deja_vue"] and (encore["statut"], encore["score"]) == ("retenue", 15)
        inconnue = offre_donnee("offre 2", "Vous développez des API et des outils internes. " * 8, memoire=m)
        assert inconnue["entreprise"] == A_IDENTIFIER
        m.modifier("offre", inconnue["id"], statut="retenue")
        decider(inconnue["id"], "garder", memoire=m, racine=tmp_path / "cv", profil=profil)
        dossier = next((tmp_path / "cv").rglob("infos.yaml"))
        assert yaml.safe_load(lire_texte(dossier))["a_identifier"]  # l'IA trouvera l'entreprise en rédigeant


# --- « Pourquoi cette note ? » : explication d'une offre écartée, sur clic, une seule fois -------------------------

def test_explication_d_une_offre_ecartee(tmp_path, monkeypatch):
    from app import jugement
    from app.memoire import Memoire
    from app.tri import offre_donnee

    resume = tmp_path / "resume_court.md"
    resume.write_text("- Profil de test, junior, réseaux.", encoding="utf-8")
    monkeypatch.setattr("app.jugement._ce_que_je_vise", lambda: "Domaines : Réseaux.")
    appels = []

    def faux(message, modele):
        appels.append((message, modele))
        return ('Voici : {"correspond": ["Stage en informatique"], "manque": [".NET demandé"], '
                '"relecture": "Un stage est junior : je donnerais 11/20", "conclusion": "Postule si tu vises le dev."}',
                {"entree": 1, "sortie": 1})

    with Memoire(tmp_path / "offres.db") as m:
        r = offre_donnee("offre", OFFRE_DONNEE, memoire=m)
        m.modifier("offre", r["id"], statut="ecartee", score=8, raison="Titre Ingénieur (confirmé)", niveau_requis="confirmé")
        e = jugement.expliquer(r["id"], m, lancer=faux, chemin_resume=resume)
        assert e["manque"] == [".NET demandé"] and "11/20" in e["relecture"]
        assert appels[0][1] == "haiku" and "8/20" in appels[0][0] and "Vous développez des API REST" in appels[0][0]
        assert jugement.expliquer(r["id"], m, lancer=faux, chemin_resume=resume) == e and len(appels) == 1  # gardée


def test_consigne_de_jugement_stage_junior():
    from pathlib import Path

    consigne = (Path(__file__).parent.parent / "code" / "app" / "consigne_jugement.md").read_text(encoding="utf-8")
    assert "Un stage ou une alternance s'adresse à un étudiant" in consigne
