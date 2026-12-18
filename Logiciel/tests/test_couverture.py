"""Couverture des points de l'offre (décision de l'utilisateur du 2026-12-18), sur une offre fictive :
une techno faite (Python), une en cours (Angular), une jamais pratiquée (Kubernetes), et des mentions imposées."""

import yaml

from app.cv import Contenu, Fiche, Mail, Mention, PointOffre
from app.dossier import contrat_oublie, controler_lettre, fichier, generer_documents, preparer_dossier
from app.securite import lire_texte

OFFRE = ("Stage développeur Python (6 mois). Missions : développer des outils internes en Python, faire évoluer "
         "une interface Angular, déployer les services sur Kubernetes. Merci d'indiquer dans votre lettre votre date "
         "de début et la référence STG-42.")
CORPS = ("Étudiant à l'École Test, je candidate au stage de développeur Python chez Entreprise Test. "
         + "J'ai développé en Python les outils du Projet Solo, versionnés avec Git, pour automatiser des tâches. " * 12
         + "J'apprends Angular en ce moment, sur de petits écrans. "
         "Je n'ai pas encore utilisé Kubernetes, et je préfère le dire : je vais m'y former avant le début du stage. "
         "Je suis disponible dès janvier 2027. Je vous prie d'agréer mes salutations distinguées.")
POINTS = [
    PointOffre(point="Développer des outils en Python", mots=["Python"], nature="techno", central=True,
               statut="fait", preuve="solo"),
    PointOffre(point="Interface Angular", mots=["Angular"], nature="techno", statut="en_cours",
               preuve="en_apprentissage"),
    PointOffre(point="Déploiement sur Kubernetes", mots=["Kubernetes"], nature="techno", central=True,
               statut="pas_encore"),
]
MENTIONS = [Mention(demande="Date de début", reponse="janvier 2027"),
            Mention(demande="Référence de l'offre", reponse="STG-42")]


def _dossier(tmp_path, profil, monkeypatch, lettre=CORPS, points=POINTS, mentions=MENTIONS, a_apprendre=("Kubernetes",)):
    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    dossier = preparer_dossier(OFFRE, "Entreprise Test", "Stage développeur Python", racine=tmp_path / "offres",
                               profil=profil)
    contenu = Contenu(experiences=["normale"], projets=["solo"], competences=["developpement", "en_apprentissage"],
                      a_apprendre=list(a_apprendre), lettre=f"Madame, Monsieur,\n\n{lettre}\n\nCamille Test",
                      fiche=Fiche(entreprise="Entreprise fictive", missions=["Développer des outils internes"]),
                      mail=Mail(objet="x", corps="Madame, Monsieur,\nmon CV.\nCamille Test"),
                      couverture=points, mentions=mentions)
    fichier(dossier, "contenu.yaml").write_text(yaml.safe_dump(contenu.model_dump()), encoding="utf-8")
    return dossier, generer_documents(dossier, profil=profil, elements=["cvats", "lettre"])


def test_bilan_honnete_et_mentions_hors_compte(tmp_path, profil, monkeypatch):
    dossier, res = _dossier(tmp_path, profil, monkeypatch)
    fiche = lire_texte(fichier(dossier, "fiche.md"))
    assert "**Développer des outils en Python** : fait, point central, CV et lettre ; preuve : solo" in fiche
    assert "**Interface Angular** : en cours, CV et lettre" in fiche
    assert "**Déploiement sur Kubernetes** : pas encore, point central, assumé dans la lettre (à apprendre)" in fiche
    assert "**Référence de l'offre** : STG-42" in fiche
    lettre = lire_texte(fichier(dossier, "lettre.md"))
    assert lettre.rstrip().endswith("Mentions demandées par l'offre :\nDate de début : janvier 2027\nRéférence de l'offre : STG-42")
    avert = " ".join(res.avertissements)
    assert "Couverture" not in avert and "Point central" not in avert and "Mention" not in avert
    assert "mots dans le corps" not in avert  # les mentions ne comptent pas dans les 220 à 250 mots


