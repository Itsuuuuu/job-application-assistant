"""Écran « Configuration » : une liste d'étapes, chacune vérifiée par le code et réglable d'un bouton.

profil · clé de recherche (La Bonne Alternance) · IA · navigateur pour le PDF · modèle de CV.
"""

import re

import yaml

from app.cv_modele import MODELES_CV, trouver_navigateur
from app.ia import etat as etat_ia
from app.profil import CODE, MES_DOCUMENTS, ProfilAbsent, charger_profil
from app.reglages import charger_reglages
from app.sources.commun import ErreurSource, cle_api

FICHIER_ENV = CODE / ".env"
URL_CLE = "https://api.apprentissage.beta.gouv.fr/fr/compte/profil"


# --- Clés des sources (La Bonne Alternance, La Bonne Boîte, Adzuna…) ------------------------

def ecrire_env(nom: str, valeur: str) -> None:
    """Met à jour une ligne de code/.env (hors git) sans toucher aux autres."""
    lignes = FICHIER_ENV.read_text(encoding="utf-8").splitlines() if FICHIER_ENV.exists() else []
    lignes = [l for l in lignes if not l.startswith(f"{nom}=")] + [f"{nom}={valeur}"]
    FICHIER_ENV.write_text("\n".join(lignes) + "\n", encoding="utf-8")


def enregistrer_cles(source_id: str, valeurs: dict) -> str:
    """Vérifie les clés d'une source auprès de son site, puis les enregistre dans code/.env (jamais renvoyées)."""
    from app.sources import SOURCES

    source = SOURCES.get(source_id)
    if source is None or not source.CLES:
        raise ValueError(f"Source inconnue ou sans clé : {source_id}")
    cles = {nom: re.sub(r"\s+", "", str(valeurs.get(nom) or "")) for nom in source.CLES}
    manquantes = [libelle for nom, libelle in source.CLES.items() if len(cles[nom]) < 6]
    if manquantes:
        raise ValueError(f"Colle en entier : {', '.join(manquantes)}.")
    valide, message = source.tester(cles)
    if not valide:
        raise ValueError(message)
    for nom, valeur in cles.items():
        ecrire_env(nom, valeur)
    return f"{source.LIBELLE} : {message.rstrip('.').lower()}, enregistré."


def enregistrer_cle_lba(cle: str) -> str:
    enregistrer_cles("la_bonne_alternance", {"LBA_API_KEY": cle})
    return "Clé enregistrée et vérifiée : la recherche d'offres est prête."


def sources() -> list[dict]:
    """L'écran « Sources » : chaque source, son état, ses clés (jamais leur valeur) et l'interrupteur."""
    from app.sources import SOURCES, carrieres

    desactivees = charger_reglages().sources_desactivees
    liste = []
    for nom, source in SOURCES.items():
        configuree = source.configuree()
        liste.append({
            "id": nom, "nom": source.LIBELLE, "description": source.DESCRIPTION,
            "contrats": sorted(source.CONTRATS), "actif": nom not in desactivees, "configuree": configuree,
            "essentielle": source.ESSENTIELLE, "inscription": source.INSCRIPTION,
            "cles": [{"nom": n, "libelle": l} for n, l in source.CLES.items()],
            "etat": "ok" if configuree and nom not in desactivees else
                    ("a_faire" if source.ESSENTIELLE and not configuree else "facultatif"),
            "detail": _detail_source(nom, configuree, len(carrieres.lister()) if nom == "carrieres" else 0),
        })
    return liste


def _detail_source(nom: str, configuree: bool, nb_pages: int) -> str:
    if nom == "carrieres":
        return f"{nb_pages} entreprise(s) suivie(s)." if nb_pages else "Ajoute la page carrières d'une entreprise."
    return "Clé enregistrée." if configuree else "Facultative : crée ta clé gratuite, puis colle-la ici."


def activer_source(source_id: str, actif: bool) -> None:
    from app.reglages import Reglages, enregistrer_reglages
    from app.sources import SOURCES

    if source_id not in SOURCES:
        raise ValueError(f"Source inconnue : {source_id}")
    reglages = charger_reglages()
    desactivees = [s for s in reglages.sources_desactivees if s != source_id] + ([] if actif else [source_id])
    enregistrer_reglages(Reglages.model_validate(reglages.model_dump() | {"sources_desactivees": desactivees}))


