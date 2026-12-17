"""Serveur local de l'interface : `python -m app`, puis http://127.0.0.1:8000

Il ne fait que traduire les routes décrites dans interface/API_attendue_par_l_interface.md
en appels aux fonctions déjà testées de app/. Il n'écoute que ton Mac (127.0.0.1) et n'envoie jamais rien.
"""

import io
import json
import re
import tempfile
from pathlib import Path

import yaml
from flask import Flask, abort, jsonify, request, send_file, send_from_directory
from pydantic import ValidationError

from app import automatique, documents, envoi, projets, securite, suivi
from app.dossier import (montrer, changer_couleurs, changer_profil, profil_du_cv, consigne_claude, couleurs, exporter_fusion, exporter_pdf, fichier, enregistrer_lettre, enregistrer_mail_champs,
                         generer_documents, lien_mailto, lire_mail, preparer_offre_manuelle)
from app.ia import ConfigIA, ErreurIA, charger_ia, enregistrer_cle, enregistrer_ia, etat, tester, verifier_config
from app import jugement as _jugement
from app.jugement import importer_jugement, preparer_jugement
from app.import_offres import importer_offres, libelle_source
from app.import_spontanees import importer_spontanees
from app.lecture import ErreurLecture, lire_fichier, lire_lien
from app.memoire import Memoire
from app.profil import CODE
from app.recherche import ParametresRecherche, lancer_recherche, parametres_proposes
from app.reglages import Reglages, charger_reglages, enregistrer_reglages
from app.securite import lire_octets, lire_texte
from app.tri import a_trier, annuler, decider, entreprises_a_trier, rejeter_toutes_entreprises
from app.validation import (STATUTS_CHOISIS, consigne_dossiers_en_attente, dossiers_en_attente, lister_dossiers,
                            marquer, renommer, tous_les_dossiers)
from app.villes import suggerer

INTERFACE = CODE / "interface"
ORIGINES = re.compile(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$")
HOTES = re.compile(r"^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$")
VENDOR = INTERFACE / "vendor"
EN_TETES = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    # Babel compile l'interface dans le navigateur : 'unsafe-eval' et 'unsafe-inline' sont nécessaires,
    # mais rien ne peut venir d'un autre site ni partir ailleurs que vers ce serveur.
    "Content-Security-Policy": ("default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                                "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
                                "connect-src 'self'; object-src 'self'; frame-src 'self'; frame-ancestors 'self'; "
                                "base-uri 'none'; form-action 'self'"),
}
PDF = {"cv.pdf", "cv_ats.pdf", "lettre.pdf"}
BILAN = ("jugees", "retenues", "ecartees_claude", "gardees", "dossiers_crees", "dossiers_generes")

app = Flask(__name__)
app.json.sort_keys = False  # garde l'ordre du profil : le formulaire de l'interface le suit
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 Mo : une offre, un CV ou un diplôme ; au-delà, refusé


# --- Sécurité, CORS et erreurs --------------------------------------------------

@app.before_request
def refuser_les_autres_sites():
    """Un site web ouvert dans ton navigateur ne doit pas pouvoir piloter ce serveur.

    Hôte : bloque le « DNS rebinding » (un site qui fait pointer son nom vers 127.0.0.1 pour lire tes données).
    Origine : bloque les requêtes d'écriture envoyées par une autre page (CSRF).
    """
    if not HOTES.match(request.host or ""):
        abort(403)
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
    reponse.headers.update(EN_TETES)
    if request.path.startswith(("/api/", "/fichiers/")):  # données personnelles : jamais gardées en cache
        reponse.headers["Cache-Control"] = "no-store"
    return reponse


