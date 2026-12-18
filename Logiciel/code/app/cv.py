"""Construction et rendu PDF du CV.

Règle n°1 : Claude ne rédige pas le CV. Il choisit des identifiants dans
contenu.yaml, et ce module recopie les textes correspondants depuis le profil.
Un identifiant inconnu est refusé : un CV ne peut rien contenir d'inventé.
"""

import re
from dataclasses import dataclass, field, fields, is_dataclass, replace
from pathlib import Path
from typing import Literal
from xml.sax.saxutils import escape

from pydantic import BaseModel, ConfigDict, Field, field_validator
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    FrameBreak,
    KeepTogether,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    SimpleDocTemplate,
)

from app.profil import Profil

# Seuls textes du CV qui ne viennent pas du profil : des intitulés fixes.
FORMATION, EXPERIENCES, PROJETS = "Formation", "Expériences", "Projets"
COMPETENCES, LANGUES, QUALITES, INTERETS = "Compétences", "Langues", "Qualités", "Centres d'intérêt"
LIBELLES_COMPETENCES = {
    "systemes": "Systèmes",
    "reseaux": "Réseaux",
    "securite": "Sécurité",
    "developpement": "Développement",
    "ia": "IA",
    "web_contenu": "Web et contenu",
    "en_apprentissage": "En cours d'apprentissage",
}
MA_PART = "Ma part :"
PERMIS = "Permis et véhicule"
LIBELLES_FIXES = {
    FORMATION, EXPERIENCES, PROJETS, COMPETENCES, LANGUES, QUALITES, INTERETS, MA_PART, PERMIS,
    *LIBELLES_COMPETENCES.values(),
}


class Fiche(BaseModel):
    """Ce que dit l'offre, résumé par Claude à partir de offre.txt seulement."""

    model_config = ConfigDict(extra="forbid")
    entreprise: str
    missions: list[str]
    # Offre ajoutée à la main (lien ou fichier) : le code ne connaît pas encore l'entreprise ni le poste.
    nom_entreprise: str | None = None
    poste: str | None = None


def sans_tiret_long(texte: str, incise: str = " - ") -> str:
    """Signes du clavier dans tout document envoyé : aucun tiret long (— –), qui trahit une IA, et l'apostrophe simple (').
    Entre deux espaces, un tiret long devient `incise` (virgule dans une phrase, tiret court ailleurs) ; collé
    (2022–2024), un tiret court."""
    texte = re.sub(r"[‘’ʼ]", "'", texte)
    return re.sub(r"[–—]", "-", re.sub(r"[ \u00a0\u202f]+[–—][ \u00a0\u202f]+", incise, texte))


def typographie(valeur):
    """La règle de `sans_tiret_long` appliquée à un texte, une liste, un dictionnaire ou un CV entier."""
    if isinstance(valeur, str):
        return sans_tiret_long(valeur)
    if isinstance(valeur, (list, tuple)):
        return type(valeur)(typographie(v) for v in valeur)
    if isinstance(valeur, dict):
        return {k: typographie(v) for k, v in valeur.items()}
    if is_dataclass(valeur):
        return replace(valeur, **{f.name: typographie(getattr(valeur, f.name)) for f in fields(valeur)})
    return valeur


class Mail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objet: str
    corps: str

    _objet = field_validator("objet")(lambda v: sans_tiret_long(v))
    _corps = field_validator("corps")(lambda v: sans_tiret_long(v, ", "))


class PointOffre(BaseModel):
    """Un point de l'offre (techno, mission, compétence, enjeu, contrainte) et le statut honnête du candidat, d'après
    ses extraits seulement (consigne, règle 26). Le code vérifie ensuite où il apparaît (app/couverture.py)."""

    model_config = ConfigDict(extra="forbid")
    point: str = Field(max_length=160)  # tel que l'offre le dit, en peu de mots
    mots: list[str] = Field(default=[], max_length=4)  # mots exacts de l'offre qu'un recruteur ou un ATS chercherait
    nature: Literal["techno", "mission", "competence", "contexte", "contrainte"] = "competence"
    central: bool = False  # cœur du poste : il doit être dans la lettre, couvert ou assumé
    statut: Literal["fait", "en_cours", "pas_encore"]
    preuve: str = ""  # identifiant d'expérience ou de projet des extraits, ou ligne de compétence recopiée