def test_rien_n_est_monte_en_grade(tmp_path, profil, monkeypatch):
    points = [p.model_copy(update={"statut": "fait"}) if p.point.startswith("Interface") else p for p in POINTS]
    points.append(PointOffre(point="Terraform", mots=["Terraform"], nature="techno", statut="fait"))
    lettre = CORPS.replace("Je n'ai pas encore utilisé Kubernetes, et je préfère le dire : je vais m'y former avant le "
                           "début du stage.", "J'ai déployé des services sur Kubernetes.")
    _, res = _dossier(tmp_path, profil, monkeypatch, lettre=lettre, points=points,
                      mentions=[Mention(demande="Prétentions", reponse="[À COMPLÉTER : prétentions]")])
    avert = " ".join(res.avertissements)
    assert "« Interface Angular » est en apprentissage dans ton profil, pas « fait »" in avert
    assert "« Terraform » est donné « fait » sans preuve" in avert
    assert "« Déploiement sur Kubernetes » (pas encore fait) semble présenté comme acquis" in avert
    assert "Mention demandée par l'offre à compléter : « Prétentions »" in avert


def test_point_central_absent_signale(tmp_path, profil, monkeypatch):
    lettre = CORPS.replace("Je n'ai pas encore utilisé Kubernetes, et je préfère le dire : je vais m'y former avant le "
                           "début du stage.", "")
    dossier, res = _dossier(tmp_path, profil, monkeypatch, lettre=lettre, a_apprendre=())
    assert any("Point central de l'offre absent de la lettre : « Déploiement sur Kubernetes »" in a
               for a in res.avertissements)
    assert "ABSENT : point central non assumé" in lire_texte(fichier(dossier, "fiche.md"))


def test_contrat_de_l_offre_et_niveau(profil):
    stage = {"type": "offre", "contrat": "stage", "poste": "Stage développeur Python"}
    assert any("ne doit pas proposer un autre contrat" in a for a in contrat_oublie(
        "Je cherche en priorité une alternance, ou un stage.", profil, stage))
    assert contrat_oublie("Pendant mon stage chez X, j'ai codé en Python.", profil, stage) == []
    assert contrat_oublie("Pendant mon stage chez X, j'ai codé.", profil, stage | {"contrat": "alternance"}) == []
    assert any("candidature spontanée" in a for a in contrat_oublie("Voici ma candidature spontanée.", profil, stage))
    from app.couverture import niveau_honnete

    assert any("Bac+5" in a for a in niveau_honnete("Titulaire d'un Bac+5, je…", profil))
    assert any("obtenu" in a for a in niveau_honnete("J'ai obtenu mon BTS.", profil))
    assert niveau_honnete("Je prépare un diplôme d'expert.", profil) == []


def test_ancien_contenu_sans_couverture(tmp_path, profil, monkeypatch):
    dossier, res = _dossier(tmp_path, profil, monkeypatch, points=[], mentions=[])
    assert "Couverture de l'offre" not in lire_texte(fichier(dossier, "fiche.md"))
    assert "Mentions demandées" not in lire_texte(fichier(dossier, "lettre.md"))


def test_ecole_jamais_deplacee_dans_la_ville_de_l_offre(profil):
    from app.dossier import ecole_deformee
    from app.redaction import consigne_automatique

    profil.formation[0].ecole = "42 Testville"
    assert ecole_deformee("Étudiant à 42 Paris, je prépare un RNCP 7.", profil) == [
        "La lettre écrit « 42 Paris » : ton école est « 42 Testville »."]
    assert ecole_deformee("Étudiant à 42 Testville, admis à 42. Je code.", profil) == []
    assert "recopie-les tels quels" in consigne_automatique.__code__.co_consts.__repr__()