@app.errorhandler(Exception)
def erreur(e):
    if isinstance(e, ValidationError):
        champ = ".".join(str(x) for x in e.errors()[0]["loc"])
        return jsonify(erreur=f"Champ « {champ} » invalide : {e.errors()[0]['msg']}"), 400
    if isinstance(e, (ValueError, KeyError, ErreurLecture, ErreurIA, FileExistsError)):
        return jsonify(erreur=str(e).strip("'\"")), 400
    if getattr(e, "code", None) == 413:
        return jsonify(erreur="Fichier trop lourd (20 Mo au plus) : enregistre-le en PDF plus léger."), 413
    if hasattr(e, "code"):  # erreurs HTTP de Flask (404, 403…)
        return jsonify(erreur=f"{e.code} : {getattr(e, 'description', '')}"), e.code
    app.logger.exception(e)  # le détail reste dans le terminal, pas dans la réponse
    return jsonify(erreur="Erreur inattendue : le détail est affiché dans la fenêtre du terminal de l'assistant."), 500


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


@app.get("/vendor/<nom>.js")
def bibliotheques(nom):
    return send_from_directory(VENDOR, f"{nom}.js")


def _dossier(id_: str) -> Path:
    for d in tous_les_dossiers():
        if d.name == id_:
            return d
    raise KeyError(f"Dossier introuvable : {id_}")


@app.get("/fichiers/<id_>/<nom>")
def fichier_pdf(id_, nom):
    if nom not in PDF:
        abort(404)
    return _pdf(fichier(_dossier(id_), nom))


def _pdf(chemin: Path):
    """PDF chiffré sur le disque, déchiffré en mémoire pour l'affichage (Cache-Control: no-store)."""
    if not chemin.exists():
        abort(404)
    return send_file(io.BytesIO(lire_octets(chemin)), mimetype="application/pdf", download_name=chemin.name)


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
    erreurs = bilan.erreurs + automatique.apres_recherche()  # revérifie les offres, puis juge seul (mode automatique)
    return jsonify(vues=bilan.vues, deja_connues=bilan.deja_connues, doublons=bilan.doublons, ecartees=len(bilan.ecartees),
                   nouvelles=len(bilan.nouvelles), entreprises=len(bilan.entreprises), erreurs=erreurs)


@app.get("/api/villes")
def villes():
    return jsonify(suggerer(request.args.get("q", "")))


@app.get("/api/ecartees")
def ecartees():
    with Memoire() as m:
        lignes = m.connexion.execute(
            "SELECT id, titre, entreprise, raison, score, niveau_requis, contrat, ville, distance_km, statut, explication"
            " FROM offres WHERE statut IN ('ecartee', 'fermee') ORDER BY juge_le DESC"
        ).fetchall()
    seuil = charger_reglages().seuil
    return jsonify([dict(l) | {"seuil": seuil, "explication": json.loads(l["explication"]) if l["explication"] else None}
                    for l in lignes])


@app.post("/api/ecartees/<path:id_>/explication")
def ecartee_explication(id_):
    """Pourquoi cette note ? Mode automatique : Claude (modèle léger) explique, une seule fois. Copier-coller : la
    demande à donner à Claude, masquée."""
    from app.masque import masquer

    with Memoire() as m:
        ligne = m.ligne("offre", id_)
        if ligne is None or ligne["score"] is None:
            raise KeyError("Offre jugée introuvable.")
        if ligne["explication"] or automatique.mode_automatique():
            return jsonify(explication=_jugement.expliquer(id_, m), consigne=None)
        return jsonify(explication=None, consigne=masquer(_jugement.consigne_explication(ligne))[0])


@app.post("/api/ecartees/<path:id_>/reprendre")
def reprendre(id_):
    with Memoire() as m:
        ligne = m.ligne("offre", id_)
        if ligne is None or ligne["statut"] not in ("ecartee", "fermee"):
            raise KeyError("Offre écartée introuvable.")
        m.modifier("offre", id_, statut="retenue", raison=f"Reprise par toi. {ligne['raison'] or ''}".strip())
    return jsonify(ok=True)


