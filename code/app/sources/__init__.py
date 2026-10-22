"""Sources d'offres : uniquement des API officielles (CLAUDE.md, règle n°4).

Chaque source est un module qui expose :
- NOM, LIBELLE, DESCRIPTION, CONTRATS (contrats couverts), CLES ({nom de la clé dans le trousseau: libellé}), INSCRIPTION (lien) ;
- ESSENTIELLE : si elle n'est pas configurée, la recherche le signale (sinon elle est simplement ignorée) ;
- configuree() -> bool, tester(cles) -> (ok, message) si elle a des clés ;
- chercher(parametres, lat, lon) -> (list[Offre], list[Entreprise]) ;
- facultatif : offre_ouverte(id) (niveau 2), AVERTISSEMENTS (erreurs partielles de la dernière recherche),
  SITE (lien de la source, affiché « via … » sur chaque offre : obligatoire pour Adzuna, Himalayas et Remotive).
Ajouter une source = ajouter un module ici et l'inscrire dans SOURCES.
"""

from app.sources import (adzuna, alertes_mail, carrieres, fonction_publique, himalayas, la_bonne_alternance,
                         la_bonne_boite, remotive)
from app.sources.commun import ErreurSource, geocoder  # noqa: F401  (raccourcis utilisés par app.recherche)

# L'ordre compte : pour une même offre vue sur plusieurs sites dans la même recherche, la première source gagne.
# D'abord les sources officielles et complètes, ensuite les agrégateurs qui reprennent des offres publiées ailleurs.
SOURCES = {s.NOM: s for s in (la_bonne_alternance, la_bonne_boite, fonction_publique, carrieres, adzuna, himalayas,
                              remotive, alertes_mail)}  # alertes mail en dernier : textes plus pauvres que les API


def a_utiliser(types_contrat: list[str], desactivees: list[str]) -> tuple[list, list[str]]:
    """Les sources à interroger pour cette recherche, et les messages pour celles qui manquent."""
    sources, messages = [], []
    for nom, source in SOURCES.items():
        if nom in desactivees or not (source.CONTRATS & set(types_contrat)):
            continue
        if not source.configuree():
            if source.ESSENTIELLE:
                messages.append(f"{source.LIBELLE} n'est pas configurée : va dans Réglages > Configuration.")
            continue
        sources.append(source)
    return sources, messages
