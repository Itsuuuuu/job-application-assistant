"""Sources d'offres : uniquement des API officielles (CLAUDE.md, règle n°4).

Chaque source expose `chercher(parametres, lat, lon) -> (list[Offre], list[Entreprise])`.
Ajouter une source = ajouter un module ici et l'inscrire dans SOURCES.
"""

from app.sources import la_bonne_alternance
from app.sources.commun import ErreurSource, geocoder  # noqa: F401  (raccourcis utilisés par app.recherche)

SOURCES = {"la_bonne_alternance": la_bonne_alternance}