class Mention(BaseModel):
    """Mention que l'offre impose dans le CV ou la lettre (date de début, durée, école…) et sa réponse, tirée des
    extraits ; `[À COMPLÉTER : …]` si les extraits ne la donnent pas. Le code l'écrit à la fin de la lettre."""

    model_config = ConfigDict(extra="forbid")
    demande: str = Field(max_length=160)
    reponse: str = Field(max_length=240)
    _reponse = field_validator("reponse")(lambda v: sans_tiret_long(v, ", "))


class Contenu(BaseModel):
    """Ce que Claude écrit dans contenu.yaml (Mode A). Tout champ en trop est refusé."""

    model_config = ConfigDict(extra="forbid")
    experiences: list[str]
    projets: list[str]
    competences: list[str]
    ecarts: list[str] = []
    # Exigences importantes de l'offre absentes du profil : la lettre dit que tu vas t'y former (consigne, règle 8)
    a_apprendre: list[str] = Field(default=[], max_length=2)
    lettre: str
    fiche: Fiche | None = None  # None : contenu.yaml d'avant l'étape 3
    mail: Mail | None = None
    # Couleur principale de la marque de l'entreprise (#RRGGBB), seulement si Claude la connaît avec certitude.
    couleur_marque: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    site_entreprise: str | None = Field(default=None, pattern=r"^https?://\S+$")  # le code y lit les vraies couleurs
    # CV adapté à l'entreprise (facultatifs ; le code écarte ce qui ne vient pas du profil ou de l'offre)
    titre_cv: str | None = Field(default=None, max_length=80)  # intitulé court du poste, avec les mots de l'offre
    profil_cv: str | None = None  # ancien champ, ignoré : le texte du profil est fixe (cv_modele.paragraphe_profil)
    _lettre = field_validator("lettre")(lambda v: sans_tiret_long(v, ", "))
    _titre = field_validator("titre_cv")(lambda v: sans_tiret_long(v) if v else v)
    competences_choisies: dict[str, list[str]] = {}  # par catégorie, les lignes du profil les plus utiles, mot pour mot
    # Décision de l'utilisateur du 2026-12-18 : chaque point de l'offre est dit en clair (fait, en cours, pas encore)
    couverture: list[PointOffre] = Field(default=[], max_length=20)
    mentions: list[Mention] = Field(default=[], max_length=8)


@dataclass
class Bloc:
    """Un élément du CV. Chaque fragment est un texte du profil ou un libellé fixe."""

    entete: tuple[str, ...] = ()
    lignes: list[tuple[str, ...]] = field(default_factory=list)
    puces: list[str] = field(default_factory=list)
    sep: str = " | "
    sep_lignes: str = " "

    def fragments(self):
        yield from self.entete
        for ligne in self.lignes:
            yield from ligne
        yield from self.puces


@dataclass
class CV:
    entete: Bloc
    sections: dict[str, list[Bloc]]
    avertissements: list[str]

    def fragments(self):
        yield from self.entete.fragments()
        for titre, blocs in self.sections.items():
            yield titre
            for bloc in blocs:
                yield from bloc.fragments()


