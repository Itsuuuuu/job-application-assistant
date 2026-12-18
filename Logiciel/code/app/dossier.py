"""Un dossier de candidature par offre, de la préparation aux documents (Mode A).

Ce sont ces fonctions que l'interface appelle (voir le tableau du README).
"""

import re
import time
import unicodedata
from urllib.parse import quote
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from app.cv import Contenu, construire_cv, rendre_cv_ats, rendre_cv_humain, rendre_lettre
from app.couverture import bilan as bilan_couverture, bloc_mentions, sans_mentions, texte_du_cv
from app.memoire import Memoire
from app.offres import lien_web
from app.profil import MARQUEURS, RACINE, Profil, charger_profil, textes_du_profil
from app.recherche import ParametresRecherche, charger_parametres
from app.securite import ecrire_texte, lire_octets, lire_texte, sortie_chiffree

RACINE_CANDIDATURES = RACINE / "mes_cv"  # les deux sous-dossiers ci-dessous
EXPORT = Path.home() / "Downloads"  # où « Exporter les PDF » dépose une copie en clair, pour l'envoyer toi-même
OFFRES = "candidatures"  # une candidature par offre gardée
SPONTANEES = "candidatures_spontanees"  # une par entreprise démarchée sans offre

# Dans chaque dossier de candidature, seuls les documents à envoyer sont visibles ;
# tout le reste (offre, choix de Claude, fiche…) va dans le sous-dossier caché .travail.
TRAVAIL = ".travail"
PUBLICS = {"cv.pdf", "cv_ats.pdf", "lettre.pdf", "mail.txt"}


def fichier(dossier: Path, nom: str) -> Path:
    dossier = Path(dossier)
    return dossier / nom if nom in PUBLICS else dossier / TRAVAIL / nom
POSTE_SPONTANE = "Candidature spontanée en alternance"
CONSIGNE = "code/app/consigne_redaction.md"

# Formules creuses (consigne de rédaction, « Style ») : signalées, jamais corrigées à ta place.
FORMULES_CREUSES = ["dynamique", "motivé", "motivée", "passionné", "passionnée", "rigoureux", "rigoureuse", "polyvalent",
                    "polyvalente", "je me permets", "n'hésitez pas", "prestigieuse", "leader", "véritable", "challenge",
                    "valeur ajoutée", "force de proposition", "au sein de votre structure", "je suis convaincu",
                    "je suis convaincue", "fort de", "forte de", "depuis toujours",
                    # tournures d'IA relevées dans de vraies lettres
                    "illustre ma capacité", "me semble précieuse", "m'a confronté", "m'a confrontée", "au cœur de",
                    "correspond directement", "correspond exactement à", "recoupe directement", "une démarche proche de"]
# Tics d'écriture d'IA (relevés par Wikipédia, « Signs of AI writing », décembre 2026 ; ajoutés le 2026-12-16 à la
# demande de l'utilisateur). Tournures : signalées dès la première. Mots : seulement à partir de deux, car un mot isolé
# n'est pas grave (« renforcer la sécurité » est normal) ; c'est l'accumulation qui trahit le texte.
TICS_TOURNURES = [r"non seulement\b.*\bmais (?:aussi|également)", r"il ne s'agit pas (?:seulement |simplement )?de",
                  r"\bs'inscri(?:t|vent|re) dans", r"jou(?:e|er|ent) un rôle (?:clé|central|déterminant|essentiel|majeur)",
                  r"témoigne(?:nt)? de", r"met(?:tre|tent)? en lumière", r"au carrefour de", r"en constante évolution",
                  r"\ben somme\b", r"\ben définitive\b", r"\bau final\b", r"plong(?:er|e) au cœur",
                  r"riche tapisserie", r"\bincontournables?\b", r"\bcrucia(?:l|le|ux|les)\b", r"\bfascinante?s?\b"]
TICS_MOTS = ["essentiel", "essentielle", "essentiels", "essentielles", "souligne", "soulignent", "favoriser", "favorise",
             "renforcer", "renforce", "paysage", "précieux", "précieuse", "enrichissant", "enrichissante"]
PIECES_JOINTES = "CV et lettre de motivation (un seul PDF), CV ATS"  # pieces_jointes()
MOTS_MINI_LETTRE = 220  # corps de la lettre : 220 à 250 mots visés, jamais plus de 270 (règles du 2026-12-16)
CORPS_LETTRE = (MOTS_MINI_LETTRE, 270)
# Règles du 2026-12-16 (lettre et mail), contrôlées par le code avant que tu relises
OUTILS_IA = ["claude", "chatgpt", "gpt", "copilot", "gemini", "mistral", "openai", "anthropic", "llm"]
TREMPLIN = ["tremplin", "ensuite rejoindre", "rejoindre la partie", "un autre service"]
ENFANCE = ["j'ai grandi", "enfance", "quand j'étais petit", "depuis tout jeune", "gameboy", "game boy",
           "consoles portables"]
SOURCES_ANGLAIS = r"(?<!\w)(vo|vost|vostfr|séries?|films?|jeux? vidéo)(?!\w)"
MOTS_PAR_PHRASE = 35  # au-delà, la phrase est signalée comme trop longue
CORPS_MAIL = (90, 130)  # mail : 90 à 130 mots entre la formule d'appel et la politesse (règles du 2026-12-16, n° 9)
DOMAINE_SPONTANEE = "systèmes, réseaux et infrastructures"  # objet d'une spontanée sans poste précis
MAIL_VAGUE = [r"à défaut", r"ou (?:un |en )?stage", r"métiers du numérique"]

# Technos à surveiller dans la lettre. Volontairement court : on l'allonge quand une offre l'exige.
TECHNOS = ["angular", "react", "vue", "javascript", "typescript", ".net", "c#", "java", "php", "node",
           "aws", "azure", "gcp", "docker", "kubernetes", "sql", "python", "linux", "windows", "ansible",
           "terraform", "git", "cisco", "active directory", "gpo", "spring", "django", "flask"]


def _compter(mot: str, texte: str) -> int:
    return len(re.findall(rf"(?<!\w){re.escape(mot)}(?!\w)", texte))


