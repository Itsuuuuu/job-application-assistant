"""Couleurs de l'entreprise (charte graphique) : lues sur son site, appliquées au CV et à la lettre. Faux site, aucun réseau."""

from collections import Counter

import pytest
import yaml

from app import charte
from app.dossier import changer_couleurs, couleurs, fichier
from app.securite import lire_texte


class Reponse:
    def __init__(self, texte, ok=True):
        self.text, self.ok, self.status_code = texte, ok, 200 if ok else 403


SITE = {
    "https://acme.fr/": Reponse("""<html><head><meta name="theme-color" content="#E30613">
        <link rel="stylesheet" href="/css/site.css"><link rel="manifest" href="/manifest.json"></head>
        <body><svg><path fill="#E30613"/></svg><p style="color:#333333">texte</p></body></html>"""),
    "https://acme.fr/css/site.css": Reponse(":root{--brand-secondary:#00A0E2;--gris:#F4F4F4} a{color:#00A0E2} "
                                            "body{color:#222;background:#FFFFFF} .x{border-color:rgb(0,160,226)}"),
    "https://acme.fr/manifest.json": Reponse('{"theme_color": "#E30613"}'),
}


def faux_get(url, **k):
    return SITE.get(url, Reponse("", ok=False))


def test_couleurs_lues_sur_le_site():
    assert charte.couleurs_du_site("https://acme.fr/", get=faux_get) == ("#E30613", "#00A0E2")  # gris, blanc, noir ignorés


def test_site_sans_couleur_nette():
    page = {"https://gris.fr/": Reponse("<style>body{color:#111;background:#fafafa}</style>")}
    assert charte.couleurs_du_site("https://gris.fr/", get=lambda u, **k: page[u]) == (None, None)


def test_nuances_proches_regroupees_et_secondaire_d_une_autre_teinte():
    assert charte.choisir(Counter({"#1E3A8A": 5, "#1D398A": 4, "#2A4590": 3, "#F28C28": 6, "#DC3545": 30})) == ("#1E3A8A", "#F28C28")


def test_palette_lisible():
    for primaire, secondaire in (("#FFD500", None), ("#E30613", "#00A0E2"), ("#00FF00", "#FFFF00"), ("#0B3D91", "#F28C28")):
        p = charte.palette(primaire, secondaire)
        assert charte.contraste(p["bandeau"], "#FFFFFF") >= 4.5  # nom en blanc lisible sur le bandeau
        assert charte.contraste(p["accent"], p["bandeau"]) >= 3  # accent visible sur le bandeau
    assert charte.palette(None) == charte.COULEURS_MODELE


def test_site_de_l_entreprise_pas_un_site_d_annonces():
    texte = "Postulez sur https://fr.indeed.com/job/123 ou sur https://www.acme-industrie.fr/carrieres/offre-42."
    assert charte.site_dans_le_texte(texte) == "https://www.acme-industrie.fr/"
    assert not charte.est_site_valide("https://www.welcometothejungle.com/fr/companies/acme")
    assert charte.est_site_valide("https://acme.fr")


def test_ordre_de_confiance():
    assert couleurs.__module__ == "app.dossier"
    assert charte.couleurs_du_dossier({}, None)[1]["source"] == "couleurs du modèle"
    assert charte.couleurs_du_dossier({}, "#123456")[1]["source"] == "connue de l'IA"
    toi = {"couleurs": {"primaire": "#E30613", "secondaire": None, "source": "choisies par toi"}}
    assert charte.couleurs_du_dossier(toi, "#123456")[1]["source"] == "choisies par toi"


def test_changer_les_couleurs_d_un_dossier(dossier_pret, monkeypatch):
    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    monkeypatch.setattr("app.charte.lire_couleurs", lambda url: ("#E30613", "#00A0E2") if "acme" in url else (None, None))
    choix = changer_couleurs(dossier_pret, site="acme.fr")
    assert choix == {"primaire": "#E30613", "secondaire": "#00A0E2", "source": "site https://acme.fr"}
    assert fichier(dossier_pret, "cv.pdf").exists() and fichier(dossier_pret, "lettre.pdf").exists()  # refaits
    assert changer_couleurs(dossier_pret, primaire="#112233")["source"] == "choisies par toi"
    with pytest.raises(ValueError, match="site d'annonces"):
        changer_couleurs(dossier_pret, site="https://www.indeed.fr/entreprise")
    with pytest.raises(ValueError, match="Aucune couleur"):
        changer_couleurs(dossier_pret, site="https://gris.fr")
    assert changer_couleurs(dossier_pret, reinitialiser=True)["source"] in ("couleurs du modèle", "connue de l'IA")
    infos = yaml.safe_load(lire_texte(fichier(dossier_pret, "infos.yaml")))
    assert "couleurs" not in infos


def test_site_dans_l_offre_lu_une_seule_fois(dossier_pret, monkeypatch):
    from app.dossier import generer_documents
    from app.securite import ecrire_texte

    lus = []
    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    monkeypatch.setattr("app.charte.lire_couleurs", lambda url: lus.append(url) or ("#E30613", None))
    ecrire_texte(fichier(dossier_pret, "offre.txt"), "Stage chez Acme. Plus d'infos : https://acme.fr/nous-connaitre")
    generer_documents(dossier_pret)
    generer_documents(dossier_pret)
    assert lus == ["https://acme.fr/"]
    assert couleurs(dossier_pret)[1]["source"] == "site https://acme.fr/"