def construire_cv(profil: Profil, contenu: Contenu, poste: str) -> CV:
    experiences = {e.id: e for e in profil.experiences}
    projets = {p.id: p for p in profil.projets}
    inconnus = (
        [i for i in contenu.experiences if i not in experiences]
        + [i for i in contenu.projets if i not in projets]
        + [c for c in contenu.competences if c not in profil.competences]
    )
    if inconnus:
        raise ValueError(f"contenu.yaml cite des éléments absents du profil : {', '.join(inconnus)}")

    avertissements = []
    ident = profil.identite
    contact = tuple(x for x in (ident.ville, ident.telephone, ident.email, ident.github, ident.linkedin) if x)
    lignes_entete = [(poste,), contact] + ([(PERMIS,)] if ident.permis_vehicule else [])
    entete = Bloc(entete=(ident.nom,), lignes=lignes_entete, sep_lignes=" | ")

    formation = [
        Bloc(entete=(f.diplome, f.periode), lignes=[(f.ecole,)] + ([(f.specialite,)] if f.specialite else []))
        for f in profil.formation
    ]

    blocs_exp = []
    for i in contenu.experiences:
        e = experiences[i]
        if not e.dans_cv:
            avertissements.append(f"« {e.titre} » n'est pas dans le CV : période non renseignée.")
            continue
        blocs_exp.append(Bloc(entete=(e.titre, e.periode), puces=e.missions_cv))

    blocs_proj = []
    for i in contenu.projets:
        p = projets[i]
        lignes = [(p.lien,)] if p.lien else []
        if p.travail_en_equipe:
            if not p.ma_part:
                avertissements.append(f"« {p.nom} » est un projet d'équipe sans « ma_part » : il est retiré du CV.")
                continue
            lignes.append((MA_PART, p.ma_part))
        blocs_proj.append(Bloc(entete=(p.nom,), lignes=lignes, puces=p.faits))

    # « En cours d'apprentissage » toujours en dernier, jamais mélangé aux compétences maîtrisées.
    categories = [c for c in contenu.competences if c != "en_apprentissage"]
    if "en_apprentissage" in contenu.competences:
        categories.append("en_apprentissage")
    competences = [
        Bloc(entete=(LIBELLES_COMPETENCES.get(c, c),), lignes=[tuple(profil.competences[c])], sep_lignes=", ")
        for c in categories
        if profil.competences[c]
    ]

    sections = {
        FORMATION: formation,
        EXPERIENCES: blocs_exp,
        PROJETS: blocs_proj,
        COMPETENCES: competences,
        LANGUES: [Bloc(entete=(l.langue, l.niveau), sep=" : ") for l in profil.langues],
        QUALITES: [Bloc(lignes=[tuple(profil.softskills)], sep_lignes=", ")] if profil.softskills else [],
        INTERETS: [Bloc(puces=profil.hobbies)] if profil.hobbies else [],
    }
    return CV(entete=entete, sections=sections, avertissements=avertissements)


# --- Rendu PDF (reportlab) ---------------------------------------------------

ACCENT = colors.HexColor("#1F4E79")
GRIS = colors.HexColor("#555555")
FOND_COLONNE = colors.HexColor("#EEF3F8")
LARGEUR, HAUTEUR = A4
MARGE = 14 * mm


def _styles(couleur):
    return {
        "nom": ParagraphStyle("nom", fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=couleur),
        "poste": ParagraphStyle("poste", fontName="Helvetica", fontSize=12, leading=15, textColor=couleur),
        "contact": ParagraphStyle("contact", fontName="Helvetica", fontSize=8.5, leading=11, textColor=GRIS),
        "section": ParagraphStyle(
            "section", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=couleur, spaceBefore=8, spaceAfter=3,
            keepWithNext=1,  # jamais un titre de section seul en bas de page
        ),
        "entete": ParagraphStyle("entete", fontName="Helvetica-Bold", fontSize=9.5, leading=12, spaceBefore=3),
        "ligne": ParagraphStyle("ligne", fontName="Helvetica", fontSize=8.5, leading=11),
        "puce": ParagraphStyle("puce", fontName="Helvetica", fontSize=8.5, leading=11, leftIndent=9, bulletIndent=1),
    }


def _bloc(bloc: Bloc, st) -> KeepTogether:
    elements = []
    if bloc.entete:
        elements.append(Paragraph(escape(bloc.sep.join(bloc.entete)), st["entete"]))
    for ligne in bloc.lignes:
        elements.append(Paragraph(escape(bloc.sep_lignes.join(ligne)), st["ligne"]))
    for puce in bloc.puces:
        elements.append(Paragraph(escape(puce), st["puce"], bulletText="•"))
    return KeepTogether(elements)


def _entete(cv: CV, st) -> list:
    poste, *autres = cv.entete.lignes
    return [
        Paragraph(escape(cv.entete.entete[0]), st["nom"]),
        Paragraph(escape(poste[0]), st["poste"]),
        *[Paragraph(escape(" | ".join(l)), st["contact"]) for l in autres],
    ]


def _sections(cv: CV, titres, st) -> list:
    elements = []
    for titre in titres:
        if cv.sections[titre]:
            elements.append(Paragraph(escape(titre), st["section"]))
            elements.extend(_bloc(b, st) for b in cv.sections[titre])
    return elements