# --- Profil -----------------------------------------------------------------------------

def manques_du_profil() -> list[str]:
    """Ce qui empêche le profil d'être utilisable, en phrases courtes. Liste vide : profil prêt."""
    try:
        p = charger_profil()
    except ProfilAbsent as e:
        return [str(e)]
    except (ValueError, yaml.YAMLError) as e:
        return [f"Le profil contient une erreur de format : {str(e).splitlines()[0]}"]
    manques = []
    if not p.formation:
        manques.append("aucune formation")
    if not p.experiences and not p.projets:
        manques.append("ni expérience ni projet")
    if not any(a.mots for a in p.recherche.angles):
        manques.append("aucune orientation avec des mots-clés (ce que tu cherches)")
    a_completer = _compter_a_completer(p.model_dump())
    if a_completer:
        manques.append(f"{a_completer} information(s) encore « à compléter »")
    return manques


def _compter_a_completer(valeur) -> int:
    """Valeurs encore « A_COMPLETER » (les commentaires du fichier ne comptent pas)."""
    if isinstance(valeur, dict):
        return sum(_compter_a_completer(v) for v in valeur.values())
    if isinstance(valeur, list):
        return sum(_compter_a_completer(v) for v in valeur)
    return int(valeur == "A_COMPLETER")


# --- Liste des étapes -------------------------------------------------------------------

def etat() -> dict:
    """La liste d'étapes de l'écran Configuration. `pret` : tout l'essentiel est fait."""
    etapes = []

    manques = manques_du_profil()
    bloquant = bool(manques) and not manques[-1].endswith("« à compléter »")
    etapes.append({"id": "profil", "titre": "Ton profil",
                   "etat": "a_faire" if bloquant else ("attention" if manques else "ok"),
                   "detail": "Prêt." if not manques else ("Pas encore rempli : clique sur « Préparer mon profil »."
                                                           if bloquant and len(manques) == 1 and "Préparer" in manques[0]
                                                           else "À compléter : " + " ; ".join(manques) + "."),
                   "action": "Importer mon CV ou remplir le formulaire"})

    try:
        cle_api("LBA_API_KEY")
        etat_cle, detail_cle = "ok", "Clé enregistrée."
    except ErreurSource:
        etat_cle, detail_cle = "a_faire", "Crée ta clé gratuite sur le site La Bonne Alternance, puis colle-la ici."
    etapes.append({"id": "cle_lba", "titre": "Recherche d'offres (La Bonne Alternance)", "etat": etat_cle,
                   "detail": detail_cle, "action": "Obtenir ma clé", "lien": URL_CLE})

    ia = etat_ia()
    automatique = ia["fournisseur"] == "claude_code" and ia["mode"] == "api"
    etapes.append({"id": "ia", "titre": "Ton IA", "etat": "ok",
                   "detail": "Claude Code, en automatique." if automatique else
                   ("Copier-coller : tu donnes les consignes à ton IA." if ia["mode"] == "manuel" else ia["fournisseur"]),
                   "action": "Choisir et tester mon IA"})

    navigateur = trouver_navigateur()
    etapes.append({"id": "navigateur", "titre": "Navigateur pour fabriquer le CV en PDF",
                   "etat": "ok" if navigateur else "attention",
                   "detail": "Trouvé." if navigateur else "Installe Chrome, Edge ou Brave : sans eux, le CV est plus simple.",
                   "action": None, "lien": None if navigateur else "https://www.google.com/chrome/"})

    modele = charger_reglages().modele_cv
    etapes.append({"id": "modele_cv", "titre": "Modèle de CV", "etat": "ok",
                   "detail": f"Modèle choisi : {MODELES_CV.get(modele, modele)}.", "action": "Choisir mon modèle de CV"})

    return {"etapes": etapes, "pret": all(e["etat"] != "a_faire" for e in etapes), "ia_automatique": automatique,
            "dossier_documents": str(MES_DOCUMENTS)}