def _slug(texte: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")[:40]


def detecter_angles(texte_offre: str, profil: Profil) -> list[str]:
    """Orientations du profil (recherche.angles) dont les mots-clés reviennent le plus dans l'offre. 0 token.

    Garde celles qui atteignent au moins la moitié du meilleur score, la plus présente d'abord (elle donne l'intérêt
    écrit dans le CV) ; aucun mot trouvé : toutes, dans l'ordre du profil (la première est l'orientation par défaut).
    """
    texte = texte_offre.lower()
    scores = {a.id: sum(_compter(m, texte) for m in a.mots) for a in profil.recherche.angles}
    if not scores or max(scores.values()) == 0:
        return list(scores)
    meilleur = max(scores.values())
    return sorted((a for a, s in scores.items() if s * 2 >= meilleur), key=lambda a: -scores[a])


def motivations_des(profil: Profil, angles: list[str]) -> list[str]:
    """Les motivations écrites par le candidat pour ces orientations (aucune : la lettre n'en prête aucune)."""
    return [m for a in profil.recherche.angles if a.id in angles for m in a.motivations]


def extraits_profil(profil: Profil, angles: list[str], disponibilite: str = "", texte_offre: str = "") -> dict:
    """Seulement ce qui sert à rédiger pour ces angles. Pas de coordonnées : le CV les ajoute lui-même.

    Projets : ceux des bons angles, puis les plus proches de l'offre (mots partagés, 0 token), 6 au plus.

    La disponibilité vient des paramètres de la dernière recherche, pas du profil.
    """
    r = profil.recherche
    experiences = []
    for e in profil.experiences:
        if not e.dans_cv:
            continue
        item = {"id": e.id, "titre": e.titre, "periode": e.periode}
        if e.confidentiel:
            item["confidentiel"] = True
        if e.missions_connues:
            item["missions"] = e.missions_connues
        if e.pertinence != "normale":
            item["pertinence"] = e.pertinence
        experiences.append(item)

    from app import projets as _projets

    candidats = [p for p in profil.projets if not angles or not p.angles or set(p.angles) & set(angles)]
    projets = []
    for p in _projets.pertinents(candidats, texte_offre) if texte_offre else candidats:
        if "(en cours)" in p.nom:  # choisi pour le CV seulement : sans ses faits, aucune lettre ne peut les prétendre faits
            projets.append({"id": p.id, "nom": p.nom, "cv_seulement": True, "sujet": p.faits[0] if p.faits else ""})
            continue
        item = {"id": p.id, "nom": p.nom, "faits": p.faits}
        if p.technos:
            item["technos"] = p.technos
        if p.travail_en_equipe:
            item["travail_en_equipe"] = True
            item["ma_part"] = p.ma_part or "A_COMPLETER"
        projets.append(item)

    ident = profil.identite
    motivations = motivations_des(profil, angles)
    return {
        "angles": angles,
        # Plus d'« accroche » imposée (règles du 2026-12-16 : l'accroche est concrète, jamais une anecdote) :
        # l'IA choisit parmi les motivations celles qui respectent la consigne.
        **({"motivations": motivations} if motivations else {}),
        # Centre d'intérêt de l'orientation : une contribution au poste, jamais un filtre (consigne, règle 23)
        **({"interet": i} if (i := next((a.interet for a in r.angles if a.id in angles and a.interet), "")) else {}),
        **({"style": profil.style} if profil.style else {}),
        # Pour signer et situer le candidat. Téléphone et mail restent hors des extraits : le CV les ajoute lui-même.
        "candidat": {"nom": ident.nom, "ville": ident.ville, "permis_vehicule": ident.permis_vehicule},
        "recherche": {
            "types_contrat": r.types_contrat,
            "disponibilite": disponibilite.strip() or "A_COMPLETER",
            "rythme_alternance": r.rythme_alternance,
        },
        "formation": [f.model_dump(include={"diplome", "ecole", "periode", "specialite", "statut"}, exclude_none=True)
                      for f in profil.formation],
        "experiences": experiences,
        "projets": projets,
        "competences": profil.competences,
        "langues": [f"{l.langue} : {l.niveau}" for l in profil.langues],
        "softskills": profil.softskills,
    }


def deviner_contrat(texte_offre: str, poste: str = "") -> str:
    """alternance / stage / cdi d'après l'intitulé puis le texte de l'offre (0 token). Par défaut : alternance."""
    for texte in (poste, texte_offre):
        bas = texte.lower()
        for contrat, mots in (("alternance", ("alternance", "apprentissage", "alternant")), ("stage", ("stage", "stagiaire")),
                              ("cdi", ("cdi",))):
            if any(_compter(m, bas) for m in mots):
                return contrat
    return "alternance"


def _ecrire_yaml(chemin: Path, donnees) -> None:
    ecrire_texte(chemin, yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=120))


def preparer_dossier(texte_offre: str, entreprise: str, poste: str, lien: str = "",
                     racine: Path | None = None, profil: Profil | None = None,
                     parametres: ParametresRecherche | None = None) -> Path:
    """Crée le dossier de l'offre avec offre.txt, infos.yaml et extraits_profil.yaml.

    La disponibilité est reprise de la dernière recherche. Sans recherche lancée, elle reste à compléter.
    """
    profil = profil or charger_profil()
    parametres = parametres or charger_parametres()
    disponibilite = parametres.disponibilite if parametres else ""
    racine = Path(racine or RACINE_CANDIDATURES / OFFRES)  # lu à l'appel : les tests peuvent le rediriger
    dossier = racine / f"{date.today().isoformat()}_{_slug(entreprise)}_{_slug(poste)}"
    if dossier.exists():
        raise FileExistsError(f"Ce dossier existe déjà : {dossier.name}")
    (dossier / TRAVAIL).mkdir(parents=True)
    ecrire_texte(fichier(dossier, "offre.txt"), texte_offre.strip() + "\n")
    infos = {"entreprise": entreprise, "poste": poste, "lien": lien_web(lien), "disponibilite": disponibilite,
             "contrat": deviner_contrat(texte_offre, poste), "date": date.today().isoformat()}
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos)
    _ecrire_yaml(fichier(dossier, "extraits_profil.yaml"), extraits_profil(profil, detecter_angles(texte_offre, profil), disponibilite,
                                                                      texte_offre))
    return dossier


def preparer_candidature_spontanee(id_entreprise: str, racine: Path | None = None,
                                   memoire: Memoire | None = None, profil: Profil | None = None,
                                   parametres: ParametresRecherche | None = None) -> Path:
    """Dossier d'une entreprise gardée dans la liste « candidatures spontanées ».

    offre.txt ne contient que ce que la source sait de l'entreprise : rien n'est inventé ni récupéré ailleurs.
    """
    racine = Path(racine or RACINE_CANDIDATURES / SPONTANEES)
    memoire = memoire or Memoire()
    e = memoire.entreprise(id_entreprise)
    if e is None:
        raise KeyError(f"Entreprise inconnue : {id_entreprise}")
    lignes = [
        "CANDIDATURE SPONTANÉE : aucune offre publiée par cette entreprise.",
        f"Entreprise : {e['nom']}",
        f"Activité : {e['activite'] or 'non précisée'}",
        f"Adresse : {e['adresse']}",
        f"Taille : {e['taille'] or 'non précisée'}",
        f"Site : {e['site'] or 'non précisé'}",
    ]
    if e["poste_vise"]:
        lignes.append(f"Poste visé : {e['poste_vise']}")
    if e["canal"]:
        lignes.append(f"Canal de candidature : {e['canal']}")
    if e["argumentaire"]:
        # Matière pré-écrite (import d'argumentaires). Règle n°1 : elle peut dire quoi mettre en avant, mais tout ce
        # qui concerne le candidat (projets, technos, expériences) ne vient que des extraits du profil.
        lignes += ["", "ARGUMENTAIRE PRÉ-ÉCRIT (sur l'entreprise et l'angle de la candidature) : sers-t'en pour "
                       "l'entreprise, le pôle visé et ce qu'il faut mettre en avant. Une compétence, un projet ou une "
                       "expérience du candidat cité ici mais absent des extraits du profil ne s'écrit pas : signale-le "
                       "dans les écarts.", e["argumentaire"]]
    else:
        lignes.append(f"Recrute régulièrement des alternants dans les métiers recherchés (source : {e['source']}).")
    dossier = preparer_dossier("\n".join(lignes), e["nom"], e["poste_vise"] or POSTE_SPONTANE, e["url"], racine=racine,
                               profil=profil, parametres=parametres)
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    infos |= {"type": "candidature_spontanee", "id_entreprise": id_entreprise}
    if e["canal"]:
        infos["canal"] = e["canal"]  # formulaire ou page carrières : pas de recherche d'adresse (adresses.sans_adresse)
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos)
    return dossier


A_IDENTIFIER = "À identifier"


def preparer_offre_manuelle(titre: str, texte: str, lien: str = "", racine: Path | None = None,
                            profil: Profil | None = None, parametres: ParametresRecherche | None = None) -> Path:
    """Offre ajoutée à la main (lien ou fichier). L'entreprise et le poste écrits dans l'offre sont lus par le code
    (lecture.identifier, 0 token) ; l'IA les vérifie ou les trouve en rédigeant."""
    from app.lecture import identifier

    entreprise, poste = identifier(titre, texte)
    entreprise = entreprise[:80] or A_IDENTIFIER
    poste = (poste or titre or "Offre").strip()[:80]
    try:
        dossier = preparer_dossier(texte, entreprise, poste, lien, racine=racine, profil=profil, parametres=parametres)
    except FileExistsError:
        dossier = preparer_dossier(texte, entreprise, f"{poste} {int(time.time()) % 10000}", lien, racine=racine,
                                   profil=profil, parametres=parametres)
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos | {"a_identifier": True})
    return dossier


