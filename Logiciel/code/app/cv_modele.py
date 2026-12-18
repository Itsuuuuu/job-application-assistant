"""CV mis en forme : reproduction d'un CV modèle fait sur Canva, rendu en PDF par un navigateur Chrome/Chromium/Edge.

Règle d'or (Consigne_generation_CV.md) : le modèle ne change pas. Seuls changent
1. les couleurs (quatre variables, aux couleurs de l'entreprise visée : voir app/charte.py),
2. certains textes : titre visé, rythme, paragraphe de profil, compétences et projets choisis pour l'offre.
Règle n°1 : chaque texte vient du profil, de l'offre (entreprise, poste) ou de la recherche (disponibilité). Claude choisit
compétences et projets (mot pour mot dans le profil) ; le paragraphe de profil est fixe, assemblé par le code.
La version ATS (cv_ats.pdf) ne change pas : voir app/cv.py.
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from pypdf import PdfReader

from app.charte import palette
from app.cv import LIBELLES_COMPETENCES, MA_PART, Contenu, sans_tiret_long, typographie
from app.profil import Profil

# Les modèles de CV et de lettre (HTML + polices) : dossier à la racine du projet, modifiable (voir son LISEZ-MOI.md).
# Calculé depuis l'emplacement du code (pas depuis RACINE, que les tests redirigent vers un dossier vide).
GABARIT = Path(__file__).resolve().parent.parent.parent / "modeles_cv_lettre"
# Navigateurs capables d'imprimer en PDF sans interface (moteur Chromium), cherchés sur macOS, Windows et Linux.
NAVIGATEURS_MAC = ["Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser"]
NAVIGATEURS_WINDOWS = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
                       r"BraveSoftware\Brave-Browser\Application\brave.exe"]
NAVIGATEURS_COMMANDES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge",
                         "brave-browser", "chrome", "msedge"]

# Mises en page proposées dans l'écran Configuration (même contenu, même règle n°1 ; seul l'habillage change).
MODELES_CV = {"bandeau": "Bandeau coloré (le CV modèle d'origine)", "epure": "Épuré (fond blanc, couleur en accent)",
              "neutre": "Neutre (sobre, base de modèle : modeles_cv_lettre/cv_neutre.html)"}
FICHIERS_CV = {"neutre": "cv_neutre.html"}  # les autres : cv.html, avec la variante en classe CSS

TITRES_COMPETENCES = LIBELLES_COMPETENCES | {"developpement": "Développement / Scripting"}
PERMIS = "Permis et véhiculé"

ICONES = {  # SVG simples, colorés par le CSS (blanc sur pastille, ou couleur du bandeau)
    "telephone": '<svg viewBox="0 0 24 24"><path d="M6.6 10.8a15.1 15.1 0 006.6 6.6l2.2-2.2a1 1 0 011-.25 11.4 11.4 0 003.6.57 1 1 0 011 1V20a1 1 0 01-1 1A17 17 0 013 4a1 1 0 011-1h3.5a1 1 0 011 1c0 1.25.2 2.45.57 3.57a1 1 0 01-.25 1z"/></svg>',
    "mail": '<svg viewBox="0 0 24 24"><path d="M3.5 4h17A1.5 1.5 0 0122 5.5v.6l-10 6.3L2 6.1v-.6A1.5 1.5 0 013.5 4z"/><path d="M2 8.4l10 6.3 10-6.3v10.1a1.5 1.5 0 01-1.5 1.5h-17A1.5 1.5 0 012 18.5z"/></svg>',
    "linkedin": '<svg viewBox="0 0 24 24"><path d="M3 3h18v18H3zm4.2 7.4V17h2.1v-6.6zm1-3.3a1.2 1.2 0 100 2.4 1.2 1.2 0 000-2.4zm3.2 3.3V17h2.1v-3.4c0-.9.2-1.8 1.3-1.8s1.1 1 1.1 1.9V17H18v-3.8c0-1.9-.4-3-2.5-3-1 0-1.7.5-2 1v-.8z"/></svg>',
    "github": '<svg viewBox="0 0 24 24"><path d="M12 2a10 10 0 00-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.4-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.3 1.1 2.9.8.1-.6.3-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5a3.9 3.9 0 011-2.7 3.6 3.6 0 01.1-2.7s.8-.3 2.8 1a9.6 9.6 0 015 0c1.9-1.3 2.8-1 2.8-1 .4 1 .2 2 .1 2.7a3.9 3.9 0 011 2.7c0 3.9-2.3 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0012 2z"/></svg>',
    "voiture": '<svg viewBox="0 0 24 24"><path d="M5.5 5.5A2 2 0 017.4 4h9.2a2 2 0 011.9 1.5L20 10h.5a1.5 1.5 0 011.5 1.5V17a1 1 0 01-1 1h-1v1.5a1.5 1.5 0 01-3 0V18H7v1.5a1.5 1.5 0 01-3 0V18H3a1 1 0 01-1-1v-5.5A1.5 1.5 0 013.5 10H4zM7.5 6l-1.2 4h11.4l-1.2-4zM6 12.5a1.5 1.5 0 100 3 1.5 1.5 0 000-3zm12 0a1.5 1.5 0 100 3 1.5 1.5 0 000-3z"/></svg>',
    "lieu": '<svg viewBox="0 0 24 24"><path d="M12 2a7 7 0 00-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 00-7-7zm0 9.5A2.5 2.5 0 1112 6.5a2.5 2.5 0 010 5z"/></svg>',
    "profil": '<svg viewBox="0 0 24 24"><path d="M12 12a5 5 0 100-10 5 5 0 000 10zm0 2c-4.4 0-8 2.2-8 5v3h16v-3c0-2.8-3.6-5-8-5z"/></svg>',
    "diplome": '<svg viewBox="0 0 24 24"><path d="M12 3L1 9l11 6 9-4.9V17h2V9zM5 13.2v4L12 21l7-3.8v-4L12 17z"/></svg>',
    "mallette": '<svg viewBox="0 0 24 24"><path d="M9 3h6a2 2 0 012 2v1h3a2 2 0 012 2v11a2 2 0 01-2 2H4a2 2 0 01-2-2V8a2 2 0 012-2h3V5a2 2 0 012-2zm0 3h6V5H9zm-5 6v7h16v-7h-6v2h-4v-2z"/></svg>',
}


# --- Textes -----------------------------------------------------------------------------

def _formation(f) -> dict:
    cv = (f.model_extra or {}).get("cv")
    if cv:
        return {"gras": cv["gras"], "texte": cv["texte"]}
    return {"gras": f.ecole, "texte": f"{f.diplome} ({f.periode})"}


def _experience(e) -> dict:
    extra = e.model_extra or {}
    gras = extra.get("cv_gras") or e.titre.split(" - ")[0]
    if extra.get("cv_reste"):  # forme exacte du CV modèle, écrite dans le profil
        return {"gras": gras, "reste": " " + extra["cv_reste"]}
    reste = e.titre[len(gras):] if e.titre.startswith(gras) else " - " + e.titre
    return {"gras": gras, "reste": f"{reste} ({e.periode})"}


def _hobby(texte: str) -> dict:
    titre, _, details = texte.partition(" : ")
    return {"titre": titre, "details": [d.strip() for d in details.split(", ") if d.strip()]}


def contrats_spontanee(profil: Profil) -> list[str]:
    """Contrats proposés dans une candidature spontanée, dans l'ordre de préférence du profil (le premier d'abord)."""
    return [c for c in profil.recherche.types_contrat if c in ("alternance", "stage")] or ["alternance"]


def titre_vise(infos: dict, titre_court: str | None = None, contrats: list[str] | None = None) -> str:
    if infos.get("type") == "candidature_spontanee":
        return "Candidature spontanée en " + " ou en ".join(contrats or ["alternance"])
    contrat = infos.get("contrat", "alternance")
    poste = titre_court or infos["poste"]
    # « Stage - Développeur H/F » -> « Développeur » ; un intitulé coupé par la source ne finit pas sur « de le »
    poste = re.sub(rf"^{contrat}\b[\s:–—-]*", "", poste, flags=re.I)
    poste = re.sub(r"\s*[(\[]?\b[HF]\s?/\s?[HF]\b[)\]]?", "", poste, flags=re.I).strip(" -–—:,")
    poste = re.sub(r"(?:\s+(?:de|du|des|le|la|les|un|une|et|à|au|aux|en|sur|pour|avec|dans|par|liés|l'|d'))+$", "", poste, flags=re.I)
    poste = poste[:1].upper() + poste[1:]
    titre = f"Recherche {'CDI' if contrat == 'cdi' else contrat} - {poste}"
    if contrat == "stage" and infos.get("disponibilite"):
        titre += f" ({infos['disponibilite']})"
    return titre


def paragraphe_profil(profil: Profil, infos: dict, angle: str) -> str:
    """Ton texte s'il existe (dernier mot). Sinon, le texte fixe du CV modèle, assemblé par le code : phrase du profil
    + intérêt selon l'angle + entreprise et disponibilité. Rien d'autre : l'IA n'y ajoute aucune phrase (demande du
    2026-11-26, le texte devenait trop long)."""
    if infos.get("profil_cv"):
        return infos["profil_cv"]
    debut = (profil.formation[0].model_extra or {}).get("cv_profil") or \
        f"Étudiant à {profil.formation[0].ecole}, je prépare : {profil.formation[0].diplome}"
    # Ce qui attire le candidat, selon l'orientation de l'offre : profil -> recherche.angles[].interet
    interet = next((a.interet for a in profil.recherche.angles if a.id == angle and a.interet), "")
    phrases = [f"{debut}, avec une forte appétence pour {interet}." if interet else f"{debut}."]
    # Phrase choisie par l'utilisateur (2026-12-16) : l'intérêt pour cette expérience dans l'entreprise, plutôt que
    # « Activement à la recherche de… ». Spontanée : le contrat préféré d'abord, l'autre « à défaut ».
    chez = f" chez {infos['entreprise']}" if infos.get("entreprise") and infos["entreprise"] != "À identifier" else ""
    if infos.get("type") == "candidature_spontanee":
        interesse = f"Très intéressé par une expérience professionnelle{chez}, en {' ou à défaut en '.join(contrats_spontanee(profil))}"
    else:
        contrat = infos.get("contrat", "alternance")
        interesse = f"Très intéressé par cette expérience professionnelle en {'CDI' if contrat == 'cdi' else contrat}{chez}"
    if infos.get("disponibilite"):
        interesse += f", je suis disponible {infos['disponibilite']}"
    return " ".join(phrases + [interesse + "."])


MAX_LIGNES = 4  # compétences par catégorie et lignes de qualités : comme le CV modèle
MAX_QUALITES = 5


def lignes_competences(profil: Profil, categorie: str, choisies: list[str] | None) -> list[str]:
    """Les lignes d'une catégorie : celles choisies pour l'offre (mot pour mot dans le profil, sinon ignorées),
    sinon les premières du profil."""
    lignes = profil.competences[categorie]
    return ([c for c in dict.fromkeys(choisies or []) if c in lignes] or lignes)[:MAX_LIGNES]


def donnees_cv(profil: Profil, contenu: Contenu, infos: dict, angle: str = "",
               max_projets: int = 3, max_puces: int = 4, max_categories: int = 4, couleurs: dict | None = None) -> dict:
    """Tout ce que le gabarit affiche. Les réglages max_* servent à tenir sur une page sans réduire les polices."""
    ident = profil.identite
    prenom, _, nom = ident.nom.partition(" ")
    contact = [{"icone": "telephone", "texte": ident.telephone, "lien": ""},
               {"icone": "mail", "texte": ident.email, "lien": ""}]
    if ident.linkedin:
        contact.append({"icone": "linkedin", "texte": ident.nom.lower(), "lien": ident.linkedin})
    if ident.github:
        contact.append({"icone": "github", "texte": ident.github.rstrip("/").rsplit("/", 1)[-1].lower(),
                        "lien": ident.github})
    if ident.permis_vehicule:
        contact.append({"icone": "voiture", "texte": PERMIS, "lien": ""})
    contact.append({"icone": "lieu", "texte": ident.ville, "lien": ""})

    # La colonne de gauche ne change pas d'un CV à l'autre (CV modèle) : toutes les expériences, dans l'ordre du profil.
    categories = [c for c in contenu.competences if c in profil.competences and profil.competences[c]][:max_categories]
    projets = {p.id: p for p in profil.projets}

    liste_projets = []
    for i in contenu.projets[:max_projets]:
        p = projets[i]
        puces = ([f"{MA_PART} {p.ma_part}"] if p.travail_en_equipe and p.ma_part else []) + p.faits[1:]
        liste_projets.append({"nom": p.nom, "sous_titre": p.faits[0] if p.faits else "", "puces": puces[:max_puces]})

    contrat = infos.get("contrat", "alternance")
    return typographie({
        "prenom": prenom, "nom": nom, "titre": titre_vise(infos, contenu.titre_cv, contrats_spontanee(profil)),
        "rythme": profil.recherche.rythme_alternance if contrat == "alternance" or infos.get("type") == "candidature_spontanee" else "",
        "contact": contact,
        "formation": [_formation(f) for f in profil.formation],
        "softskills": profil.softskills[:MAX_QUALITES],  # une ligne chacune, comme le modèle
        "experiences": [_experience(e) for e in profil.experiences if e.dans_cv],
        "hobbies": [_hobby(h) for h in profil.hobbies],
        "profil": paragraphe_profil(profil, infos, angle),
        "competences": [{"titre": TITRES_COMPETENCES.get(c, c),
                         "elements": lignes_competences(profil, c, contenu.competences_choisies.get(c))} for c in categories],
        "projets": liste_projets,
        "couleurs": couleurs or palette(contenu.couleur_marque),
    })


# --- Rendu PDF ------------------------------------------------------------------------------

def trouver_navigateur() -> str | None:
    """Chrome, Chromium, Edge ou Brave, où qu'il soit installé. La variable NAVIGATEUR_PDF permet de l'imposer."""
    impose = os.environ.get("NAVIGATEUR_PDF")
    if impose and Path(impose).exists():
        return impose
    candidats = [Path(base) / f"{nom}.app" / "Contents" / "MacOS" / nom
                 for base in ("/Applications", Path.home() / "Applications") for nom in NAVIGATEURS_MAC]
    candidats += [Path(os.environ[v]) / chemin for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
                  if os.environ.get(v) for chemin in NAVIGATEURS_WINDOWS]
    for chemin in candidats:
        if chemin.exists():
            return str(chemin)
    return next((shutil.which(c) for c in NAVIGATEURS_COMMANDES if shutil.which(c)), None)


def chrome_disponible() -> bool:
    return trouver_navigateur() is not None


def _chrome() -> str:
    return trouver_navigateur() or ""


def html_cv(donnees: dict, modele: str = "bandeau") -> str:
    env = Environment(loader=FileSystemLoader(GABARIT), autoescape=select_autoescape(["html"]))
    variante = modele if modele in MODELES_CV and modele != "bandeau" else ""
    return env.get_template(FICHIERS_CV.get(modele, "cv.html")).render(
        **donnees, icones=ICONES, polices=(GABARIT / "polices").as_uri(), variante=variante)


def imprimer(html: str, chemin: Path) -> int:
    """HTML -> PDF avec Chrome sans interface. Renvoie le nombre de pages."""
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "cv.html"
        page.write_text(html, encoding="utf-8")
        resultat = subprocess.run(
            [_chrome(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp}/profil",
             "--virtual-time-budget=5000", f"--print-to-pdf={chemin}", page.as_uri()],
            capture_output=True, text=True, timeout=120,
        )
    if resultat.returncode != 0 or not Path(chemin).exists():
        raise RuntimeError(f"Chrome n'a pas pu créer le PDF : {resultat.stderr.strip()[:300]}")
    return len(PdfReader(chemin).pages)


def apercu(modele: str, chemin: Path, profil: Profil | None = None) -> None:
    """Aperçu d'un modèle de CV avec le vrai profil (ou un profil d'exemple s'il n'est pas encore rempli)."""
    if modele not in MODELES_CV:
        raise ValueError(f"Modèle inconnu : {modele}")
    if profil is None:
        from app.profil import charger_profil

        try:
            profil = charger_profil()
        except ValueError:
            profil = profil_exemple()
    contenu = Contenu(experiences=[e.id for e in profil.experiences], projets=[p.id for p in profil.projets][:3],
                      competences=[c for c in profil.competences if c != "en_apprentissage"][:4], lettre="-")
    infos = {"entreprise": "Entreprise exemple", "poste": "Poste visé",
             "contrat": (profil.recherche.types_contrat or ["alternance"])[0], "disponibilite": ""}
    angle = profil.recherche.angles[0].id if profil.recherche.angles else ""
    rendre_cv_modele(profil, contenu, infos, chemin, angle, modele)


def profil_exemple() -> Profil:
    import yaml

    from app.profil import MODELES

    donnees = yaml.safe_load((MODELES / "profil.exemple.yaml").read_text(encoding="utf-8"))
    donnees["identite"]["nom"] = "Alex Exemple"
    return Profil.model_validate(donnees)


# Pour tenir sur une page : on raccourcit le contenu, jamais les polices (consigne).
REDUCTIONS = [{}, {"max_puces": 3}, {"max_puces": 2}, {"max_puces": 2, "max_projets": 2},
              {"max_puces": 2, "max_projets": 2, "max_categories": 3}, {"max_puces": 1, "max_projets": 2, "max_categories": 3}]


def rendre_cv_modele(profil: Profil, contenu: Contenu, infos: dict, chemin: Path, angle: str = "",
                     modele: str | None = None, couleurs: dict | None = None) -> list[str]:
    """Crée cv.pdf sur une seule page, dans le modèle choisi (Réglages). Renvoie les avertissements."""
    if modele is None:
        from app.reglages import charger_reglages

        modele = charger_reglages().modele_cv
    for n, reduction in enumerate(REDUCTIONS):
        donnees = donnees_cv(profil, contenu, infos, angle, couleurs=couleurs, **reduction)
        if imprimer(html_cv(donnees, modele), chemin) == 1:
            return [f"CV raccourci pour tenir sur une page ({', '.join(f'{k}={v}' for k, v in reduction.items())})."] if n else []
    return ["Le CV dépasse une page même raccourci : à relire."]


# --- Lettre de motivation (modeles_cv_lettre/lettre.html) -----------------------------------------

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]


def donnees_lettre(texte: str, profil: Profil, infos: dict, objet: str, couleurs: dict, jour=None) -> dict:
    """En-tête, destinataire, date, objet ajoutés autour du texte de lettre.md, repris tel quel (règle n°1)."""
    from datetime import date

    from app.couverture import mentions_de, sans_mentions

    ident = profil.identite
    mentions = mentions_de(texte)  # bloc « Mentions demandées par l'offre », après la signature, en plus petit
    texte, objet = sans_tiret_long(sans_mentions(texte), ", "), sans_tiret_long(objet)
    jour = jour or date.today()
    prenom, _, nom = ident.nom.partition(" ")
    for avant, apres in (("« ", "«\u00a0"), (" »", "\u00a0»"), (" :", "\u00a0:"), (" ;", "\u00a0;"),
                         (" !", "\u00a0!"), (" ?", "\u00a0?")):  # typographie française
        texte = texte.replace(avant, apres)
    paragraphes = [p.strip() for p in texte.strip().split("\n\n") if p.strip()]
    if paragraphes and "\n" in paragraphes[-1] and paragraphes[-1].rsplit("\n", 1)[1].strip() == ident.nom:
        formule, _, _ = paragraphes[-1].rpartition("\n")  # « Cordialement,\nPrénom Nom » : la signature à part
        paragraphes[-1:] = [formule.strip(), ident.nom]
    entreprise = infos.get("entreprise") or ""
    return typographie({"prenom": prenom, "nom": nom, "coordonnees": [x for x in (ident.ville, ident.telephone, ident.email) if x],
            "entreprise": entreprise if entreprise != "À identifier" else "",
            "lieu_date": f"{ident.ville}, le {jour.day} {MOIS[jour.month - 1]} {jour.year}",
            "objet": objet, "paragraphes": paragraphes, "signature": ident.nom, "couleurs": couleurs,
            "mentions": [sans_tiret_long(m, ", ") for m in mentions]})


def rendre_lettre_modele(texte: str, profil: Profil, infos: dict, objet: str, couleurs: dict, chemin: Path) -> None:
    env = Environment(loader=FileSystemLoader(GABARIT), autoescape=select_autoescape(["html"]))
    html = env.get_template("lettre.html").render(**donnees_lettre(texte, profil, infos, objet, couleurs),
                                                  polices=(GABARIT / "polices").as_uri())
    imprimer(html, chemin)
