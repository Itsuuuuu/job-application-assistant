"""Couleurs de l'entreprise (charte graphique) : lues sur son site, appliquées au CV et à la lettre. Faux site, aucun réseau."""

import json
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


def test_bouton_couleurs_du_site_avec_le_champ_vide(dossier_pret, monkeypatch):
    from app.securite import ecrire_texte

    monkeypatch.setattr("app.cv_modele.chrome_disponible", lambda: False)
    monkeypatch.setattr("app.charte.lire_couleurs", lambda url: ("#E30613", None) if "acme" in url else (None, None))
    ecrire_texte(fichier(dossier_pret, "offre.txt"), "Stage. Postuler : https://taleez.com/apply/stage")
    with pytest.raises(ValueError, match="colle l'adresse"):  # avant : « Couleur invalide : format #RRGGBB »
        changer_couleurs(dossier_pret, depuis_site=True)
    fiche = {"prepare_le": "2026-11-25", "officielles": None, "fiche": {"site_officiel": "https://acme.fr"}}
    ecrire_texte(fichier(dossier_pret, "entretien.json"), json.dumps(fiche))
    assert changer_couleurs(dossier_pret, depuis_site=True)["source"] == "site https://acme.fr"
    ecrire_texte(fichier(dossier_pret, "entretien.json"), "illisible")  # ne bloque pas : site déjà retenu
    assert changer_couleurs(dossier_pret, depuis_site=True)["source"] == "site https://acme.fr"


def test_outil_de_recrutement_pas_le_site_de_l_entreprise():
    assert charte.site_dans_le_texte("Lien : https://taleez.com/apply/admin-sys") is None
    assert charte.est_site_valide("https://www.jpee.fr") and not charte.est_site_valide("https://taleez.com")


# --- Logo officiel (Wikidata) : faux serveur, aucun réseau ----------------------------------------------------------

class Wikidata:
    """Faux Wikidata + Commons. `entites` : {id: (nom, site, logo, siren)}, `logos` : {fichier: svg}."""
    def __init__(self, entites, logos):
        self.entites, self.logos, self.demandes = entites, logos, []

    def __call__(self, url, params=None, **k):
        self.demandes.append((url, params))
        r = Reponse("")
        if url == charte.WIKIDATA:
            val = lambda v: [{"mainsnak": {"datavalue": {"value": v}}}] if v else []
            r.json = lambda: ({"search": [{"id": i} for i in self.entites]} if params["action"] == "wbsearchentities" else
                              {"entities": {i: {"labels": {"fr": {"value": n}}, "aliases": {}, "claims": {
                                  "P856": val(s), "P154": val(lo), "P1616": val(si)}}
                                  for i, (n, s, lo, si) in self.entites.items()}})
        else:
            r.text = self.logos.get(url.rsplit("/", 1)[-1], "")
        return r


vraie_lecture_logo = charte.couleurs_du_logo  # avant le blocage du conftest


def test_couleurs_du_logo_officiel():
    w = Wikidata({"Q1": ("Safran", None, None, None),  # la plante : ni site ni SIREN
                  "Q2": ("Safran", "https://www.safran-group.com", "Safran 2016 logo.svg", "562082909")},
                 {"Safran_2016_logo.svg": '<svg><path fill="#0056A5"/><path fill="#FFFFFF"/><path fill="#E2001A"/><path fill="#0056A5"/></svg>'})
    assert vraie_lecture_logo("SAFRAN SA", get=w) == ("#0056A5", "#E2001A")
    assert all("Safran" in str(p.get("search", "Safran")) or "SAFRAN" in str(p) for _, p in w.demandes if p)  # que le nom


def test_logo_noir_reste_gris_sans_teinte_inventee():
    w = Wikidata({"Q312": ("Apple", "https://apple.com", "Apple.svg", None)}, {"Apple.svg": '<svg><path d="M0 0"/></svg>'})
    primaire, secondaire = vraie_lecture_logo("Apple", get=w)
    assert (primaire, secondaire) == (charte.MARQUE_NOIRE, None)
    r, v, b = (int(charte.palette(primaire)["accent"][i:i + 2], 16) for i in (1, 3, 5))
    assert max(r, v, b) - min(r, v, b) < 20  # un gris, pas du rouge


def test_logo_refuse_dans_le_doute():
    svg = {"L.svg": '<svg><path fill="#0056A5"/></svg>', "N.svg": '<svg><path fill="red"/></svg>'}
    assert vraie_lecture_logo("Acme", get=Wikidata({"Q1": ("Acme Records", "https://a.com", "L.svg", None)}, svg)) == (None, None)
    assert vraie_lecture_logo("Acme", siren="111111111",
                              get=Wikidata({"Q1": ("Acme", "https://a.com", "L.svg", "222222222")}, svg)) == (None, None)
    assert vraie_lecture_logo("Acme", get=Wikidata({"Q1": ("Acme", "https://a.com", "N.svg", None)}, svg)) == (None, None)
    assert vraie_lecture_logo("Acme", get=Wikidata({}, {})) == (None, None)


def test_couleur_de_marque_reconnaissable():
    assert charte.palette("#451DC7")["bandeau"] == "#451DC7"  # le vrai violet de Wavestone, plus assombri en marine
    assert charte.palette("#E30613")["bandeau"] == "#E30613"
    jaune = charte.palette("#FFD500")  # trop pâle pour un bandeau : anthracite, accent jaune
    assert jaune["bandeau"] == charte.COULEURS_MODELE["bandeau"] and charte.contraste(jaune["accent"], jaune["bandeau"]) >= 3


def test_logo_puis_ia_puis_site(dossier_pret, monkeypatch):
    from app import dossier as d
    from app.cv import Contenu

    monkeypatch.setattr("app.charte.lire_couleurs", lambda url: ("#B24EE1", None))
    contenu = Contenu.model_validate(yaml.safe_load(d.lire_contenu(dossier_pret)))
    essai = lambda c, **i: (lambda infos: (d._chercher_couleurs(infos, c, ""), infos)[1])({"entreprise": "Acme"} | i)
    assert essai(contenu, site="https://acme.fr")["couleurs"]["source"] == "site https://acme.fr"
    ia = essai(contenu.model_copy(update={"couleur_marque": "#E30613"}), site="https://acme.fr")
    assert "couleurs" not in ia and charte.couleurs_du_dossier(ia, "#E30613")[1]["source"] == "connue de l'IA"
    monkeypatch.setattr("app.charte.couleurs_du_logo", lambda nom, siren="": ("#0056A5", None))
    assert essai(contenu, site="https://acme.fr")["couleurs"] == {"primaire": "#0056A5", "secondaire": None, "source": d.LOGO}
    assert "couleurs" not in essai(contenu, entreprise=d.A_IDENTIFIER)  # entreprise inconnue : aucune recherche


def test_wikidata_redemande_une_seule_fois(monkeypatch):
    monkeypatch.setattr(charte.time, "sleep", lambda s: None)
    reponses = [(429, {}), (200, {"search": [{"id": "Q1"}]}), (200, {}), (200, {})]

    def get(url, **k):
        code, donnees = reponses.pop(0)
        r = Reponse(""); r.status_code, r.headers, r.json = code, {"Retry-After": "3"}, lambda: donnees
        return r

    assert charte._wikidata(get, action="wbsearchentities") == {"search": [{"id": "Q1"}]}
    assert charte._wikidata(get, action="wbsearchentities") == {} and not reponses