def consigne_claude(dossier: Path) -> str:
    """Le message à donner à Claude Code (Mode A) : tout y est recopié, masqué (voir redaction.consigne_copier_coller)."""
    from app.redaction import consigne_copier_coller

    return consigne_copier_coller([dossier])


def entrees_pour_ia(dossier: Path) -> str:
    """offre.txt et extraits_profil.yaml recopiés (ils sont chiffrés sur le disque : l'IA ne les lit jamais elle-même)."""
    lire = lambda nom: lire_texte(fichier(dossier, nom))  # noqa: E731
    return f"=== offre.txt ===\n{lire('offre.txt')}\n\n=== extraits_profil.yaml ===\n{lire('extraits_profil.yaml')}"


def lire_contenu(dossier: Path) -> str:
    """contenu.yaml remis en clair : les repères ([CANDIDAT]…) d'une réponse en copier-coller sont remplacés,
    puis le fichier est rechiffré s'il a été écrit en clair par Claude Code."""
    from app.masque import demasquer, masquer
    from app.securite import est_chiffre

    chemin = fichier(dossier, "contenu.yaml")
    texte = demasquer(lire_texte(chemin), masquer(entrees_pour_ia(dossier))[1])
    if not est_chiffre(chemin):
        ecrire_texte(chemin, texte)
    return texte


def _dans(nom: str) -> str:
    return "dans le mail" if nom == "mail" else f"dans la {nom}"


def verifier_lettre(texte: str, profil: Profil, nom: str = "lettre", max_mots: int = 400, min_mots: int = 0,
                    a_apprendre: list[str] = ()) -> list[str]:
    """Signale ce qu'il faut relire (lettre ou mail). Ne corrige rien : tu gardes le dernier mot."""
    avertissements = [f"À compléter {_dans(nom)} : {m}" for m in re.findall(r"\[[^\]]*\]", texte)]
    avertissements += [f"Marqueur « {m} » présent {_dans(nom)}." for m in MARQUEURS if m in texte]
    bas = texte.lower()
    profil_bas = " ".join(textes_du_profil(profil)).lower()
    en_apprentissage = " ".join(profil.competences.get("en_apprentissage", [])).lower()
    for t in TECHNOS:
        if not _compter(t, bas):
            continue
        if _compter(t, en_apprentissage):
            avertissements.append(f"« {t} » est en apprentissage : vérifie que la {nom} ne le présente pas comme maîtrisé.")
        elif not _compter(t, profil_bas) and not _compter(t, " ".join(a_apprendre).lower()):  # annoncé « à apprendre »
            avertissements.append(f"« {t} » est cité {_dans(nom)} mais absent du profil.")
    creuses = [f for f in FORMULES_CREUSES if _compter(f, bas.replace("’", "'"))]
    if creuses:
        avertissements.append(f"Formule creuse {_dans(nom)} : {', '.join(f'« {f} »' for f in creuses)}. "
                              "Remplace-la par un fait (ce que tu as fait, avec quoi, le résultat).")
    longues = [p for p in re.split(r"(?<=[.!?])\s+", " ".join(texte.split())) if len(p.split()) > MOTS_PAR_PHRASE]
    if longues:
        avertissements.append(f"{len(longues)} phrase(s) de plus de {MOTS_PAR_PHRASE} mots {_dans(nom)} : "
                              f"coupe-la en deux (« {' '.join(longues[0].split()[:8])}… »).")
    if re.search("[–—]", texte):
        avertissements.append(f"Tiret long (— ou –) {_dans(nom)} : il trahit une IA. Mets une virgule ou coupe la phrase.")
    mots = len(texte.split())
    if mots > max_mots:
        avertissements.append(f"{nom.capitalize()} longue : {mots} mots (maximum conseillé : {max_mots}).")
    if mots < min_mots:
        avertissements.append(f"{nom.capitalize()} courte : {mots} mots (minimum conseillé : {min_mots}). Ajoute des détails concrets.")
    return avertissements


MOTIVATION_PRETEE = re.compile(r"\b(?:mon|mes|ma) (?:intérêt|objectif|ambition|rêve|envie|passion|goût|aspiration)s?\b|passionn|fascin|"
                               r"enthousias|m'attire|me tient à cœur", re.I)


LECON_PRETEE = re.compile(r"\bm'(?:a|ont) (?:appris|permis|donné|préparé|amené|formé|sensibilisé|initié)\b", re.I)


def lecons_pretees(texte: str) -> list[str]:
    """« Ce projet m'a appris à… » : une leçon que le profil ne contient pas toujours. Signalée, tu tranches."""
    phrases = re.split(r"(?<=[.!?])\s+", " ".join(texte.replace("’", "'").split()))
    return [f"Est-ce vrai ? L'IA écrit ce qu'une expérience t'a apporté : « {p[:140]} »" for p in phrases if LECON_PRETEE.search(p)]


def verifier_citations(texte: str, profil: Profil, entreprise: str) -> list[str]:
    """La lettre nomme l'entreprise (sinon elle fait générique) et ne s'appuie pas sur un projet « (en cours) »."""
    from app.offres import nom_entreprise, normaliser

    avertissements, lettre = [], normaliser(texte)
    nom = nom_entreprise(entreprise)
    if entreprise != A_IDENTIFIER and nom and nom not in lettre:
        avertissements.append(f"La lettre ne nomme jamais {entreprise} : elle pourrait être envoyée à n'importe qui.")
    for p in profil.projets:
        if "(en cours)" in p.nom and normaliser(p.nom.replace("(en cours)", "")) in lettre:
            avertissements.append(f"La lettre cite « {p.nom} » : vérifie qu'elle ne prétend pas que tu l'as fait ou commencé.")
    return avertissements


AUTRE_CONTRAT = {"stage": r"\balternance\b|\bapprentissage\b|\bcontrat pro", "alternance": r"\bstage\b(?!\s+(?:de|d'|en|à|chez|au|dans))"}


def contrat_de_l_offre(texte: str, infos: dict, nom: str = "lettre") -> list[str]:
    """Offre publiée (décision du 2026-12-18) : on répond au contrat de l'offre, jamais en spontanée, sans proposer
    l'autre contrat (« en priorité une alternance », « à défaut »). Un stage passé (« mon stage chez… ») reste permis."""
    contrat = infos.get("contrat")
    bas = " ".join(texte.lower().replace("\u2019", "'").split())
    a = []
    if re.search(r"candidature spontanée", bas):
        a.append(f"{'Le mail' if nom == 'mail' else 'La lettre'} parle de candidature spontanée, alors que tu réponds à une offre.")
    if contrat in AUTRE_CONTRAT and (re.search(r"à défaut|en priorité", bas)
                                     or re.search(rf"(?:un|une|en|d'un|d'une) (?:{AUTRE_CONTRAT[contrat]})", bas)):
        a.append(f"L'offre est en {contrat} : {'le mail' if nom == 'mail' else 'la lettre'} ne doit pas proposer un autre "
                 "contrat (ni « en priorité », ni « à défaut »).")
    return a