def rendre_cv_humain(cv: CV, chemin: Path) -> None:
    """Deux colonnes : compétences à gauche, parcours à droite."""
    cv = typographie(cv)
    st = _styles(ACCENT)
    haut_entete = 30 * mm
    largeur_gauche = 58 * mm
    haut_colonnes = HAUTEUR - 2 * MARGE - haut_entete - 4 * mm
    x_droite = MARGE + largeur_gauche + 6 * mm

    def decor(canvas, _doc):
        canvas.saveState()
        canvas.setFillColor(FOND_COLONNE)
        canvas.rect(MARGE - 3 * mm, MARGE - 3 * mm, largeur_gauche + 6 * mm, haut_colonnes + 6 * mm, stroke=0, fill=1)
        canvas.setStrokeColor(ACCENT)
        canvas.setLineWidth(1.2)
        y = HAUTEUR - MARGE - haut_entete
        canvas.line(MARGE, y, LARGEUR - MARGE, y)
        canvas.restoreState()

    premiere = PageTemplate(
        id="premiere",
        frames=[
            Frame(MARGE, HAUTEUR - MARGE - haut_entete, LARGEUR - 2 * MARGE, haut_entete, id="entete"),
            Frame(MARGE, MARGE, largeur_gauche, haut_colonnes, id="gauche"),
            Frame(x_droite, MARGE, LARGEUR - MARGE - x_droite, haut_colonnes, id="droite"),
        ],
        onPage=decor,
    )
    suite = PageTemplate(id="suite", frames=[Frame(MARGE, MARGE, LARGEUR - 2 * MARGE, HAUTEUR - 2 * MARGE)])
    doc = BaseDocTemplate(str(chemin), pagesize=A4, title="CV", author=cv.entete.entete[0])
    doc.addPageTemplates([premiere, suite])

    histoire = [NextPageTemplate("suite"), *_entete(cv, st), FrameBreak()]
    histoire += _sections(cv, [COMPETENCES, LANGUES, QUALITES, INTERETS], st)
    histoire += [FrameBreak(), *_sections(cv, [FORMATION, EXPERIENCES, PROJETS], st)]
    doc.build(histoire)


def rendre_lettre(texte: str, profil: Profil, chemin: Path) -> None:
    """La lettre en PDF pour la joindre au mail. Refaite à chaque génération depuis lettre.md."""
    texte = typographie(sans_tiret_long(texte, ", "))
    st = _styles(ACCENT)
    corps = ParagraphStyle("corps", parent=st["ligne"], fontSize=10.5, leading=14.5, spaceAfter=7)
    ident = profil.identite
    doc = SimpleDocTemplate(
        str(chemin), pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
        title="Lettre de motivation", author=ident.nom,
    )
    entete = [Paragraph(escape(ident.nom), st["entete"])]
    entete += [Paragraph(escape(x), st["contact"]) for x in (ident.ville, ident.telephone, ident.email) if x]
    # Espaces insécables de la typographie française : jamais « » ou : seul en début de ligne.
    for avant, apres in (("« ", "«\u00a0"), (" »", "\u00a0»"), (" :", "\u00a0:"), (" ;", "\u00a0;"),
                         (" !", "\u00a0!"), (" ?", "\u00a0?")):
        texte = texte.replace(avant, apres)
    paragraphes = [p.strip() for p in texte.split("\n\n") if p.strip()]
    entete.append(Paragraph("", ParagraphStyle("espace", spaceAfter=10 * mm)))
    doc.build(entete + [Paragraph(escape(p).replace("\n", "<br/>"), corps) for p in paragraphes])


def rendre_cv_ats(cv: CV, chemin: Path) -> None:
    """Version pour les logiciels de tri : une colonne, noir, sans image ni tableau, intitulés standards."""
    cv = typographie(cv)
    st = _styles(colors.black)
    doc = SimpleDocTemplate(
        str(chemin), pagesize=A4, leftMargin=MARGE, rightMargin=MARGE, topMargin=MARGE, bottomMargin=MARGE,
        title="CV", author=cv.entete.entete[0],
    )
    doc.build(_entete(cv, st) + _sections(cv, [FORMATION, EXPERIENCES, PROJETS, COMPETENCES, LANGUES], st))
