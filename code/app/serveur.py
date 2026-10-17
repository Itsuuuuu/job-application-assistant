"""Serveur local de l'interface : `python -m app serveur`, puis http://127.0.0.1:8000

Il ne fait que traduire les routes décrites dans interface/API_attendue_par_l_interface.md
en appels aux fonctions déjà testées de app/. Il n'écoute que ton Mac (127.0.0.1) et n'envoie jamais rien.
"""

import re
import tempfile
from pathlib import Path

import yaml
from flask import Flask, abort, jsonify, request, send_from_directory
from pydantic import ValidationError

from app import documents, suivi
from app.dossier import (A_IDENTIFIER, consigne_claude, fichier, enregistrer_lettre, enregistrer_mail_champs,
                         generer_documents, lien_mailto, lire_mail, preparer_offre_manuelle)
from app.ia import ConfigIA, ErreurIA, charger_ia, enregistrer_cle, enregistrer_ia, etat, tester
from app import jugement as _jugement
from app.jugement import CONSIGNE as CONSIGNE_JUGEMENT, importer_jugement, preparer_jugement
from app.lecture import ErreurLecture, lire_fichier, lire_lien
from app.memoire import Memoire
from app.profil import CODE
from app.recherche import ParametresRecherche, lancer_recherche, parametres_proposes
from app.reglages import Reglages, charger_reglages, enregistrer_reglages
from app.tri import a_trier, annuler, decider, entreprises_a_trier
from app.validation import (STATUTS_CHOISIS, consigne_dossiers_en_attente, dossiers_en_attente, lister_dossiers,
                            marquer, tous_les_dossiers)
from app.villes import suggerer

INTERFACE = CODE / "interface"
ORIGINES = re.compile(r"^(null|https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?)$")
PDF = {"cv.pdf", "cv_ats.pdf", "lettre.pdf"}
BILAN = ("jugees", "retenues", "ecartees_claude", "gardees", "dossiers_crees", "dossiers_generes")

app = Flask(__name__)


# --- Sécurité, CORS et erreurs --------------------------------------------------

@app.before_request
def refuser_les_autres_sites():
    """Un site web ouvert dans ton navigateur ne doit pas pouvoir piloter ce serveur."""
    origine = request.headers.get("Origin")
    if request.method not in ("GET", "OPTIONS") and origine and not ORIGINES.match(origine):
        abort(403)


@app.after_request
def cors(reponse):
    origine = request.headers.get("Origin")
    if origine and ORIGINES.match(origine):
        reponse.headers["Access-Control-Allow-Origin"] = origine
        reponse.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE"
        reponse.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return reponse


@app.errorhandler(Exception)
def erreur(e):
    if isinstance(e, ValidationError):
        champ = ".".join(str(x) for x in e.errors()[0]["loc"])
        return jsonify(erreur=f"Champ « {champ} » invalide : {e.errors()[0]['msg']}"), 400
    if isinstance(e, (ValueError, KeyError, ErreurLecture, ErreurIA, FileExistsError)):
        return jsonify(erreur=str(e).strip("'\"")), 400
    if hasattr(e, "code"):  # erreurs HTTP de Flask (404, 403…)
        return jsonify(erreur=f"{e.code} : {getattr(e, 'description', '')}"), e.code
    app.logger.exception(e)
    return jsonify(erreur=f"Erreur inattendue : {e}"), 500


def corps() -> dict:
    """Corps JSON obligatoirement typé application/json (un autre site ne peut pas en envoyer sans autorisation)."""
    return (request.get_json(silent=True) or {}) if request.is_json else {}


# --- Interface ------------------------------------------------------------------

@app.get("/")
def accueil():
    return send_from_directory(INTERFACE, "index.html")


@app.get("/<nom>.js")
def scripts(nom):
    return send_from_directory(INTERFACE, f"{nom}.js")


def _dossier(id_: str) -> Path:
    for d in tous_les_dossiers():
        if d.name == id_:
            return d
    raise KeyError(f"Dossier introuvable : {id_}")


@app.get("/fichiers/<id_>/<nom>")
def fichier_pdf(id_, nom):
    if nom not in PDF:
        abort(404)
    return send_from_directory(fichier(_dossier(id_), nom).parent, nom)


# --- Recherche ------------------------------------------------------------------

@app.get("/api/recherche")
def recherche_get():
    return jsonify(parametres_proposes())


