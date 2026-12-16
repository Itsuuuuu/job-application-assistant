"""Pseudonymisation : l'IA ne voit jamais qui tu es (RGPD, minimisation).

Avant chaque envoi à l'IA, ton nom, ta ville, ton téléphone, ton mail et tes liens (GitHub, LinkedIn) sont remplacés
par des repères ([CANDIDAT], [VILLE]…), de même que toute adresse mail ou tout numéro de téléphone du texte.
La réponse est remise en clair ici, sur ton ordinateur. Le remplacement ne dépend que du texte et du profil :
le refaire plus tard (copier-coller) redonne exactement les mêmes repères.
"""

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TELEPHONE = re.compile(r"(?<![\d])(?:\+33\s?|0)[1-9](?:[\s.-]?\d{2}){4}(?![\d])")


def _identite(profil=None) -> list[tuple[str, str]]:
    """(valeur, repère) tirés du profil, la plus longue d'abord. Vide tant que le profil n'est pas rempli."""
    if profil is None:
        from app.profil import charger_profil

        try:
            profil = charger_profil()
        except (ValueError, OSError):
            return []
    ident = profil.identite
    if not ident.nom or ident.nom == "Prénom Nom":
        return []
    paires = [(ident.nom, "[CANDIDAT]")]
    mots = [m for m in ident.nom.split() if len(m) >= 3]
    if mots:
        paires.append((mots[0], "[CANDIDAT_PRENOM]"))
    if len(mots) > 1:
        paires += [(m, f"[CANDIDAT_NOM_{i}]" if i else "[CANDIDAT_NOM]") for i, m in enumerate(mots[1:])]
    paires += [(v, r) for v, r in ((ident.ville, "[VILLE]"), (ident.email, "[EMAIL]"), (ident.telephone, "[TELEPHONE]"),
                                   (ident.github, "[GITHUB]"), (ident.linkedin, "[LINKEDIN]")) if v and len(v) >= 3]
    return sorted(paires, key=lambda p: -len(p[0]))


def masquer(texte: str, profil=None) -> tuple[str, dict[str, str]]:
    """(texte masqué, table repère -> valeur) pour remettre la réponse en clair avec `demasquer`.
    Chaque forme rencontrée a son repère (« Dupont » et « DUPONT » ne se mélangent pas au retour)."""
    table: dict[str, str] = {}
    motifs = [(re.compile(rf"(?<!\w){re.escape(valeur)}(?!\w)", re.I), repere) for valeur, repere in _identite(profil)]
    motifs += [(EMAIL, "[EMAIL_1]"), (TELEPHONE, "[TELEPHONE_1]")]
    for motif, base in motifs:
        formes: dict[str, str] = {}

        def remplacer(m, base=base, formes=formes):
            forme = m.group(0)
            if forme not in formes:
                n = len(formes) + 1
                formes[forme] = base if n == 1 else re.sub(r"(_\d+)?\]$", f"_{n}]" if base.endswith("_1]") else f"#{n}]", base)
                table[formes[forme]] = forme
            return formes[forme]

        texte = motif.sub(remplacer, texte)
    return texte, table


def demasquer(texte: str, table: dict[str, str]) -> str:
    for repere in sorted(table, key=len, reverse=True):
        texte = texte.replace(repere, table[repere])
    return texte
