import shutil
from pathlib import Path

import pytest

import yaml

from app.cv import Contenu, Fiche, Mail
from app.profil import charger_profil

OFFRE_FULLSTACK = "Stage développeur full stack : Angular, .NET, APIs, backend et cloud AWS."


def _empreinte_des_vraies_donnees() -> dict:
    from app.profil import CODE, RACINE

    dossiers = [RACINE / "mes_documents", RACINE / "mes_cv", RACINE / "mes_projets", RACINE / "sauvegardes", CODE / "donnees"]
    return {str(f): (f.stat().st_size, f.stat().st_mtime_ns) for d in dossiers if d.exists() for f in d.rglob("*") if f.is_file()}


@pytest.fixture(autouse=True, scope="session")
def vraies_donnees_intactes():
    """Garde-fou : à la fin des tests, aucun de tes vrais fichiers n'a été modifié, créé ou supprimé."""
    avant = _empreinte_des_vraies_donnees()
    yield
    apres = _empreinte_des_vraies_donnees()
    touches = sorted(f for f in avant.keys() | apres.keys() if avant.get(f) != apres.get(f))
    assert not touches, f"Les tests ont touché tes vraies données : {touches[:5]}"


@pytest.fixture(autouse=True)
def parametres_isoles(tmp_path, monkeypatch):
    """Les tests n'écrivent ni ne lisent jamais tes vrais paramètres de recherche."""
    monkeypatch.setattr("app.recherche.CHEMIN_PARAMETRES", tmp_path / "donnees" / "recherche.yaml")
    monkeypatch.setattr("app.memoire.CHEMIN_BASE", tmp_path / "donnees" / "offres.db")
    monkeypatch.setattr("app.reglages.CHEMIN_REGLAGES", tmp_path / "donnees" / "reglages.yaml")
    monkeypatch.setattr("app.ia.CHEMIN_IA", tmp_path / "donnees" / "ia.yaml")
    monkeypatch.setattr("app.documents.DOSSIER_DOCUMENTS", tmp_path / "mes_documents")
    monkeypatch.setattr("app.dossier.RACINE_CANDIDATURES", tmp_path / "candidatures")
    monkeypatch.setattr("app.dossier.EXPORT", tmp_path / "Telechargements")  # jamais dans ton vrai dossier
    monkeypatch.setattr("app.projets.DOSSIER", tmp_path / "mes_projets")
    monkeypatch.setattr("app.charte.lire_couleurs", lambda url: (None, None))  # jamais de vrai site lu
    monkeypatch.setattr("app.charte.couleurs_du_logo", lambda *a, **k: (None, None))  # ni Wikidata
    monkeypatch.setattr("app.entretien.donnees_officielles", lambda *a, **k: None)  # ni l'annuaire officiel
    monkeypatch.setattr("app.jugement.DONNEES", tmp_path / "donnees")
    from app import jugement

    for nom in ("CHEMIN_LOT", "CHEMIN_CORRESPONDANCE", "CHEMIN_JUGEMENT"):  # jamais tes vrais fichiers de lot
        monkeypatch.setattr(jugement, nom, tmp_path / "donnees" / getattr(jugement, nom).name)
    monkeypatch.setattr("app.usage.CHEMIN_USAGE", tmp_path / "donnees" / "usage.json")
    monkeypatch.setattr("app.profil.CHEMIN_PROFIL", Path(__file__).parent / "profil_test.yaml")
    monkeypatch.setattr("app.profil.MES_DOCUMENTS", tmp_path / "mes_documents")
    monkeypatch.setattr("app.profil.RACINE", tmp_path)  # sauvegardes et droits : jamais sur tes vrais dossiers
    monkeypatch.setattr("app.profil.DONNEES", tmp_path / "donnees")
    monkeypatch.setattr("app.securite.SAUVEGARDES", tmp_path / "sauvegardes")
    monkeypatch.setattr("app.sources.commun.CODE", tmp_path)  # jamais ta vraie clé La Bonne Alternance
    monkeypatch.setattr("app.sources.carrieres.CHEMIN", tmp_path / "donnees" / "carrieres.yaml")
    for cle in ("LBA_API_KEY", "FT_CLIENT_ID", "FT_CLIENT_SECRET", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.delenv(cle, raising=False)  # jamais tes vraies clés
    monkeypatch.setattr("app.sources.la_bonne_boite._jeton", {})
    # Sources publiques sans clé : coupées par défaut (les tests qui en parlent les appellent directement)
    for source in ("fonction_publique", "himalayas", "remotive"):
        monkeypatch.setattr(f"app.sources.{source}.configuree", lambda: False)
    # Jamais de vraie requête internet pendant les tests : lent, et dépendant du réseau
    import requests.adapters

    def reseau_interdit(self, requete, *a, **k):
        raise AssertionError(f"Un test a tenté une vraie requête internet : {requete.url}")

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", reseau_interdit)
    monkeypatch.setattr("app.sources.fonction_publique.CACHE", tmp_path / "donnees" / "fonction_publique.json.gz")
    monkeypatch.setattr("app.sources.remotive.CACHE", tmp_path / "donnees" / "remotive.json")
    from app.sources import commun

    commun.commune_exacte.cache_clear()
    commun.commune_par_code_postal.cache_clear()
    def sans_table():  # pas de liste des communes : une requête (simulée) par lieu
        return None

    sans_table.vraie, sans_table.vraie_table = commun._charger_table, commun._table
    from app import import_offres

    def sans_lieu(ville):  # offres importées : pas de géocodage réel
        return None

    sans_lieu.vraie = import_offres.situer
    monkeypatch.setattr(import_offres, "situer", sans_lieu)
    monkeypatch.setattr(commun, "_table", sans_table)
    # Jamais de vrai appel à Claude pendant les tests (ce serait lent et ça consommerait ton abonnement) :
    # le mode automatique est coupé, et un appel oublié échoue tout de suite.
    monkeypatch.setattr("app.automatique.mode_automatique", lambda: False)
    vrai_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda nom, *a, **k: None if nom == "claude" else vrai_which(nom, *a, **k))

    def interdit(*a, **k):
        raise AssertionError("Un test a tenté d'appeler la vraie IA.")

    # Jamais de vrai mail ni de vrai trousseau pendant les tests
    def smtp_interdit(*a, **k):
        raise AssertionError("Un test a tenté d'envoyer un vrai mail.")

    monkeypatch.setattr("smtplib.SMTP", smtp_interdit)
    monkeypatch.setattr("smtplib.SMTP_SSL", smtp_interdit)
    monkeypatch.setattr("imaplib.IMAP4_SSL", smtp_interdit)  # ni vraie lecture de boîte mail
    monkeypatch.setattr("app.envoi.CHEMIN_CONFIG", tmp_path / "donnees" / "envoi.yaml")
    trousseau = {}
    monkeypatch.setattr("keyring.get_password", lambda service, compte: trousseau.get((service, compte)))
    monkeypatch.setattr("keyring.set_password", lambda service, compte, mdp: trousseau.__setitem__((service, compte), mdp))
    monkeypatch.setattr("keyring.delete_password", lambda service, compte: trousseau.pop((service, compte), None))
    from app import securite

    securite.oublier_cache()  # chaque test a son propre trousseau, donc sa propre clé de chiffrement

    monkeypatch.setattr("app.redaction.lancer_claude", interdit)
    monkeypatch.setattr("app.automatique.lancer_claude", interdit)
    monkeypatch.setattr("app.adresses.lancer_claude", interdit)
    monkeypatch.setattr("app.adresses.FICHIER_MANUEL", tmp_path / "donnees" / "adresses.json")
    monkeypatch.setattr("app.imports.MARQUE", tmp_path / "donnees" / "accueil_fait")