@app.post("/api/recherche")
def recherche_post():
    donnees = corps()
    if not str(donnees.get("disponibilite", "")).strip():
        raise ValueError("Indique ta disponibilité avant de lancer la recherche.")
    if not str(donnees.get("ville", "")).strip():
        raise ValueError("Indique une ville autour de laquelle chercher.")
    bilan = lancer_recherche(ParametresRecherche.model_validate(donnees))
    return jsonify(vues=bilan.vues, deja_connues=bilan.deja_connues, ecartees=len(bilan.ecartees),
                   nouvelles=len(bilan.nouvelles), entreprises=len(bilan.entreprises), erreurs=bilan.erreurs)


@app.get("/api/villes")
def villes():
    return jsonify(suggerer(request.args.get("q", "")))


@app.get("/api/ecartees")
def ecartees():
    with Memoire() as m:
        lignes = m.connexion.execute(
            "SELECT id, titre, entreprise, raison FROM offres WHERE statut IN ('ecartee', 'fermee') ORDER BY juge_le DESC"
        ).fetchall()
    return jsonify([dict(l) for l in lignes])


@app.post("/api/ecartees/<path:id_>/reprendre")
def reprendre(id_):
    with Memoire() as m:
        ligne = m.ligne("offre", id_)
        if ligne is None or ligne["statut"] not in ("ecartee", "fermee"):
            raise KeyError("Offre écartée introuvable.")
        m.modifier("offre", id_, statut="retenue", raison=f"Reprise par toi. {ligne['raison'] or ''}".strip())
    return jsonify(ok=True)


@app.post("/api/offre-manuelle")
def offre_manuelle():
    lien = (request.form.get("lien") or corps().get("lien") or "").strip()
    fichier_envoye = request.files.get("fichier")
    if fichier_envoye and fichier_envoye.filename:
        with tempfile.TemporaryDirectory() as tmp:
            chemin = Path(tmp) / Path(fichier_envoye.filename).name
            fichier_envoye.save(chemin)
            titre, texte = lire_fichier(chemin, fichier_envoye.filename)
    elif lien:
        titre, texte = lire_lien(lien)
    else:
        raise ValueError("Donne un lien ou un fichier.")
    dossier = preparer_offre_manuelle(titre, texte, lien)
    return jsonify(dossier=dossier.name, consigne=consigne_claude(dossier))


# --- Jugement -------------------------------------------------------------------

@app.post("/api/jugement/preparer")
def jugement_preparer():
    _, nombre = preparer_jugement()
    consigne = (f"Juge les nouvelles offres : {nombre} offre(s) dans code/donnees/lot_a_juger.md, en suivant {CONSIGNE_JUGEMENT}"
                if nombre else "Aucune offre à juger (ou plafond du jour atteint).")
    return jsonify(nombre=nombre, consigne=consigne)


@app.post("/api/jugement/importer")
def jugement_importer():
    if not (_jugement.DONNEES / "jugement.json").exists():
        raise ValueError("Claude n'a pas encore écrit code/donnees/jugement.json.")
    b = importer_jugement()
    return jsonify(retenues=len(b.retenues), ecartees=len(b.ecartees), fermees=len(b.fermees),
                   oubliees=len(b.oubliees), erreurs=b.erreurs)


# --- Tri ------------------------------------------------------------------------

@app.get("/api/tri/offres")
def tri_offres():
    return jsonify(a_trier())


@app.get("/api/tri/entreprises")
def tri_entreprises():
    champs = ("id", "nom", "activite", "adresse", "distance_km", "taille", "site", "url", "statut")
    return jsonify([{k: e[k] for k in champs} for e in entreprises_a_trier()])


@app.post("/api/tri/decision")
def tri_decision():
    donnees = corps()
    return jsonify(messages=decider(donnees.get("id", ""), donnees.get("decision", "")))


@app.post("/api/tri/annuler")
def tri_annuler():
    message = annuler()
    if message == "Rien à annuler.":
        raise ValueError(message)
    return jsonify(message=message)


# --- Dossiers -------------------------------------------------------------------

def _resume(d: dict) -> dict:
    return {"id": d["chemin"].name, "entreprise": d["entreprise"], "poste": d["poste"],
            "type": "entreprise" if d["type"] == "candidature_spontanee" else "offre",
            "statut": d["statut"], "ecarts": d["ecarts"], "lien": d["lien"]}


