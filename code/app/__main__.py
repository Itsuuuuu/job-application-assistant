"""Commandes en attendant l'interface graphique.

    python -m app recherche --contrat alternance --disponibilite "dès janvier 2027" --ville "Rouen" --rayon 50
    python -m app preparer offre.txt --entreprise "Entreprise" --poste "Intitulé du poste"
    python -m app spontanee siret:<SIRET>          # dossier de candidature spontanée
    python -m app generer candidatures/<dossier>
    python -m app juger                            # prépare le lot ; puis dire la phrase à Claude Code
    python -m app importer                         # lit donnees/jugement.json
    python -m app trier                            # fiches à trier ; python -m app decider <id> garder|rejeter|peut_etre
    python -m app annuler | dossiers
    python -m app serveur                          # interface graphique : http://127.0.0.1:8000
"""

import argparse
from pathlib import Path

from app.claude import juger_offres, rediger_dossier
from app.jugement import importer_jugement
from app.tri import a_trier, annuler, decider, entreprises_a_trier
from app.validation import consigne_dossiers_en_attente, lister_dossiers
from app.dossier import generer_documents, preparer_candidature_spontanee, preparer_dossier
from app.recherche import ParametresRecherche, lancer_recherche


def main():
    parser = argparse.ArgumentParser(prog="python -m app")
    commandes = parser.add_subparsers(dest="commande", required=True)
    r = commandes.add_parser("recherche", help="cherche des offres (API officielles), pré-filtre et mémorise")
    r.add_argument("--contrat", action="append", required=True, help="répétable : --contrat stage --contrat alternance")
    r.add_argument("--disponibilite", required=True, help="ex. « dès janvier 2027, 6 mois »")
    r.add_argument("--ville", default="", help="par défaut : celle du profil")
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
    commandes.add_parser("juger", help="prépare le lot d'offres à juger (Mode A)")
    commandes.add_parser("importer", help="importe donnees/jugement.json écrit par Claude")
    commandes.add_parser("trier", help="affiche les fiches à trier")
    d = commandes.add_parser("decider", help="garder / rejeter / peut_etre")
    d.add_argument("id")
    d.add_argument("decision", choices=["garder", "rejeter", "peut_etre"])
    commandes.add_parser("annuler", help="annule le dernier choix de tri")
    commandes.add_parser("dossiers", help="liste les dossiers et leur statut")
    sv = commandes.add_parser("serveur", help="lance l'interface graphique (http://127.0.0.1:8000)")
    sv.add_argument("--port", type=int, default=8000)
    g = commandes.add_parser("generer", help="crée CV, lettre, fiche et mail à partir de contenu.yaml")
    g.add_argument("dossier", type=Path)
    args = parser.parse_args()

    if args.commande == "serveur":
        from app.serveur import lancer

        lancer(args.port)
    elif args.commande == "recherche":
        from app.recherche import parametres_proposes

        proposes = parametres_proposes()
        bilan = lancer_recherche(ParametresRecherche(**(proposes | {
            "types_contrat": args.contrat, "disponibilite": args.disponibilite, "ville": args.ville or proposes["ville"],
            "rayon_km": args.rayon, "mots_cles": args.mots_cles, "age_max_jours": args.age_max,
        })))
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
    elif args.commande == "juger":
        print(juger_offres())
    elif args.commande == "importer":
        b = importer_jugement()
        print(f"{len(b.retenues)} retenues, {len(b.ecartees)} écartées, {len(b.fermees)} fermées,"
              f" {len(b.oubliees)} oubliées (restent à juger)")
        for e in b.erreurs:
            print(f"⚠ {e}")
    elif args.commande == "trier":
        for f in a_trier():
            print(f"[{f['score']}/20] {f['titre']} | {f['entreprise']} | {f['distance_km']} km | {f['statut']}\n"
                  f"   {f['raison']}\n   {f['resume'][:200]}…\n   {f['lien']}\n   id : {f['id']}")
        print(f"\nCandidatures spontanées : {len(entreprises_a_trier())} entreprises à trier")
    elif args.commande == "decider":
        for m in decider(args.id, args.decision):
            print(m)
        print(consigne_dossiers_en_attente())
    elif args.commande == "annuler":
        print(annuler())
    elif args.commande == "dossiers":
        for d in lister_dossiers():
            alerte = f" ⚠ {len(d['ecarts'])} écart(s)" if d["ecarts"] else ""
            print(f"[{d['statut']}] {d['entreprise']} | {d['poste']} | {d['type']}{alerte}")
    else:
        resultat = generer_documents(args.dossier)
        for f in resultat.fichiers:
            print(f"Créé : {f}")
        for a in resultat.avertissements:
            print(f"⚠ {a}")


if __name__ == "__main__":
    main()