@pytest.fixture
def profil():
    return charger_profil(Path(__file__).parent / "profil_test.yaml")


@pytest.fixture
def contenu():
    return Contenu(
        experiences=["normale", "secrete", "petit_boulot", "relationnel"],
        projets=["solo", "binome"],
        competences=["en_apprentissage", "developpement", "systemes"],
        ecarts=["Anglais courant demandé"],
        lettre="Madame, Monsieur,\n\nJe code en Python et j'utilise Git.\n\nCamille Test",
        fiche=Fiche(entreprise="Entreprise industrielle", missions=["Développer des outils internes"]),
        mail=Mail(objet="Candidature : stage full stack", corps="Madame, Monsieur,\nVeuillez trouver mon CV.\nCamille Test"),
    )


@pytest.fixture
def dossier_pret(tmp_path, profil, contenu):
    """Un dossier préparé où « Claude » a déjà écrit contenu.yaml."""
    from app.dossier import fichier, preparer_dossier

    dossier = preparer_dossier(OFFRE_FULLSTACK, "Entreprise Test", "Stage full stack", racine=tmp_path / "offres",
                               profil=profil)
    fichier(dossier, "contenu.yaml").write_text(yaml.safe_dump(contenu.model_dump(), allow_unicode=True), encoding="utf-8")
    return dossier