@app.get("/api/dossiers")
def dossiers():
    return jsonify([_resume(d) for d in lister_dossiers()])


@app.get("/api/dossiers/consigne")
def dossiers_consigne():
    return jsonify(nombre=len(dossiers_en_attente()), consigne=consigne_dossiers_en_attente())


@app.post("/api/dossiers/rediger")
def dossiers_rediger():
    from app.redaction import rediger_tous

    config = charger_ia()
    if config.fournisseur != "claude_code" or config.mode != "api":
        raise ValueError("La rédaction automatique demande Claude Code en mode automatique (écran IA).")
    bilan = rediger_tous()
    if bilan.erreurs and not bilan.rediges:
        raise ErreurIA(bilan.erreurs[0])
    return jsonify(ok=True, nombre=len(bilan.rediges), erreurs=bilan.erreurs)


def _fiche_markdown(dossier: Path, infos: dict) -> str:
    fiche = fichier(dossier, "fiche.md")
    if fiche.exists():  # les écarts sont affichés à part par l'interface
        return fiche.read_text(encoding="utf-8").split("## Écarts avec mon profil")[0].strip() + "\n"
    return (f"## Poste\n\n- **Entreprise** : {infos['entreprise']}\n- **Poste** : {infos['poste']}\n"
            f"- **Lien** : {infos.get('lien') or 'non renseigné'}\n"
            f"- **Disponibilité** : {infos.get('disponibilite') or 'non renseignée'}\n")


@app.get("/api/dossiers/<id_>")
def dossier_detail(id_):
    dossier = _dossier(id_)
    infos = yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))
    resume = next(d for d in lister_dossiers() if d["chemin"] == dossier)
    if fichier(dossier, "mail.txt").exists():
        destinataire, objet, texte = lire_mail(dossier)
        mail = {"destinataire": "" if destinataire.startswith("[") else destinataire, "objet": objet, "corps": texte}
    else:
        mail = {"destinataire": "", "objet": "", "corps": ""}
    url = lambda nom: f"{request.host_url}fichiers/{id_}/{nom}" if fichier(dossier, nom).exists() else None  # noqa: E731
    lettre = fichier(dossier, "lettre.md")
    return jsonify(statut=resume["statut"], ecarts=resume["ecarts"], fiche_markdown=_fiche_markdown(dossier, infos),
                   lettre=lettre.read_text(encoding="utf-8") if lettre.exists() else "", mail=mail,
                   cv_url=url("cv.pdf"), cv_ats_url=url("cv_ats.pdf"))


@app.post("/api/dossiers/<id_>/generer")
def dossier_generer(id_):
    resultat = generer_documents(_dossier(id_), elements=corps().get("elements"))
    ecarts = [a for a in resultat.avertissements if a.startswith("Écart : ")]
    autres = [a for a in resultat.avertissements if not a.startswith("Écart : ")]
    resume = [f"{len(ecarts)} écart(s) avec ton profil à relire"] if ecarts else []
    return jsonify(fichiers=[f.name for f in resultat.fichiers], avertissements=resume + autres)


@app.put("/api/dossiers/<id_>/lettre")
def dossier_lettre(id_):
    enregistrer_lettre(_dossier(id_), str(corps().get("texte", "")))
    return jsonify(ok=True)


@app.put("/api/dossiers/<id_>/mail")
def dossier_mail(id_):
    d = corps()
    enregistrer_mail_champs(_dossier(id_), d.get("destinataire", ""), d.get("objet", ""), d.get("corps", ""))
    return jsonify(ok=True)


@app.get("/api/dossiers/<id_>/mailto")
def dossier_mailto(id_):
    dossier = _dossier(id_)
    if not fichier(dossier, "mail.txt").exists():
        raise ValueError("Pas encore de mail : génère-le d'abord.")
    return jsonify(lien=lien_mailto(dossier))


@app.post("/api/dossiers/<id_>/statut")
def dossier_statut(id_):
    nouveau = corps().get("statut", "")
    if nouveau not in STATUTS_CHOISIS:
        raise ValueError(f"Statut inconnu : {nouveau}")
    dossier = _dossier(id_)
    marquer(dossier, nouveau)
    if nouveau == "envoye" and not suivi.deja_suivi(dossier.name):  # ligne ajoutée au suivi, pour t'éviter de la saisir
        infos = yaml.safe_load(fichier(dossier, "infos.yaml").read_text(encoding="utf-8"))
        spontanee = infos.get("type") == "candidature_spontanee"
        suivi.ajouter(infos["entreprise"] if infos["entreprise"] != A_IDENTIFIER else dossier.name,
                      "" if spontanee else infos["poste"], contrat=infos.get("contrat", "alternance"),
                      type_="entreprise" if spontanee else "offre", dossier=dossier.name)
    return jsonify(ok=True)


