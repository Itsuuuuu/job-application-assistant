"""Commandes en attendant l'interface graphique.

    python -m app preparer offre.txt --entreprise Safran --poste "Stage développeur full stack"
    python -m app generer candidatures/<dossier>
"""

import argparse
from pathlib import Path

from app.claude import rediger_dossier
from app.dossier import generer_documents, preparer_dossier


def main():
    parser = argparse.ArgumentParser(prog="python -m app")
    commandes = parser.add_subparsers(dest="commande", required=True)
    p = commandes.add_parser("preparer", help="crée le dossier d'une offre")
    p.add_argument("offre", type=Path, help="fichier texte contenant l'offre")
    p.add_argument("--entreprise", required=True)
    p.add_argument("--poste", required=True)
    g = commandes.add_parser("generer", help="crée le CV et la lettre à partir de contenu.yaml")
    g.add_argument("dossier", type=Path)
    args = parser.parse_args()

    if args.commande == "preparer":
        dossier = preparer_dossier(args.offre.read_text(encoding="utf-8"), args.entreprise, args.poste)
        print(f"Dossier créé : {dossier}\nDis à Claude Code : {rediger_dossier(dossier)}")
    else:
        resultat = generer_documents(args.dossier)
        for f in resultat.fichiers:
            print(f"Créé : {f}")
        for a in resultat.avertissements:
            print(f"⚠ {a}")


if __name__ == "__main__":
    main()