def contrat_oublie(texte: str, profil: Profil, infos: dict, nom: str = "lettre") -> list[str]:
    """Candidature spontanée : la conclusion de la lettre et le début du mail nomment chaque contrat du profil (le
    préféré d'abord). Seulement là : « pendant mon stage à… », plus haut, parle d'un stage passé. Signalé, jamais corrigé."""
    if infos.get("type") != "candidature_spontanee":
        return contrat_de_l_offre(texte, infos, nom)
    from app.cv_modele import contrats_spontanee

    contrats = contrats_spontanee(profil)
    if nom == "mail":  # le mail assume le contrat préféré ; le second n'est proposé que dans la lettre
        contrats = contrats[:1]
    phrases = re.split(r"(?<=[.!?])\s+", " ".join(texte.split()))
    zone = " ".join(phrases[:3] if nom == "mail" else phrases[-6:])  # début du mail / conclusion de la lettre
    manquants = [c for c in contrats if not re.search(rf"\b{c[:4]}", zone, re.I)]  # « stag » : stage, stagiaire
    if not manquants:
        return []
    if nom == "mail":
        return [f"Le mail ne dit pas dès le début que tu cherches : {manquants[0]}."]
    return [f"La lettre ne parle pas de : {', '.join(manquants)}. "
            f"Ta candidature spontanée vise {' en priorité, sinon '.join(contrats)}."]


def corps_lettre(texte: str) -> str:
    """La lettre sans « Madame, Monsieur, » ni la signature (dernière ligne)."""
    lignes = [l for l in texte.strip().splitlines() if l.strip()]
    if lignes and re.match(r"\s*(madame|monsieur|bonjour)", lignes[0], re.I):
        lignes = lignes[1:]
    return "\n".join(lignes[:-1])


def _normal(t: str) -> str:
    from app.offres import normaliser

    return " ".join(normaliser(t).split())


def corps_mail(texte: str, profil: Profil) -> str:
    """Le mail entre « Madame, Monsieur, » et la politesse, sans la signature (nom, téléphone, adresse)."""
    lignes = [l for l in texte.strip().splitlines() if l.strip()]
    if lignes and re.match(r"\s*(madame|monsieur|bonjour)", lignes[0], re.I):
        lignes = lignes[1:]
    signature = {profil.identite.nom.lower(), (profil.identite.telephone or "").lower(), profil.identite.email.lower()}
    while lignes and (lignes[-1].strip().lower() in signature or re.fullmatch(r"\s*cordialement[ ,.]*", lignes[-1], re.I)):
        lignes.pop()
    return "\n".join(lignes)


def objet_mail(infos: dict, profil: Profil) -> str:
    """Objet écrit par le code (règle n° 9) : « Candidature en alternance - <poste> - <nom> » ; spontanée :
    « Candidature spontanée en alternance - systèmes, réseaux et infrastructures - <nom> »."""
    from app.cv_modele import contrats_spontanee

    if infos.get("type") == "candidature_spontanee":
        return f"Candidature spontanée en {contrats_spontanee(profil)[0]} - {DOMAINE_SPONTANEE} - {profil.identite.nom}"
    contrat = infos.get("contrat") or "alternance"
    poste = re.sub(r"\s*\((?:h\s*/\s*f|f\s*/\s*h)\)|\s+(?:h\s*/\s*f|f\s*/\s*h)\b", "", infos.get("poste") or "", flags=re.I)
    poste = re.sub(r"^(?:stage|alternance|apprentissage|cdi)\b\s*[:-]?\s*|\s+en (?:alternance|apprentissage)$", "", poste.strip(), flags=re.I)
    poste = poste[:1].upper() + poste[1:] if poste not in ("", A_IDENTIFIER) else ""
    return " - ".join(filter(None, [f"Candidature en {'CDI' if contrat == 'cdi' else contrat}", poste, profil.identite.nom]))


def signer_mail(corps: str, profil: Profil) -> str:
    """Signature du mail : nom, téléphone et adresse du profil (l'IA ne les voit jamais : identité masquée)."""
    lignes = corps.strip().splitlines()
    while lignes and lignes[-1].strip().lower() in {profil.identite.nom.lower(), (profil.identite.telephone or "").lower(),
                                                    profil.identite.email.lower(), ""}:
        lignes.pop()
    return "\n".join(lignes + [profil.identite.nom, *filter(None, [profil.identite.telephone, profil.identite.email])])


def _poste_nomme(poste: str, texte: str) -> bool:
    """Les mots porteurs de l'intitulé (hors contrat et « H/F ») sont pour l'essentiel dans la lettre."""
    poste = re.sub(r"\b(alternance|alternant|stage|stagiaire|cdi|h\s*/\s*f|f\s*/\s*h)\b", " ", poste.lower())
    mots = [m for m in re.findall(r"[a-zà-ÿ0-9]+", poste) if len(m) > 3]
    return not mots or sum(m in texte for m in mots) >= max(1, round(len(mots) * 0.6))