def _offre_envoyee() -> tuple[str, str, str]:
    """(titre, texte, lien) de l'offre envoyée par l'interface : un fichier (lu dans un dossier temporaire) ou un lien."""
    lien = (request.form.get("lien") or corps().get("lien") or "").strip()
    fichier_envoye = request.files.get("fichier")
    if fichier_envoye and fichier_envoye.filename:
        with tempfile.TemporaryDirectory() as tmp:
            chemin = Path(tmp) / Path(fichier_envoye.filename).name
            fichier_envoye.save(chemin)
            return *lire_fichier(chemin, fichier_envoye.filename), lien
    if lien:
        return *lire_lien(lien), lien
    raise ValueError("Donne un lien ou un fichier.")


@app.post("/api/offre-avis")
def offre_avis():
    """Ton avis, Claude ? L'offre donnée est jugée comme celles de la recherche, puis va au tri (ou aux écartées)."""
    from app.tri import avis, offre_donnee

    resultat = offre_donnee(*_offre_envoyee())
    if resultat["statut"] != "a_juger":  # déjà jugée : jamais deux fois
        return jsonify(resultat | {"automatique": automatique.mode_automatique(), "consigne": None})
    if automatique.mode_automatique():
        automatique.juger_automatiquement()
        return jsonify(avis(resultat["id"]) | {"automatique": True, "consigne": None, "deja_vue": False})
    _, nombre = preparer_jugement()
    return jsonify(resultat | {"automatique": False,
                               "consigne": _jugement.consigne_copier_coller() if nombre else
                               "Plafond d'offres jugées aujourd'hui atteint : elle sera jugée demain."})


@app.post("/api/offres/importer")
def offres_importer():
    """Offres trouvées dans un navigateur (Indeed, Welcome to the Jungle…) et copiées dans un fichier JSON
    (format : app/import_offres.py) : dédoublonnées, puis jugées en lot comme celles de la recherche. Le logiciel ne
    lit pas ces sites lui-même et rien n'est envoyé : les retenues passent par ton tri."""
    fichier_envoye = request.files.get("fichier")
    if fichier_envoye and fichier_envoye.filename:
        contenu = fichier_envoye.read()
    elif request.is_json:
        contenu = request.get_json(silent=True)
        if contenu is None:
            raise ValueError("Donne le fichier JSON des offres trouvées.")
    else:
        raise ValueError("Donne le fichier JSON des offres trouvées.")
    with Memoire() as m:
        bilan = importer_offres(contenu, m)
        if not bilan["nouvelles"]:
            return jsonify(bilan | {"automatique": automatique.mode_automatique(), "consigne": None})
        if automatique.mode_automatique():
            automatique.juger_automatiquement(m)
            for o in bilan["offres"]:  # l'état après jugement, pour dire ce qui attend dans le tri
                ligne = m.ligne("offre", o["id"])
                if ligne is not None:
                    o |= {"statut": ligne["statut"], "raison": ligne["raison"] or o["raison"], "score": ligne["score"]}
            return jsonify(bilan | {"automatique": True, "consigne": None})
    _, nombre = preparer_jugement()
    return jsonify(bilan | {"automatique": False,
                            "consigne": _jugement.consigne_copier_coller() if nombre else
                            "Plafond d'offres jugées aujourd'hui atteint : elles seront jugées demain."})


@app.post("/api/spontanees/importer")
def spontanees_importer():
    """Candidatures spontanées préparées à l'avance (argumentaires) copiées dans un fichier JSON
    (format : app/import_spontanees.py) : les entreprises arrivent directement dans le tri « candidatures
    spontanées », sans jugement. Rien n'est envoyé."""
    fichier_envoye = request.files.get("fichier")
    if fichier_envoye and fichier_envoye.filename:
        contenu = fichier_envoye.read()
    elif request.is_json:
        contenu = request.get_json(silent=True)
        if contenu is None:
            raise ValueError("Donne le fichier JSON des candidatures spontanées.")
    else:
        raise ValueError("Donne le fichier JSON des candidatures spontanées.")
    with Memoire() as m:
        return jsonify(importer_spontanees(contenu, m))


