"""Couverture des points de l'offre dans le CV et la lettre (décision de l'utilisateur du 2026-12-18), 0 token.

La rédaction rend, dans le même appel, la grille des points de l'offre avec le statut honnête du candidat
(`Contenu.couverture` : fait, en cours, pas encore) et les mentions que l'offre impose (`Contenu.mentions`).
Ce module vérifie ensuite, par le code seul :
- qu'un point « fait » ou « en cours » s'appuie sur le profil (sinon : à traiter comme « pas encore ») ;
- qu'un point « pas encore » n'est pas présenté comme acquis dans la lettre ;
- qu'un point central est dans la lettre, couvert par une preuve ou assumé comme « à apprendre » ;
- que les mots de l'offre sont sur le CV quand le profil les a ;
- que les mentions imposées sont à la fin de la lettre, sans trou.
Le bilan va dans fiche.md (« Couverture de l'offre ») ; les problèmes dans « À relire ».
"""

import re
import unicodedata

from app.cv import CV, Contenu
from app.profil import Profil, textes_du_profil

TITRE_MENTIONS = "Mentions demandées par l'offre :"
STATUTS = {"fait": "fait", "en_cours": "en cours", "pas_encore": "pas encore"}
# Ce qui montre, dans la phrase même, qu'un point n'est pas présenté comme acquis
APPRENTISSAGE = re.compile(r"pas encore|jamais (?:encore )?(?:utilis|pratiqu|administr)|m'y former|me former|"
                           r"je d[ée]couvrir|j'apprends|apprendre|en cours d'apprentissage|je commence|"
                           r"monter en comp[ée]tence|je vais", re.I)


def _norm(texte: str) -> str:
    """Minuscules, sans accents ; garde « + », « # » et le point d'un nom (C++, C#, .NET), pas celui d'une phrase."""
    ascii_ = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    ascii_ = re.sub(r"\.(?![a-z0-9])", " ", re.sub(r"[^a-z0-9+#.]+", " ", ascii_))
    return " ".join(ascii_.split())


def _present(mot: str, texte_norm: str) -> bool:
    mot = _norm(mot)
    return bool(mot) and re.search(rf"(?<![a-z0-9+#.]){re.escape(mot)}(?![a-z0-9+#])", texte_norm) is not None


def bloc_mentions(contenu: Contenu) -> str:
    """Le bloc écrit à la fin de lettre.md (après la signature), hors du compte de mots de la lettre."""
    if not contenu.mentions:
        return ""
    return "\n\n" + TITRE_MENTIONS + "\n" + "\n".join(f"{m.demande} : {m.reponse}" for m in contenu.mentions)


def sans_mentions(lettre: str) -> str:
    """La lettre sans son bloc de mentions (les contrôles de style et de longueur ne portent que sur le corps)."""
    return lettre.split(TITRE_MENTIONS, 1)[0].rstrip()


def mentions_de(lettre: str) -> list[str]:
    """Les lignes du bloc de mentions, pour le PDF."""
    _, trouve, bloc = lettre.partition(TITRE_MENTIONS)
    return [l.strip() for l in bloc.splitlines() if l.strip()] if trouve else []


def texte_du_cv(cv: CV, extra: str = "") -> str:
    """Tout le texte du CV ATS (le plus complet), plus `extra` (titre du CV mis en forme), pour chercher les mots."""
    return "\n".join([extra, *cv.fragments()])


def _preuve_connue(preuve: str, profil: Profil, profil_norm: str) -> bool:
    if not preuve.strip():
        return False
    ids = {e.id for e in profil.experiences} | {p.id for p in profil.projets} | set(profil.competences)
    return preuve.strip() in ids or _norm(preuve) in profil_norm


def _phrases_avec(mot: str, lettre: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?])\s+|\n+", lettre) if _present(mot, _norm(p))]