# --- Suivi des candidatures envoyées --------------------------------------------

@app.get("/api/suivi")
def suivi_liste():
    return jsonify(suivi.lister())


@app.post("/api/suivi")
def suivi_ajouter():
    d = corps()
    return jsonify(suivi.ajouter(d.get("entreprise", ""), d.get("poste", ""), d.get("date_envoi", ""),
                                 d.get("contrat", "alternance"), d.get("type", "offre")))


@app.put("/api/suivi/<id_>")
def suivi_maj(id_):
    d = corps()
    return jsonify(suivi.mettre_a_jour(id_, d.get("etat"), d.get("reponse")))


@app.delete("/api/suivi/<id_>")
def suivi_supprimer(id_):
    suivi.supprimer(id_)
    return jsonify(ok=True)


# --- Réglages, bilan, documents, IA ---------------------------------------------

@app.get("/api/reglages")
def reglages_get():
    return jsonify(charger_reglages().model_dump())


@app.put("/api/reglages")
def reglages_put():
    reglages = Reglages.model_validate(corps())
    enregistrer_reglages(reglages)
    return jsonify(reglages.model_dump())


@app.get("/api/bilan")
def bilan():
    with Memoire() as m:
        totaux = m.bilan()
    return jsonify({k: totaux.get(k, 0) for k in BILAN})


@app.get("/api/usage")
def usage_get():
    """% réel de ton abonnement (dernière mesure) et coût estimé des prochaines actions. Aucun appel à Claude."""
    from app import redaction, usage

    config = charger_ia()
    return jsonify(usage.lire() | {"carte": usage.carte(config.fournisseur, config.mode),
                                   "estimation": {"redaction": redaction.estimer(), "jugement": _jugement.estimer()}})


@app.post("/api/usage/actualiser")
def usage_actualiser():
    """Mesure à jour du % : une question minuscule à Haiku (environ 400 tokens)."""
    from app import usage
    from app.ia import lancer_claude

    config = charger_ia()
    if config.fournisseur != "claude_code" or config.mode != "api":
        raise ValueError("Rien à mesurer ici pour ce fournisseur : sa consommation se suit sur son propre site.")
    lancer_claude("Réponds uniquement par : OK", modele="haiku", delai=120)
    return jsonify(usage.lire() | {"carte": usage.carte(config.fournisseur, config.mode)})


@app.get("/api/documents")
def documents_liste():
    return jsonify(documents.lister())


@app.post("/api/documents")
def documents_ajouter():
    categorie = request.form.get("categorie", "autre")
    for f in request.files.getlist("fichiers"):
        documents.ajouter(f.filename or "document", f.read(), categorie)
    return jsonify(ok=True)


@app.put("/api/documents/<id_>")
def documents_utiliser(id_):
    documents.utiliser(id_, bool(corps().get("utilise")))
    return jsonify(ok=True)


@app.delete("/api/documents/<id_>")
def documents_supprimer(id_):
    documents.supprimer(id_)
    return jsonify(ok=True)


@app.get("/api/ia")
def ia_get():
    return jsonify(etat())


@app.put("/api/ia")
def ia_put():
    d = corps()
    cle = str(d.pop("cle_api", "") or "").strip()
    d.pop("cle_definie", None)
    config = ConfigIA.model_validate(charger_ia().model_dump() | d)
    enregistrer_ia(config)
    if cle:
        enregistrer_cle(config.fournisseur, cle)
    return jsonify(etat(config))


@app.post("/api/ia/tester")
def ia_tester():
    return jsonify(ok=True, message=tester())


def lancer(port: int = 8000, ouvrir: bool = True) -> None:
    from app.profil import CHEMIN_PROFIL, preparer_profil_vierge

    if preparer_profil_vierge():  # premier lancement chez un nouvel utilisateur
        print(f"Bienvenue ! Un profil à remplir a été créé : {CHEMIN_PROFIL}")
    if ouvrir:
        import threading
        import webbrowser

        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, threaded=True)