@app.post("/api/offre-manuelle")
def offre_manuelle():
    titre, texte, lien = _offre_envoyee()
    dossier = preparer_offre_manuelle(titre, texte, lien)
    infos = yaml.safe_load(securite.lire_texte(fichier(dossier, "infos.yaml")))
    trouve = {"entreprise": infos["entreprise"], "poste": infos["poste"]}
    if automatique.mode_automatique():
        automatique.rediger_en_arriere_plan()
        return jsonify(dossier=dossier.name, automatique=True, **trouve,
                       consigne="Rédaction automatique en cours : le dossier passera « À relire » tout seul.")
    return jsonify(dossier=dossier.name, automatique=False, **trouve, consigne=consigne_claude(dossier))


# --- Jugement -------------------------------------------------------------------

@app.post("/api/jugement/preparer")
def jugement_preparer():
    if automatique.mode_automatique():  # rien à copier : Claude juge directement
        b = automatique.juger_automatiquement()
        if b is None:
            return jsonify(nombre=0, consigne="Aucune offre à juger (ou plafond du jour atteint).")
        return jsonify(nombre=0, consigne=f"Jugement fait automatiquement : {len(b.retenues)} retenue(s), "
                                         f"{len(b.ecartees)} écartée(s). Rien à copier.")
    _, nombre = preparer_jugement()
    consigne = (_jugement.consigne_copier_coller()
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
    from app.sources import SOURCES, alertes_mail

    offres = a_trier()
    for o in offres:  # d'où vient l'offre ; Adzuna, Himalayas et Remotive exigent leur mention, avec un lien
        source = SOURCES.get(o["source"])
        o["source_libelle"] = source.LIBELLE if source else ("offre donnée par toi" if o["source"] == "manuelle"
                                                                 else libelle_source(o["source"]))
        o["source_lien"] = getattr(source, "SITE", None)
        if o["source"] == alertes_mail.NOM:  # « via Indeed (alerte mail) »
            o["source_libelle"] = f"{alertes_mail.site_de(o['id'])} (alerte mail)"
    return jsonify(offres)


@app.get("/api/tri/entreprises")
def tri_entreprises():
    champs = ("id", "nom", "activite", "adresse", "distance_km", "taille", "site", "url", "statut",
              "argumentaire", "poste_vise", "canal", "priorite")
    return jsonify([{k: e[k] for k in champs} for e in entreprises_a_trier()])


@app.post("/api/tri/decision")
def tri_decision():
    donnees = corps()
    messages = decider(donnees.get("id", ""), donnees.get("decision", ""))
    if donnees.get("decision") == "garder" and automatique.mode_automatique():
        automatique.rediger_en_arriere_plan()  # le dossier passera seul en « À relire »
        messages = [m.replace("Dossier créé", "Dossier créé, rédaction en cours") for m in messages]
    return jsonify(messages=messages)


@app.post("/api/tri/entreprises/rejeter-tout")
def tri_rejeter_entreprises():
    nombre = rejeter_toutes_entreprises()
    return jsonify(nombre=nombre, message=f"{nombre} candidature(s) spontanée(s) écartée(s). "
                                          "« Annuler le dernier choix » les remet toutes.")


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
            "statut": d["statut"], "ecarts": d["ecarts"], "lien": d["lien"], "envoi_a_confirmer": d["envoi_a_confirmer"],
            "envoi_raison": d["envoi_raison"],
            # envoi d'un coup : candidatures spontanées rédigées, avec une adresse et leurs PDF
            "envoi_possible": d["type"] == "candidature_spontanee" and envoi.probleme(d["chemin"]) is None}


