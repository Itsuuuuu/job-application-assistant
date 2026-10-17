"""Point d'entrée : `python -m app` lance le serveur local et ouvre l'interface dans le navigateur.

Les lanceurs du dossier lancer/ (Mac, Windows, Linux) font exactement ça, après avoir installé ce qu'il faut.
"""

import argparse

from app.serveur import lancer


def main():
    parser = argparse.ArgumentParser(prog="python -m app", description="Assistant de candidature")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--sans-navigateur", action="store_true", help="ne pas ouvrir le navigateur")
    args = parser.parse_args()
    lancer(args.port, ouvrir=not args.sans_navigateur)


if __name__ == "__main__":
    main()