def controler_lettre(texte: str, profil: Profil, infos: dict, texte_offre: str = "", nom: str = "lettre") -> list[str]:
    """Règles de l'utilisateur du 2026-12-16 : longueur, tirets, poste, disponibilité, rythme, outils d'IA, tremplin,
    anecdote, source de l'anglais, adresse mail. Signalé avant ta relecture (après une correction automatique en mode
    automatique) ; rien n'est envoyé sans toi."""
    a = []
    bas = texte.lower().replace("\u2019", "'")
    corps = corps_lettre(texte) if nom == "lettre" else texte
    le = "Le mail" if nom == "mail" else "La lettre"
    tournures = [m.group(0) for r in TICS_TOURNURES if (m := re.search(r, bas))]
    mots_ia = [m for m in TICS_MOTS if _compter(m, bas)]
    if tournures or len(mots_ia) >= 2:
        a.append(f"Tic d'écriture d'IA {_dans(nom)} : {', '.join(f'« {t} »' for t in tournures + mots_ia)}. "
                 "Dis la chose simplement, avec un fait.")
    if nom == "lettre":
        mots = len(corps.split())
        if not CORPS_LETTRE[0] <= mots <= CORPS_LETTRE[1]:
            a.append(f"Lettre : {mots} mots dans le corps (attendu : 220 à 250, jamais plus de {CORPS_LETTRE[1]}).")
        spontanee = infos.get("type") == "candidature_spontanee"
        if not spontanee and infos.get("poste") and infos["poste"] != A_IDENTIFIER and not _poste_nomme(infos["poste"], bas):
            a.append("La lettre ne nomme pas le poste visé.")
        dispo = re.sub(r"^(dès|des|à partir de|a partir de)\s+", "", (infos.get("disponibilite") or "").strip().lower())
        if dispo and dispo not in bas:
            a.append(f"La lettre ne donne pas ta disponibilité ({infos['disponibilite']}).")
        from app.cv_modele import contrats_spontanee

        contrats = contrats_spontanee(profil) if spontanee else [infos.get("contrat", "alternance")]
        unites = re.findall(r"semaine|jour|mois", profil.recherche.rythme_alternance.lower())
        if "alternance" in contrats and unites and not any(u in bas for u in unites):
            a.append(f"La lettre n'annonce pas le rythme de l'alternance ({profil.recherche.rythme_alternance}).")
        if contrats == ["stage"] and re.search(r"semaines? en entreprise", bas):
            a.append("Stage : la lettre impose un rythme d'alternance, alors qu'il se discute.")
    if nom == "mail":
        mots = len(corps_mail(texte, profil).split())
        if not CORPS_MAIL[0] <= mots <= CORPS_MAIL[1]:
            a.append(f"Mail : {mots} mots (attendu : {CORPS_MAIL[0]} à {CORPS_MAIL[1]}).")
        spontanee = infos.get("type") == "candidature_spontanee"
        if not spontanee and infos.get("poste") and infos["poste"] != A_IDENTIFIER and not _poste_nomme(infos["poste"], bas):
            a.append("Le mail ne nomme pas le poste visé.")
        dispo = re.sub(r"^(dès|des|à partir de|a partir de)\s+", "", (infos.get("disponibilite") or "").strip().lower())
        if dispo and dispo not in bas:
            a.append(f"Le mail ne donne pas le début ({infos['disponibilite']}).")
        from app.cv_modele import contrats_spontanee

        contrat = contrats_spontanee(profil)[0] if spontanee else infos.get("contrat", "alternance")
        unites = re.findall(r"semaine|jour|mois", profil.recherche.rythme_alternance.lower())
        if contrat == "alternance" and unites and not any(u in bas for u in unites):
            a.append(f"Le mail n'annonce pas le rythme de l'alternance ({profil.recherche.rythme_alternance}).")
        entreprise = infos.get("entreprise") or ""
        if entreprise and entreprise != A_IDENTIFIER and _normal(entreprise) not in _normal(texte):
            a.append(f"Le mail ne nomme pas l'entreprise ({entreprise}) : dis une chose propre à elle.")
        if re.search(r"comme (?:le|la|les) vôtres?", bas):
            a.append("Le mail contient une phrase qui irait à n'importe qui (« comme le vôtre ») : parle de cette entreprise.")
        if not re.search(r"pièces? jointes?|ci-joint|\bjoints?\b", bas):
            a.append("Le mail n'annonce pas le CV et la lettre en pièces jointes.")
        vagues = [m.group(0) for r in MAIL_VAGUE if contrat == "alternance" or "stage" not in r
                  if (m := re.search(r, bas))]
        if vagues:
            a.append(f"Le mail dit « {vagues[0]} » : assume l'alternance, le stage n'est proposé que dans la lettre."
                     if contrat == "alternance" else f"Le mail dit « {vagues[0]} » : sois précis.")
    if nom == "lettre" and not re.search(r"agréer|salutations|cordialement|sentiments|respectueusement", bas):
        a.append("La lettre n'a pas de formule de politesse à la fin.")
    if nom == "lettre":  # langue exigée par l'offre (règle 24 : en parler seulement dans ce cas, mais alors en parler)
        oubliees = [l.langue for l in profil.langues if l.langue.lower() != "français"
                    and l.langue.lower() in texte_offre.lower() and l.langue.lower() not in bas]
        if oubliees:
            a.append(f"L'offre demande : {', '.join(oubliees)}. La lettre n'en parle pas : dis ton niveau.")
    tirets = len(re.findall(r"(?:^|\s)-(?=\s)", corps, re.M))
    if tirets > 1:
        a.append(f"{le} contient {tirets} tirets courts comme ponctuation : mets des virgules.")
    if re.search(r"^\s*([*\u2022]|-|\d+[.)])\s", corps, re.M):
        a.append(f"{le} contient une liste à puces : écris des phrases.")
    if "**" in texte or "__" in texte:
        a.append(f"{le} contient du gras.")
    if re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", texte):
        a.append(f"{le} contient un emoji.")
    offre = texte_offre.lower()
    outils = [t for t in OUTILS_IA if _compter(t, bas) and (t == "claude" or not _compter(t, offre))]
    if outils:
        a.append(f"{le} nomme un outil d'IA ({', '.join(outils)}) : parle du sujet, pas de l'outil.")
    if any(t in bas for t in TREMPLIN):
        a.append(f"{le} présente le poste comme un tremplin vers autre chose : retire-le.")
    if any(t in bas for t in ENFANCE):
        a.append(f"{le} contient une anecdote d'enfance : commence par le poste et ce qui te relie à l'offre.")
    if "anglais" in bas and re.search(SOURCES_ANGLAIS, bas):
        a.append(f"{le} cite les films, séries, jeux ou la VO pour ton anglais : dis ton niveau et ta pratique.")
    a += ecole_deformee(texte, profil, le)
    autres = sorted({m for m in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", texte)
                     if m.lower() != profil.identite.email.lower()})
    if autres or "gmail" in profil.identite.email.lower():
        a.append(f"{le} : adresse mail à vérifier ({', '.join(autres) or profil.identite.email}), "
                 "seule ton adresse professionnelle, celle du CV, doit apparaître.")
    return a


def ecole_deformee(texte: str, profil: Profil, le: str = "La lettre") -> list[str]:
    """Une école dont le nom contient ta ville (« 42 Le Havre ») : la ville est masquée avant l'IA, qui l'avait
    remplacée par celle de l'offre (« 42 Paris », 2026-12-18). Signalé si l'école est suivie d'une autre ville."""
    ville = profil.identite.ville
    a = []
    for f in profil.formation:
        if not (f.ecole and ville and ville in f.ecole):
            continue
        base = f.ecole.replace(ville, "").strip(" ,-")
        m = base and re.search(rf"(?<![\w]){re.escape(base)}\s+(?!{re.escape(ville)})([A-ZÀ-Ý][\w'-]+(?: [A-ZÀ-Ý][\w'-]+)?)", texte)
        if m:
            a.append(f"{le} écrit « {m.group(0)} » : ton école est « {f.ecole} ».")
    return a


def motivation_inventee(texte: str, profil: Profil, angles: list[str]) -> list[str]:
    """Règle n°1 : les phrases de la lettre qui prêtent une motivation sans reprendre ce que tu as écrit pour cette
    orientation (au moins deux mots significatifs en commun)."""
    from app.offres import normaliser

    mots = lambda t: {m for m in normaliser(MOTIVATION_PRETEE.sub(" ", t)).split() if len(m) > 4}  # noqa: E731
    interets = [a.interet for a in profil.recherche.angles if a.id in angles and a.interet]  # envoyés aussi à l'IA
    ecrites = mots(" ".join(motivations_des(profil, angles) + interets))
    phrases = re.split(r"(?<=[.!?])\s+", " ".join(texte.replace("’", "'").split()))
    return [f"Motivation que tu n'as pas écrite dans ton profil, à retirer ou à confirmer : « {p[:120]} »"
            for p in phrases if MOTIVATION_PRETEE.search(p) and len(mots(p) & ecrites) < 2]


def verifier_titre(contenu: Contenu, texte_offre: str) -> Contenu:
    """Le titre court proposé par l'IA est ignoré si un de ses mots n'est pas dans l'offre (règle n°1)."""
    from app.offres import normaliser

    if contenu.titre_cv:
        permis = set(normaliser(f"{texte_offre} {contenu.fiche.poste or '' if contenu.fiche else ''}").split())
        if any(len(mot) > 3 and mot not in permis for mot in normaliser(contenu.titre_cv).split()):
            return contenu.model_copy(update={"titre_cv": None})
    return contenu


def _angle(dossier: Path, profil: Profil) -> str:
    extraits = yaml.safe_load(lire_texte(fichier(dossier, "extraits_profil.yaml"))) or {}
    return (extraits.get("angles") or [a.id for a in profil.recherche.angles] or [""])[0]


def profil_du_cv(dossier: Path, infos: dict | None = None, profil: Profil | None = None) -> dict:
    """Le paragraphe « Profil » du CV, pour l'onglet CV : {texte, modifie (écrit par toi)}."""
    from app.cv_modele import paragraphe_profil

    infos = infos or yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    if not fichier(dossier, "contenu.yaml").exists():
        return {"texte": "", "modifie": False}
    profil = profil or charger_profil()
    return {"texte": paragraphe_profil(profil, infos, _angle(dossier, profil)),
            "modifie": bool(infos.get("profil_cv"))}


def changer_profil(dossier: Path, texte: str) -> dict:
    """Ton texte pour le paragraphe « Profil » (vide : retour au texte automatique). Refait le CV."""
    chemin = fichier(dossier, "infos.yaml")
    infos = yaml.safe_load(lire_texte(chemin))
    texte = " ".join((texte or "").split())
    if len(texte) > 600:
        raise ValueError("Texte trop long pour tenir sur une page : 600 caractères au plus.")
    infos.pop("profil_cv", None)
    if texte:
        infos["profil_cv"] = texte
    _ecrire_yaml(chemin, infos)
    generer_documents(dossier, elements=["cv"])
    return profil_du_cv(dossier)