def bilan(contenu: Contenu, profil: Profil, texte_cv: str, lettre: str) -> tuple[list[str], list[str]]:
    """(lignes du bilan pour fiche.md, avertissements). Rien n'est corrigé : tu gardes le dernier mot."""
    lignes, avert = [], []
    profil_norm = _norm(" ".join(textes_du_profil(profil)))
    apprentissage = _norm(" ".join(profil.competences.get("en_apprentissage", [])))
    corps = sans_mentions(lettre)
    cv_norm, lettre_norm = _norm(texte_cv), _norm(corps)
    a_apprendre = _norm(" ".join(contenu.a_apprendre))
    for p in contenu.couverture:
        mots = [m for m in p.mots if m.strip()] or [p.point]
        dans_cv = any(_present(m, cv_norm) for m in mots)
        dans_lettre = any(_present(m, lettre_norm) for m in mots) or (p.statut == "pas_encore" and _present(p.point, a_apprendre))
        dans_profil = any(_present(m, profil_norm) for m in mots)
        statut = p.statut
        if statut in ("fait", "en_cours") and not dans_profil and not _preuve_connue(p.preuve, profil, profil_norm):
            avert.append(f"Couverture : « {p.point} » est donné « {STATUTS[statut]} » sans preuve dans ton profil. "
                         "Vérifie : sans preuve, c'est « pas encore ».")
        if statut == "fait" and any(_present(m, apprentissage) for m in mots):
            avert.append(f"Couverture : « {p.point} » est en apprentissage dans ton profil, pas « fait ».")
        if statut == "pas_encore":
            if dans_profil:
                avert.append(f"Couverture : « {p.point} » est noté « pas encore » mais ton profil le cite : vérifie son statut.")
            acquis = [ph for m in mots for ph in _phrases_avec(m, corps) if not APPRENTISSAGE.search(ph)]
            if acquis:
                avert.append(f"Couverture : « {p.point} » (pas encore fait) semble présenté comme acquis dans la lettre "
                             f"(« {' '.join(acquis[0].split()[:10])}… »).")
        # Où le point apparaît
        if statut == "pas_encore":
            ou = "assumé dans la lettre (à apprendre)" if dans_lettre else (
                "non mentionné (point secondaire)" if not p.central else "ABSENT : point central non assumé")
        else:
            ou = " et ".join(x for x, ok in (("CV", dans_cv), ("lettre", dans_lettre)) if ok) or "ABSENT du CV et de la lettre"
        if p.central and not dans_lettre:
            avert.append(f"Point central de l'offre absent de la lettre : « {p.point} » ({STATUTS[statut]}"
                         + (f", preuve : {p.preuve}" if p.preuve and statut != "pas_encore" else "") + ")."
                         + (" Assume-le en une phrase et dis comment tu vas l'apprendre." if statut == "pas_encore" else ""))
        if p.nature == "techno" and statut != "pas_encore" and dans_profil and not dans_cv:
            avert.append(f"Couverture : « {p.point} » est dans ton profil mais pas sur ce CV (mot cherché par les ATS).")
        lignes.append(f"**{p.point}** : {STATUTS[statut]}{', point central' if p.central else ''}, {ou}"
                      + (f" ; preuve : {p.preuve}" if p.preuve and statut != "pas_encore" else ""))
    if contenu.mentions:
        if TITRE_MENTIONS not in lettre:
            avert.append("L'offre impose des mentions, mais elles ne sont plus à la fin de la lettre : remets-les.")
        for m in contenu.mentions:
            if "[" in m.reponse or "A_COMPLETER" in m.reponse or not m.reponse.strip():
                avert.append(f"Mention demandée par l'offre à compléter : « {m.demande} ».")
    avert += niveau_honnete(lettre, profil)
    return lignes, avert


def niveau_honnete(lettre: str, profil: Profil) -> list[str]:
    """Niveau d'études : jamais un « Bac+N » que le profil n'écrit pas, jamais un diplôme dit « obtenu » si le profil
    ne le dit pas (consigne, règle 28)."""
    avert = []
    profil_bas = " ".join(textes_du_profil(profil)).lower()
    for niveau in sorted({re.sub(r"\s", "", n).lower() for n in re.findall(r"bac\s*\+\s*\d", lettre, re.I)}):
        if niveau not in re.sub(r"\s", "", profil_bas):
            avert.append(f"La lettre écrit « {niveau.capitalize()} », que ton profil ne donne pas : dis plutôt le diplôme "
                         "que tu prépares, ou complète le profil.")
    if re.search(r"\b(?:obtenu|diplômée?|titulaire)\b", lettre, re.I) and not re.search(r"\b(?:obtenu|diplômée?|titulaire)\b", profil_bas):
        avert.append("La lettre dit qu'un diplôme est obtenu, ce que ton profil ne dit pas : écris « suivi », "
                     "ou complète le profil.")
    return avert
