"""Offre ajoutée à la main (bouton ou glisser-déposer) : l'entreprise et le poste sont lus par le code (0 token),
seulement s'ils sont écrits dans l'offre. Rien n'est deviné : sinon « À identifier », l'IA les trouvera en rédigeant."""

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