def trouver_emails(texte: str) -> list[str]:
    """Adresses de contact présentes dans l'offre, sans doublon, dans l'ordre."""
    return list(dict.fromkeys(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", texte)))


def ecarts_technos(texte_offre: str, profil: Profil, ecarts_claude: list[str]) -> list[str]:
    """Filet de sécurité : technos de l'offre absentes ou en apprentissage, que Claude n'a pas signalées."""
    offre = texte_offre.lower()
    deja = " ".join(ecarts_claude).lower()
    profil_bas = " ".join(textes_du_profil(profil)).lower()
    en_apprentissage = " ".join(profil.competences.get("en_apprentissage", [])).lower()
    ecarts = []
    for t in TECHNOS:
        if not _compter(t, offre) or _compter(t, deja):
            continue
        if _compter(t, en_apprentissage):
            ecarts.append(f"{t} demandé : en apprentissage seulement (détecté par le code)")
        elif not _compter(t, profil_bas):
            ecarts.append(f"{t} demandé : absent du profil (détecté par le code)")
    return ecarts


def _ecrire_fiche(chemin: Path, infos: dict, contenu: Contenu, ecarts: list[str], contacts: list[str]) -> None:
    """Markdown simple, lu tel quel par l'interface : titres `##`, puces `- `, étiquettes `**Libellé** : valeur`."""
    fiche = contenu.fiche
    spontanee = infos.get("type") == "candidature_spontanee"
    lignes = [
        "## Poste",
        "",
        f"- **Entreprise** : {infos['entreprise']}",
        f"- **Poste** : {infos['poste']}",
        f"- **Lien** : {infos.get('lien') or 'non renseigné'}",
        f"- **Contact** : {', '.join(contacts) if contacts else 'aucune adresse dans l’offre : candidater par le lien'}",
        f"- **Disponibilité** : {infos.get('disponibilite') or 'non renseignée'}",
        f"- **Dossier préparé le** : {infos['date']}",
        "",
        "## Entreprise",
        "",
        f"- {fiche.entreprise}" if fiche else "- Non résumée (contenu.yaml sans section fiche).",
        "",
        "## Missions",
        "",
        *([f"- {m}" for m in fiche.missions] if fiche and fiche.missions
          else ["- Candidature spontanée : aucune mission publiée." if spontanee else "- Non résumées."]),
        "",
        "## Écarts avec mon profil",
        "",
        *([f"- {e}" for e in ecarts] or ["- Aucun écart relevé."]),
    ]
    if contenu.a_apprendre:
        lignes += ["", "## À apprendre (annoncé dans la lettre)", "",
                   *[f"- {a} : la lettre dit que tu vas t'y former. Renseigne-toi avant l'entretien." for a in contenu.a_apprendre]]
    ecrire_texte(chemin, "\n".join(lignes) + "\n")


def _ecrire_couverture(chemin: Path, lignes: list[str], contenu: Contenu) -> None:
    """Ajoute à fiche.md le bilan de couverture de l'offre (refait à chaque génération, avec la fiche)."""
    texte = lire_texte(chemin).rstrip()
    texte += "\n\n## Couverture de l'offre\n\n" + "\n".join(f"- {l}" for l in lignes or ["Aucun point relevé."])
    if contenu.mentions:
        texte += "\n\n## Mentions demandées (fin de la lettre)\n\n" + "\n".join(
            f"- **{m.demande}** : {m.reponse}" for m in contenu.mentions)
    ecrire_texte(chemin, texte + "\n")


def _ecrire_mail(chemin: Path, contenu: Contenu, contacts: list[str], infos: dict | None = None,
                 profil: Profil | None = None) -> None:
    destinataire = contacts[0] if contacts else "[À COMPLÉTER : pas d'adresse dans l'offre, candidater par le lien]"
    objet = objet_mail(infos, profil) if infos and profil else contenu.mail.objet
    corps = signer_mail(contenu.mail.corps, profil) if profil else contenu.mail.corps.strip()
    ecrire_texte(chemin, f"À : {destinataire}\n"
        f"Objet : {objet}\n"
        f"Pièces jointes : {PIECES_JOINTES}\n"
        f"\n{corps}\n")


def lire_mail(dossier: Path) -> tuple[str, str, str]:
    """(destinataire, objet, corps) depuis mail.txt, même modifié à la main."""
    entete, _, corps = lire_texte(fichier(dossier, "mail.txt")).partition("\n\n")
    champs = dict(ligne.split(" : ", 1) for ligne in entete.splitlines() if " : " in ligne)
    return champs.get("À", ""), champs.get("Objet", ""), corps.strip()


def exporter_pdf(dossier: Path) -> tuple[Path, list[str]]:
    """Copie en clair de cv.pdf, cv_ats.pdf et lettre.pdf dans Téléchargements, pour les joindre toi-même à un mail.
    C'est le seul moment où tes documents sortent chiffrés du dossier, et seulement sur ton clic."""
    noms = [n for n in ("cv.pdf", "cv_ats.pdf", "lettre.pdf") if fichier(dossier, n).exists()]
    if not noms:
        raise ValueError("Aucun PDF à exporter : génère d'abord les documents.")
    destination = Path(EXPORT) / Path(dossier).name
    destination.mkdir(parents=True, exist_ok=True)
    for nom in noms:
        (destination / nom).write_bytes(lire_octets(fichier(dossier, nom)))
    chemin = fichier(dossier, "infos.yaml")  # pour demander ensuite « Envoyée ? »
    _ecrire_yaml(chemin, yaml.safe_load(lire_texte(chemin)) | {"export_le": date.today().isoformat()})
    return destination, noms


def pieces_jointes(dossier: Path, nom: str = "") -> list[tuple[str, bytes]]:
    """Ce que reçoit le recruteur (demande de l'utilisateur du 2026-12-16) : le CV puis la lettre dans un seul PDF, et
    le CV ATS à part pour le logiciel de tri de l'entreprise. Mêmes fichiers pour l'envoi groupé et pour le bouton
    « CV + lettre en un PDF »."""
    import io

    from pypdf import PdfReader, PdfWriter

    manquants = [n for n in ("cv.pdf", "lettre.pdf") if not fichier(dossier, n).exists()]
    if manquants:
        raise ValueError(f"Il manque {' et '.join(manquants)} : génère d'abord les documents.")
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    entreprise = infos.get("entreprise") if infos.get("entreprise") not in (None, "", A_IDENTIFIER) else ""
    nettoie = lambda t: re.sub(r"[^\w-]+", "_", t).strip("_")  # noqa: E731
    base = "_".join(filter(None, [nettoie(nom), "{}", nettoie(entreprise)]))
    fusion = PdfWriter()
    for n in ("cv.pdf", "lettre.pdf"):
        for page in PdfReader(io.BytesIO(lire_octets(fichier(dossier, n)))).pages:
            fusion.add_page(page)
    sortie = io.BytesIO()
    fusion.write(sortie)
    pieces = [(base.format("CV_et_lettre") + ".pdf", sortie.getvalue())]
    if fichier(dossier, "cv_ats.pdf").exists():
        pieces.append((base.format("CV_ATS") + ".pdf", lire_octets(fichier(dossier, "cv_ats.pdf"))))
    return pieces


def exporter_fusion(dossier: Path, profil: Profil | None = None) -> tuple[Path, list[str]]:
    """Un seul PDF « CV + lettre » pour le recruteur, et le CV ATS à part (lu par le logiciel de tri de l'entreprise),
    en clair dans Téléchargements, sur ton clic seulement, comme « Exporter les PDF »."""
    pieces = pieces_jointes(dossier, (profil or charger_profil()).identite.nom)
    destination = Path(EXPORT) / Path(dossier).name
    destination.mkdir(parents=True, exist_ok=True)
    for nom, octets in pieces:
        (destination / nom).write_bytes(octets)
    chemin = fichier(dossier, "infos.yaml")
    _ecrire_yaml(chemin, yaml.safe_load(lire_texte(chemin)) | {"export_le": date.today().isoformat()})
    return destination, [nom for nom, _ in pieces]


def montrer(chemin: Path) -> None:
    """Ouvre le dossier dans le Finder (l'Explorateur sous Windows, le gestionnaire de fichiers sous Linux), pour voir
    tout de suite les fichiers téléchargés. Sans effet si le système ne sait pas l'ouvrir."""
    import subprocess
    import sys

    commande = {"darwin": "open", "win32": "explorer"}.get(sys.platform, "xdg-open")
    try:
        subprocess.Popen([commande, str(chemin)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def lien_mailto(dossier: Path) -> str:
    """Ouvre la messagerie avec le mail pré-rempli. Rien n'est envoyé : c'est toi qui cliques sur Envoyer.

    Un lien mailto ne peut pas joindre de fichiers : cv.pdf et lettre.pdf sont à joindre à la main.
    """
    destinataire, objet, corps = lire_mail(dossier)
    if destinataire.startswith("["):
        destinataire = ""
    return f"mailto:{quote(destinataire, safe='@')}?subject={quote(objet)}&body={quote(corps)}"


@dataclass
class Resultat:
    fichiers: list[Path] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)


ELEMENTS = ("cv", "cvats", "lettre", "mail")


def generer_documents(dossier: Path, profil: Profil | None = None, elements: list[str] | None = None) -> Resultat:
    """Crée les documents demandés à partir de contenu.yaml (tous si `elements` est vide).

    elements : "cv" (cv.pdf), "cvats" (cv_ats.pdf), "lettre" (lettre.md + lettre.pdf), "mail" (mail.txt).
    lettre.md et mail.txt déjà présents ne sont jamais écrasés : ils ont peut-être été modifiés à la main.
    lettre.pdf est refaite depuis lettre.md, pour suivre tes modifications. fiche.md est toujours refaite.
    """
    dossier = Path(dossier)
    elements = set(elements or ELEMENTS)
    inconnus = elements - set(ELEMENTS)
    if inconnus:
        raise ValueError(f"Éléments inconnus : {', '.join(sorted(inconnus))} (cv, cvats, lettre, mail)")
    if not fichier(dossier, "contenu.yaml").exists():
        raise ValueError("Claude n'a pas encore rédigé ce dossier : rien à générer.")
    profil = profil or charger_profil()
    contenu = Contenu.model_validate(yaml.safe_load(lire_contenu(dossier)))
    infos = yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    if infos.get("a_identifier") and contenu.fiche:  # offre ajoutée à la main : Claude a trouvé l'entreprise et le poste
        trouve = lambda v: v if v and v.strip() != A_IDENTIFIER else None  # noqa: E731
        infos["entreprise"] = trouve(contenu.fiche.nom_entreprise) or infos["entreprise"]
        infos["poste"] = trouve(contenu.fiche.poste) or infos["poste"]
        infos.pop("a_identifier")

    texte_offre = lire_texte(fichier(dossier, "offre.txt"))
    _chercher_couleurs(infos, contenu, texte_offre)
    contenu = verifier_titre(contenu, texte_offre)
    if infos.get("type") == "candidature_spontanee":  # CV ATS : même intitulé que le CV (contrats du profil)
        from app.cv_modele import contrats_spontanee, titre_vise

        cv = construire_cv(profil, contenu, titre_vise(infos, contrats=contrats_spontanee(profil)))
    else:
        cv = construire_cv(profil, contenu, infos["poste"])  # valide les identifiants même sans PDF demandé
    fichiers = []
    avertissements_cv = []
    if "cv" in elements:
        avertissements_cv = _rendre_cv(profil, contenu, infos, cv, dossier)
        fichiers.append(fichier(dossier, "cv.pdf"))
    if "cvats" in elements:
        with sortie_chiffree(fichier(dossier, "cv_ats.pdf")) as pdf:
            rendre_cv_ats(cv, pdf)
        fichiers.append(fichier(dossier, "cv_ats.pdf"))

    lettre = fichier(dossier, "lettre.md")
    if "lettre" in elements:
        if not lettre.exists():
            ecrire_texte(lettre, contenu.lettre.strip() + bloc_mentions(contenu) + "\n")
        _rendre_lettre(dossier, lire_texte(lettre), profil, infos, contenu)
        fichiers += [lettre, fichier(dossier, "lettre.pdf")]

    contacts = trouver_emails(texte_offre)
    ecarts = contenu.ecarts + ecarts_technos(texte_offre, profil, contenu.ecarts)
    _ecrire_fiche(fichier(dossier, "fiche.md"), infos, contenu, ecarts, contacts)
    fichiers.append(fichier(dossier, "fiche.md"))

    avertissements = [f"Écart : {e}" for e in ecarts]
    avertissements += cv.avertissements + avertissements_cv
    if lettre.exists():
        texte_lettre = lire_texte(lettre)
        if contenu.couverture or contenu.mentions:  # décision du 2026-12-18 : chaque point de l'offre est vérifié
            lignes, alertes = bilan_couverture(contenu, profil, texte_du_cv(cv, contenu.titre_cv or ""), texte_lettre)
            avertissements += alertes
            _ecrire_couverture(fichier(dossier, "fiche.md"), lignes, contenu)
        lettre_seule = sans_mentions(texte_lettre)  # le bloc des mentions n'est ni compté ni contrôlé comme du texte
        # longueur : comptée sur le corps par controler_lettre
        avertissements += verifier_lettre(lettre_seule, profil, max_mots=10**6, a_apprendre=contenu.a_apprendre)
        avertissements += controler_lettre(lettre_seule, profil, infos, texte_offre)
        if contenu.a_apprendre:
            avertissements.append(f"La lettre annonce que tu vas te former à : {', '.join(contenu.a_apprendre)}. "
                                  "Vérifie que tu es d'accord, et renseigne-toi avant l'entretien.")
        extraits = yaml.safe_load(lire_texte(fichier(dossier, "extraits_profil.yaml"))) or {}
        avertissements += motivation_inventee(lettre_seule, profil, extraits.get("angles") or [])
        avertissements += lecons_pretees(lettre_seule) + verifier_citations(lettre_seule, profil, infos["entreprise"])
        avertissements += contrat_oublie(lettre_seule, profil, infos)

    mail = fichier(dossier, "mail.txt")
    if "mail" in elements and not mail.exists() and contenu.mail:
        _ecrire_mail(mail, contenu, contacts, infos, profil)
    if mail.exists():
        if "mail" in elements:
            fichiers.append(mail)
        destinataire, _, corps = lire_mail(dossier)
        avertissements += verifier_lettre(corps, profil, nom="mail", max_mots=180) + contrat_oublie(corps, profil, infos, "mail")
        avertissements += controler_lettre(corps, profil, infos, texte_offre, "mail")
        if destinataire.startswith("["):
            avertissements.append("Mail : aucune adresse dans l'offre, candidater par le lien.")
    for section in ("fiche", "mail"):
        if getattr(contenu, section) is None:
            avertissements.append(f"contenu.yaml sans section « {section} » : demande à Claude de la compléter.")
    if "genere_le" not in infos:  # première génération : sert à détecter tes modifications ensuite
        infos["genere_le"] = time.time()
        Memoire().noter("dossiers_generes", 1)
    _ecrire_yaml(fichier(dossier, "infos.yaml"), infos)
    return Resultat(fichiers=fichiers, avertissements=avertissements)


def _site_connu(dossier: Path, infos: dict) -> str | None:
    """Le site officiel déjà connu pour ce dossier (0 token, rien n'est deviné) : donné par toi, par l'IA en rédigeant,
    trouvé dans la fiche Entretien, ou écrit dans l'offre."""
    from app import charte, entretien

    sites = [infos.get("site")]
    if fichier(dossier, "contenu.yaml").exists():
        sites.append(Contenu.model_validate(yaml.safe_load(lire_contenu(dossier))).site_entreprise)
    try:
        sites.append(((entretien.lire(dossier) or {}).get("fiche") or {}).get("site_officiel"))
    except ValueError:  # fiche Entretien illisible : elle ne doit pas empêcher de changer les couleurs
        pass
    sites.append(charte.site_dans_le_texte(lire_texte(fichier(dossier, "offre.txt"))))
    return next((s for s in sites if s and charte.est_site_valide(s)), None)


def _chercher_couleurs(infos: dict, contenu: Contenu, texte_offre: str) -> None:
    """Une seule fois par dossier, du plus fiable au moins fiable : le logo officiel de l'entreprise, la couleur que l'IA
    connaît avec certitude, sinon son site officiel (parfois bruité : boutons, bannières). Gardées dans infos.yaml ;
    tu peux les changer dans l'onglet CV."""
    from app import charte

    if infos.get("couleurs") or infos.get("couleurs_essayees"):
        return
    site = next((s for s in (infos.get("site"), contenu.site_entreprise, charte.site_dans_le_texte(texte_offre))
                 if s and charte.est_site_valide(s)), None)
    if site:
        infos["site"] = site
    primaire, secondaire, source = *_couleurs_logo(infos), LOGO
    if not primaire and site and not contenu.couleur_marque:
        (primaire, secondaire), source = charte.lire_couleurs(site), f"site {site}"
        if not primaire:
            infos["couleurs_essayees"] = site  # rien de net : on ne relit pas le site à chaque génération
    if primaire:
        infos["couleurs"] = {"primaire": primaire, "secondaire": secondaire, "source": source}


LOGO = "logo officiel (Wikidata)"


def _couleurs_logo(infos: dict) -> tuple[str | None, str | None]:
    from app import charte

    if infos.get("entreprise") in (None, "", A_IDENTIFIER):
        return None, None
    return charte.couleurs_du_logo(infos["entreprise"], str(infos.get("siren") or ""))


def couleurs(dossier: Path, infos: dict | None = None, contenu: Contenu | None = None) -> tuple[dict, dict]:
    """(palette du gabarit, résumé pour l'interface) du dossier."""
    from app.charte import couleurs_du_dossier

    infos = infos or yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    if contenu is None and fichier(dossier, "contenu.yaml").exists():
        contenu = Contenu.model_validate(yaml.safe_load(lire_contenu(dossier)))
    return couleurs_du_dossier(infos, contenu.couleur_marque if contenu else None)


def changer_couleurs(dossier: Path, primaire: str = "", secondaire: str = "", site: str = "",
                     reinitialiser: bool = False, depuis_site: bool = False) -> dict:
    """Tes couleurs (dernier mot), celles d'un site officiel, ou retour au modèle. Refait le CV et la lettre.

    `depuis_site` sans adresse (bouton « Couleurs de l'entreprise », champ vide) : le logo officiel, sinon le site connu."""
    from app import charte

    chemin = fichier(dossier, "infos.yaml")
    infos = yaml.safe_load(lire_texte(chemin))
    if reinitialiser:
        for cle in ("couleurs", "couleurs_essayees"):
            infos.pop(cle, None)
        infos["couleurs_essayees"] = infos.get("site") or "aucun"  # ne pas relire le site tout de suite
    elif site.strip() or depuis_site:
        site = site.strip()
        primaire, secondaire, source = (None, None, "") if site else (*_couleurs_logo(infos), LOGO)
        if not primaire:
            site = site or _site_connu(dossier, infos)
            if not site:
                raise ValueError("Ni logo officiel ni site connu pour cette entreprise : colle l'adresse de son site.")
            if not site.startswith("http"):
                site = "https://" + site
            if not charte.est_site_valide(site):
                raise ValueError("Donne l'adresse du site officiel de l'entreprise (pas un site d'annonces).")
            (primaire, secondaire), source = charte.lire_couleurs(site), f"site {site}"
            if not primaire:
                raise ValueError("Aucune couleur nette trouvée sur ce site (ou site injoignable) : choisis-les toi-même.")
            infos["site"] = site
        infos["couleurs"] = {"primaire": primaire, "secondaire": secondaire, "source": source}
    else:
        couleur = re.compile(r"^#[0-9A-Fa-f]{6}$")
        if not couleur.match(primaire or "") or (secondaire and not couleur.match(secondaire)):
            raise ValueError("Couleur invalide : format #RRGGBB.")
        infos["couleurs"] = {"primaire": primaire.upper(), "secondaire": (secondaire or "").upper() or None,
                             "source": "choisies par toi"}
    _ecrire_yaml(chemin, infos)
    if fichier(dossier, "contenu.yaml").exists():
        generer_documents(dossier, elements=["cv", "lettre"])
    return couleurs(dossier, infos)[1]


def _rendre_lettre(dossier: Path, texte: str, profil: Profil, infos: dict | None = None,
                   contenu: Contenu | None = None) -> None:
    """lettre.pdf : le modèle de modeles_cv_lettre/ aux couleurs de l'entreprise ; sans Chrome, la version simple."""
    from app.cv_modele import chrome_disponible, rendre_lettre_modele

    infos = infos or yaml.safe_load(lire_texte(fichier(dossier, "infos.yaml")))
    with sortie_chiffree(fichier(dossier, "lettre.pdf")) as pdf:
        if not chrome_disponible():
            rendre_lettre(texte, profil, pdf)
            return
        palette, _ = couleurs(dossier, infos, contenu)
        if fichier(dossier, "mail.txt").exists():
            objet = lire_mail(dossier)[1]
        else:
            objet = contenu.mail.objet if contenu and contenu.mail else f"Candidature : {infos.get('poste', '')}"
        rendre_lettre_modele(texte, profil, infos, objet, palette, pdf)


def _rendre_cv(profil: Profil, contenu: Contenu, infos: dict, cv, dossier: Path) -> list[str]:
    """CV mis en forme : reproduction du CV modèle (app/cv_modele.py) avec Chrome ; sinon l'ancien rendu, signalé."""
    from app.cv_modele import chrome_disponible, rendre_cv_modele

    if not chrome_disponible():
        with sortie_chiffree(fichier(dossier, "cv.pdf")) as pdf:
            rendre_cv_humain(cv, pdf)
        return ["Aucun navigateur Chrome, Chromium, Edge ou Brave trouvé : CV mis en forme simplifié, pas celui du modèle."]
    angle = _angle(dossier, profil)
    palette, _ = couleurs(dossier, infos, contenu)
    with sortie_chiffree(fichier(dossier, "cv.pdf")) as pdf:
        return rendre_cv_modele(profil, contenu, infos, pdf, angle=angle, couleurs=palette)


def _marquer_modifie(dossier: Path) -> None:
    chemin = fichier(dossier, "infos.yaml")
    infos = yaml.safe_load(lire_texte(chemin))
    _ecrire_yaml(chemin, infos | {"modifie": True})


def enregistrer_lettre(dossier: Path, texte: str, profil: Profil | None = None) -> None:
    """Sauvegarde la lettre modifiée et refait lettre.pdf si elle existait déjà."""
    dossier = Path(dossier)
    ecrire_texte(fichier(dossier, "lettre.md"), texte.strip() + "\n")
    if fichier(dossier, "lettre.pdf").exists():
        _rendre_lettre(dossier, texte, profil or charger_profil())
    _marquer_modifie(dossier)


def enregistrer_mail(dossier: Path, texte: str) -> None:
    """Sauvegarde mail.txt modifié (garder les lignes « À : » et « Objet : » en tête)."""
    ecrire_texte(fichier(dossier, "mail.txt"), texte.strip() + "\n")
    _marquer_modifie(dossier)


def enregistrer_mail_champs(dossier: Path, destinataire: str, objet: str, corps: str) -> None:
    """Même chose, à partir des trois champs de l'interface."""
    enregistrer_mail(dossier, f"À : {destinataire}\nObjet : {objet}\nPièces jointes : {PIECES_JOINTES}\n\n{corps}")