# --- Envoi d'un coup des candidatures spontanées (rien ne part sans ton « Oui ») ------------

@app.get("/api/envoi")
def envoi_get():
    return jsonify(envoi.etat() | {"progres": envoi.progres()})


@app.put("/api/envoi/config")
def envoi_config():
    d = corps()
    message = envoi.configurer(str(d.get("adresse", "")), str(d.get("mot_de_passe", "")), str(d.get("serveur", "")),
                               int(d["port"]) if d.get("port") else None,
                               int(d["max_par_jour"]) if d.get("max_par_jour") else None,
                               int(d["pause_secondes"]) if d.get("pause_secondes") else None,
                               d.get("copie_a_moi") if isinstance(d.get("copie_a_moi"), bool) else None,
                               d.get("nom_expediteur") if isinstance(d.get("nom_expediteur"), str) else None,
                               d.get("lire_alertes") if isinstance(d.get("lire_alertes"), bool) else None,
                               d.get("serveur_imap") if isinstance(d.get("serveur_imap"), str) else None,
                               d.get("expediteurs_alertes") if isinstance(d.get("expediteurs_alertes"), list) else None)
    return jsonify(ok=True, message=message, envoi=envoi.etat())


@app.delete("/api/envoi/config")
def envoi_oublier():
    envoi.oublier()
    return jsonify(ok=True, envoi=envoi.etat())


@app.get("/api/envoi/apercu")
def envoi_apercu():
    return jsonify(envoi.apercu())


@app.post("/api/envoi")
def envoi_lancer():
    resultat = envoi.envoyer()  # toutes les candidatures spontanées prêtes, rien d'autre
    return jsonify(resultat | {"message": f"Envoi lancé : {resultat['total']} mail(s), un toutes les "
                                          f"{envoi.charger_config().pause_secondes} s."})


@app.get("/api/adresses")
def adresses_get():
    from app import adresses

    return jsonify(sans_adresse=len(adresses.sans_adresse()), cherchees_aujourd_hui=adresses.cherchees_aujourd_hui(),
                   max_par_jour=charger_reglages().max_adresses_par_jour, automatique=automatique.mode_automatique(),
                   progres=adresses.progres())


@app.post("/api/adresses/chercher")
def adresses_chercher():
    from app import adresses

    if not automatique.mode_automatique():  # copier-coller : la consigne à donner à ton IA (avec recherche web)
        return jsonify(consigne=adresses.consigne_copier_coller(), progres=adresses.progres())
    if not adresses.sans_adresse():
        raise ValueError("Aucune candidature spontanée rédigée sans adresse.")
    if charger_reglages().max_adresses_par_jour <= adresses.cherchees_aujourd_hui():
        raise ValueError("Plafond du jour atteint pour la recherche d'adresses : réessaie demain (Réglages pour le changer).")
    return jsonify(consigne=None, progres=adresses.completer(attendre=False))


@app.post("/api/adresses/importer")
def adresses_importer():
    from app import adresses

    return jsonify(adresses.importer())


@app.get("/api/envoi/progres")
def envoi_progres():
    return jsonify(envoi.progres())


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
        return lire_texte(fiche).split("## Écarts avec mon profil")[0].strip() + "\n"
    return (f"## Poste\n\n- **Entreprise** : {infos['entreprise']}\n- **Poste** : {infos['poste']}\n"
            f"- **Lien** : {infos.get('lien') or 'non renseigné'}\n"
            f"- **Disponibilité** : {infos.get('disponibilite') or 'non renseignée'}\n")


