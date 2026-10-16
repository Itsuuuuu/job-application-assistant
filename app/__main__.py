"""Commandes en attendant l'interface graphique.

    python -m app recherche --contrat alternance --disponibilite "dès janvier 2027" --ville "Le Havre" --rayon 50
    python -m app preparer offre.txt --entreprise Safran --poste "Stage développeur full stack"
    python -m app spontanee siret:<SIRET>          # dossier de candidature spontanée
    python -m app generer candidatures/<dossier>
"""

import argparse
from pathlib import Path

from app.claude import rediger_dossier
from app.dossier import generer_documents, preparer_candidature_spontanee, preparer_dossier
from app.recherche import ParametresRecherche, lancer_recherche


def main():
    parser = argparse.ArgumentParser(prog="python -m app")
    commandes = parser.add_subparsers(dest="commande", required=True)
    r = commandes.add_parser("recherche", help="cherche des offres (API officielles), pré-filtre et mémorise")
    r.add_argument("--contrat", action="append", required=True, help="répétable : --contrat stage --contrat alternance")
    r.add_argument("--disponibilite", required=True, help="ex. « dès janvier 2027, 6 mois »")
    r.add_argument("--ville", default="Le Havre")
    r.add_argument("--rayon", type=int, default=30, help="en km")
    r.add_argument("--mots-cles", default="", help="séparés par des virgules")
    r.add_argument("--age-max", type=int, default=45, help="jours depuis la publication")
    p = commandes.add_parser("preparer", help="crée le dossier d'une offre")
    p.add_argument("offre", type=Path, help="fichier texte contenant l'offre")
    p.add_argument("--entreprise", required=True)
    p.add_argument("--poste", required=True)
    p.add_argument("--lien", default="", help="adresse de l'offre (facultatif)")
    s = commandes.add_parser("spontanee", help="crée le dossier d'une entreprise (candidature spontanée)")
    s.add_argument("id_entreprise", help="ex. siret:35157713500087")
    g = commandes.add_parser("generer", help="crée CV, lettre, fiche et mail à partir de contenu.yaml")
    g.add_argument("dossier", type=Path)
    args = parser.parse_args()

    if args.commande == "recherche":
        bilan = lancer_recherche(ParametresRecherche(
            types_contrat=args.contrat, disponibilite=args.disponibilite, ville=args.ville,
            rayon_km=args.rayon, mots_cles=args.mots_cles, age_max_jours=args.age_max,
        ))
        for erreur in bilan.erreurs:
            print(f"⚠ {erreur}")
        print(f"{bilan.vues} vues, {bilan.deja_connues} déjà connues, {len(bilan.ecartees)} écartées par le pré-filtre,"
              f" {len(bilan.nouvelles)} nouvelles à juger")
        for o in bilan.nouvelles:
            print(f"- {o.titre} | {o.entreprise} | {o.distance_km} km | {o.url}")
        print(f"\nCandidatures spontanées : {len(bilan.entreprises)} nouvelles entreprises"
              f" ({bilan.entreprises_deja_connues} déjà connues)")
        for e in bilan.entreprises:
            print(f"- {e.nom} | {e.activite or 'activité ?'} | {e.distance_km} km | {e.id}")
    elif args.commande == "spontanee":
        dossier = preparer_candidature_spontanee(args.id_entreprise)
        print(f"Dossier créé : {dossier}\nDis à Claude Code : {rediger_dossier(dossier)}")
    elif args.commande == "preparer":
        dossier = preparer_dossier(args.offre.read_text(encoding="utf-8"), args.entreprise, args.poste, args.lien)
        print(f"Dossier créé : {dossier}\nDis à Claude Code : {rediger_dossier(dossier)}")
    else:
        resultat = generer_documents(args.dossier)
        for f in resultat.fichiers:
            print(f"Créé : {f}")
        for a in resultat.avertissements:
            print(f"⚠ {a}")


if __name__ == "__main__":
    main()