@app.get("/api/dossiers/<id_>")
def dossier_detail(id_):
    dossier = _dossier(id_)
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    resume = next(d for d in lister_dossiers() if d["chemin"] == dossier)
    if fichier(dossier, "mail.txt").exists():
        destinataire, objet, texte = lire_mail(dossier)
        mail = {"destinataire": "" if destinataire.startswith("[") else destinataire, "objet": objet, "corps": texte}
    else:
        mail = {"destinataire": "", "objet": "", "corps": ""}
    url = lambda nom: f"{request.host_url}fichiers/{id_}/{nom}" if fichier(dossier, nom).exists() else None  # noqa: E731
    lettre = fichier(dossier, "lettre.md")
    palette, choix = couleurs(dossier, infos)
    return jsonify(statut=resume["statut"], ecarts=resume["ecarts"], fiche_markdown=_fiche_markdown(dossier, infos),
                   lettre=lire_texte(lettre) if lettre.exists() else "", mail=mail,
                   cv_url=url("cv.pdf"), cv_ats_url=url("cv_ats.pdf"), lettre_url=url("lettre.pdf"),
                   couleurs=choix | {"palette": palette, "site": infos.get("site") or ""},
                   profil_cv=profil_du_cv(dossier, infos))


@app.put("/api/dossiers/<id_>/profil-cv")
def dossier_profil_cv(id_):
    resultat = changer_profil(_dossier(id_), str(corps().get("texte", "")))
    return jsonify(profil_cv=resultat, message="Texte du profil enregistré : CV refait.")


@app.get("/api/dossiers/<id_>/entretien")
def dossier_entretien(id_):
    from app import entretien

    return jsonify(entretien=entretien.lire(_dossier(id_)), automatique=automatique.mode_automatique())


@app.post("/api/dossiers/<id_>/entretien")
def dossier_entretien_preparer(id_):
    """Sur ton clic : en automatique, la fiche est faite tout de suite (1 à 3 minutes) ; sinon, la demande à copier."""
    from app import entretien

    dossier = _dossier(id_)
    if automatique.mode_automatique():
        return jsonify(entretien=entretien.preparer(dossier), consigne=None)
    return jsonify(entretien=None, consigne=entretien.consigne_copier_coller(dossier))


@app.put("/api/dossiers/<id_>/couleurs")
def dossier_couleurs(id_):
    d = corps()
    choix = changer_couleurs(_dossier(id_), primaire=d.get("primaire", ""), secondaire=d.get("secondaire", ""),
                             site=d.get("site") or "", reinitialiser=bool(d.get("reinitialiser")),
                             depuis_site=bool(d.get("depuis_site")))
    return jsonify(couleurs=choix, message="Couleurs appliquées : CV et lettre refaits.")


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


@app.post("/api/dossiers/<id_>/exporter")
def dossier_exporter(id_):
    destination, noms = exporter_pdf(_dossier(id_))
    return jsonify(dossier=str(destination), fichiers=noms,
                   message=f"{len(noms)} PDF dans {destination.parent.name}/{destination.name} : joins-les à ton mail, "
                           "puis supprime cette copie.")


@app.post("/api/dossiers/<id_>/fusionner")
def dossier_fusionner(id_):
    destination, noms = exporter_fusion(_dossier(id_))
    montrer(destination)  # tu vois tout de suite les deux fichiers, prêts pour un formulaire de candidature
    ats = ", et le CV ATS à part" if len(noms) > 1 else ""
    return jsonify(dossier=str(destination), fichiers=noms,
                   message=f"CV et lettre en un seul PDF{ats}, dans {destination.parent.name}/{destination.name} "
                           "(le dossier s'ouvre). Supprime cette copie après l'envoi.")


@app.get("/api/dossiers/<id_>/mailto")
def dossier_mailto(id_):
    dossier = _dossier(id_)
    if not fichier(dossier, "mail.txt").exists():
        raise ValueError("Pas encore de mail : génère-le d'abord.")
    automatique.remarquer_ouverture_mail(dossier)
    return jsonify(lien=lien_mailto(dossier))


@app.put("/api/dossiers/<id_>/nom")
def dossier_nom(id_):
    d = corps()
    renommer(_dossier(id_), str(d.get("entreprise", "")), str(d.get("poste", "")))
    return jsonify(ok=True)


@app.post("/api/dossiers/<id_>/statut")
def dossier_statut(id_):
    nouveau = corps().get("statut", "")
    if nouveau not in STATUTS_CHOISIS:
        raise ValueError(f"Statut inconnu : {nouveau}")
    dossier = _dossier(id_)
    marquer(dossier, nouveau)
    if nouveau == "envoye":  # ligne ajoutée au suivi, pour t'éviter de la saisir
        suivi.ajouter_depuis_dossier(dossier)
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
    reglages = Reglages.model_validate(charger_reglages().model_dump() | corps())  # garde ce que l'écran n'envoie pas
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


# --- Première utilisation et imports (LinkedIn, GitHub) dans le brouillon du profil ----------

def _message_import(compte: dict, source: str) -> str:
    if not compte:
        return f"{source} : rien de nouveau, tout est déjà dans ton profil."
    detail = ", ".join(f"{n} {rubrique}" for rubrique, n in compte.items())
    return f"{source} : {detail} ajouté(s) au brouillon. Relis-le dans « Mon profil » avant d'enregistrer."


@app.get("/api/accueil")
def accueil_get():
    from app import imports

    return jsonify(afficher=imports.accueil_a_afficher())


@app.post("/api/accueil/fini")
def accueil_fini():
    from app import imports

    imports.accueil_fini()
    return jsonify(ok=True)


@app.post("/api/import/linkedin")
def import_linkedin():
    from app import imports

    archive = request.files.get("fichier")
    if archive is None:
        raise ValueError("Choisis l'archive .zip téléchargée depuis LinkedIn.")
    compte = imports.importer_linkedin(archive.read())
    return jsonify(ok=True, ajouts=compte, message=_message_import(compte, "LinkedIn"))


@app.post("/api/import/github")
def import_github():
    from app import imports

    compte = imports.importer_github(str(corps().get("utilisateur", "")))
    return jsonify(ok=True, ajouts=compte, message=_message_import(compte, "GitHub"))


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
    verifier_config(config)  # rien n'est enregistré si l'IA choisie n'est pas utilisable
    enregistrer_ia(config)
    if cle:
        enregistrer_cle(config.fournisseur, cle)
    return jsonify(etat(config))


@app.post("/api/ia/tester")
def ia_tester():
    """Teste ta saisie telle qu'elle est (si elle est envoyée), SANS l'enregistrer : seul « Enregistrer » enregistre."""
    d = {k: v for k, v in corps().items() if k in ConfigIA.model_fields}
    return jsonify(ok=True, message=tester(ConfigIA.model_validate(charger_ia().model_dump() | d) if d else None))


# --- Configuration en un bouton ---------------------------------------------------------

@app.get("/api/configuration")
def configuration_get():
    from app import configuration

    return jsonify(configuration.etat())


@app.put("/api/configuration/cle-lba")
def configuration_cle():
    from app import configuration

    return jsonify(ok=True, message=configuration.enregistrer_cle_lba(str(corps().get("cle", ""))))


@app.get("/api/profil")
def profil_get():
    from app import configuration, profil_assistant

    return jsonify(profil=profil_assistant.lire(), manques=configuration.manques_du_profil(),
                   brouillon=profil_assistant.brouillon_enregistre())


@app.put("/api/profil")
def profil_put():
    from app import configuration, profil_assistant

    profil_assistant.enregistrer(corps().get("profil") or {})
    return jsonify(ok=True, manques=configuration.manques_du_profil())


@app.post("/api/profil/brouillon")
def profil_brouillon():
    """Brouillon à relire, préparé par l'IA depuis le CV et/ou le questionnaire. Rien n'est enregistré ici."""
    from app import profil_assistant

    if automatique.mode_automatique():
        return jsonify(brouillon=profil_assistant.brouillon_automatique(), consigne=None)
    profil_assistant.sources_du_brouillon()  # erreur claire s'il n'y a ni CV ni questionnaire
    return jsonify(brouillon=None, consigne=profil_assistant.consigne_copier_coller())


# --- Sources d'offres et pages carrières ---------------------------------------------------

@app.get("/api/sources")
def sources_get():
    from app import configuration

    return jsonify(configuration.sources())


@app.put("/api/sources/<id_>")
def source_put(id_):
    from app import configuration

    donnees, message = corps(), "Enregistré."
    if donnees.get("cles"):
        message = configuration.enregistrer_cles(id_, donnees["cles"])
    if "actif" in donnees:
        configuration.activer_source(id_, bool(donnees["actif"]))
    return jsonify(ok=True, message=message, sources=configuration.sources())


@app.get("/api/carrieres")
def carrieres_get():
    from app.sources import carrieres

    return jsonify(carrieres.lister())


@app.post("/api/carrieres")
def carrieres_post():
    from app.sources import carrieres

    donnees = corps()
    entree = carrieres.ajouter(str(donnees.get("lien", "")), str(donnees.get("nom", "")))
    return jsonify(ok=True, entreprise=entree,
                   message=f"{entree['nom']} suivie ({carrieres.OUTILS[entree['outil']]}) : "
                           f"{entree['offres']} offre(s) publiée(s) en ce moment, triées à la prochaine recherche.")


@app.delete("/api/carrieres/<path:id_>")
def carrieres_delete(id_):
    from app.sources import carrieres

    carrieres.supprimer(id_)
    return jsonify(ok=True)


@app.get("/api/modeles-cv")
def modeles_cv():
    from app.cv_modele import MODELES_CV

    choisi = charger_reglages().modele_cv
    return jsonify([{"id": i, "nom": nom, "choisi": i == choisi, "apercu_url": f"{request.host_url}api/modeles-cv/{i}/apercu"}
                    for i, nom in MODELES_CV.items()])


@app.get("/api/modeles-cv/<id_>/apercu")
def modele_cv_apercu(id_):
    from app import cv_modele
    from app.profil import DONNEES

    chemin = DONNEES / "apercus" / f"{id_}.pdf"
    with securite.sortie_chiffree(chemin) as pdf:  # ton vrai profil : chiffré comme tes CV
        cv_modele.apercu(id_, pdf)
    return _pdf(chemin)


@app.put("/api/modele-cv")
def modele_cv_choisir():
    from app.cv_modele import MODELES_CV

    choix = corps().get("id", "")
    if choix not in MODELES_CV:
        raise ValueError(f"Modèle inconnu : {choix}")
    enregistrer_reglages(charger_reglages().model_copy(update={"modele_cv": choix}))
    return jsonify(ok=True)


# --- Sécurité des données ------------------------------------------------------

@app.get("/api/securite")
def securite_bilan():
    return jsonify(securite.bilan())


@app.post("/api/securite/sauvegarde")
def securite_sauvegarde():
    archive = securite.creer_sauvegarde()
    return jsonify(message=f"Sauvegarde chiffrée créée : sauvegardes/{archive.name}", bilan=securite.bilan())


@app.post("/api/securite/cle-de-secours")
def securite_cle():
    return jsonify(cle=securite.cle_de_secours())


def lancer(port: int = 8000, ouvrir: bool = True) -> None:
    from app.profil import CHEMIN_PROFIL, preparer_profil_vierge

    for message in securite.preparer():
        print(message)
    if deplaces := projets.migrer_du_profil():
        print(f"{deplaces} projet(s) rangé(s) dans mes_projets/ (un fichier chiffré par projet)")
    if preparer_profil_vierge():  # premier lancement chez un nouvel utilisateur
        print(f"Bienvenue ! Un profil à remplir a été créé : {CHEMIN_PROFIL}")
    if ouvrir:
        import threading
        import webbrowser

        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, threaded=True)
