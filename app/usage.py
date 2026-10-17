"""Consommation : % réel de ton abonnement et estimation en tokens avant de lancer Claude.

- Le % vient de Claude lui-même : à chaque appel `claude -p`, il indique l'utilisation de ta session de 5 heures
  et de ta semaine. On garde la dernière valeur dans donnees/usage.json (aucun appel juste pour la lire).
- L'estimation en tokens est calculée par le code (0 token) : taille du texte envoyé + sortie moyenne mesurée.
- Le passage tokens -> % est appris au fil des rédactions (écart de % avant/après, dans la même fenêtre de 5 h).
  C'est une estimation : ton usage de Claude ailleurs au même moment la fausse un peu.
- Quelle que soit l'IA, l'assistant compte lui-même les tokens de chaque appel (par jour), et `carte()` décrit
  ce que l'interface affiche : un titre, des jauges si le fournisseur en donne, et des lignes d'information.
"""

import json
from datetime import datetime
from pathlib import Path

from app.profil import RACINE

CHEMIN_USAGE = RACINE / "donnees" / "usage.json"
NOMS = {"claude_code": "Abonnement Claude", "anthropic": "API Anthropic", "openai": "API OpenAI",
        "google": "API Google Gemini", "mistral": "API Mistral", "ollama": "Ollama (sur ton Mac)",
        "custom": "Service compatible OpenAI"}
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]
CARACTERES_PAR_TOKEN = 3.5  # ordre de grandeur pour du français
SYSTEME_TOKENS = 400  # mesuré : instruction système courte de lancer_claude
SORTIE_REDACTION_DEFAUT = 4000  # lettre + mail + choix + réflexion, avant la première mesure
SORTIE_JUGEMENT_PAR_OFFRE = 40


def _chemin() -> Path:
    return Path(CHEMIN_USAGE)


def lire() -> dict:
    chemin = _chemin()
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}


def _ecrire(donnees: dict) -> None:
    _chemin().parent.mkdir(parents=True, exist_ok=True)
    _chemin().write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")


def _heure(horodatage) -> str | None:
    return datetime.fromtimestamp(horodatage).isoformat(timespec="minutes") if horodatage else None


def enregistrer(info: dict, tokens: int = 0) -> None:
    """Appelé après chaque `claude -p` avec son rate_limit_event (et les tokens de l'appel)."""
    fenetres = info.get("unifiedWindows") or {}
    session, semaine = fenetres.get("five_hour") or {}, fenetres.get("seven_day") or {}
    if "utilization" not in session:
        return
    avant = lire()
    apres = avant | {
        "session_pct": round(session["utilization"] * 100), "session_fin": _heure(session.get("resetsAt")),
        "semaine_pct": round(semaine.get("utilization", 0) * 100) if semaine else None,
        "semaine_fin": _heure(semaine.get("resetsAt")), "limite_atteinte": info.get("status") != "allowed",
        "mesure_le": datetime.now().isoformat(timespec="minutes"),
        "pct_par_1000_tokens": avant.get("pct_par_1000_tokens"), "mesures": avant.get("mesures", 0),
    }
    # Apprendre combien de % coûtent 1 000 tokens : seulement dans la même fenêtre de 5 h, et si le % a bougé.
    delta = apres["session_pct"] - avant.get("session_pct", apres["session_pct"])
    if tokens >= 1000 and avant.get("session_fin") == apres["session_fin"] and delta > 0:
        nouvelle = delta / (tokens / 1000)
        n = avant.get("mesures", 0)
        ancienne = avant.get("pct_par_1000_tokens") or nouvelle
        apres["pct_par_1000_tokens"] = round((ancienne * n + nouvelle) / (n + 1), 3)
        apres["mesures"] = n + 1
    _ecrire(apres)


def compter(fournisseur: str, entree: int, sortie: int, quand: datetime | None = None) -> None:
    """Compteur local par fournisseur et par jour : marche pour toutes les IA, même sans jauge d'abonnement."""
    donnees = lire()
    jour = (quand or datetime.now()).date().isoformat()
    compteur = donnees.setdefault("compteurs", {}).setdefault(fournisseur, {}).setdefault(jour, {"entree": 0, "sortie": 0})
    compteur["entree"] += entree
    compteur["sortie"] += sortie
    _ecrire(donnees)


def tokens_utilises(fournisseur: str, aujourd_hui: datetime | None = None) -> tuple[int, int]:
    """(tokens aujourd'hui, tokens ce mois-ci) envoyés et reçus par l'assistant pour ce fournisseur."""
    jour = (aujourd_hui or datetime.now()).date().isoformat()
    jours = lire().get("compteurs", {}).get(fournisseur, {})
    total = lambda c: c["entree"] + c["sortie"]  # noqa: E731
    return (total(jours[jour]) if jour in jours else 0,
            sum(total(c) for j, c in jours.items() if j[:7] == jour[:7]))


def _nombre(n: int) -> str:
    return f"{n:,}".replace(",", "\u202f")


def _heure_fr(iso: str | None) -> str:
    return datetime.fromisoformat(iso).strftime("%H h %M") if iso else "?"


def _jour_fr(iso: str | None) -> str:
    if not iso:
        return "?"
    d = datetime.fromisoformat(iso)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def carte(fournisseur: str = "claude_code", mode: str = "api") -> dict:
    """Ce que la carte de consommation de l'interface affiche, quelle que soit l'IA choisie."""
    titre = NOMS.get(fournisseur, fournisseur)
    jauges, lignes, actualiser, limite = [], [], None, False
    if mode == "manuel":
        lignes.append("Mode copier-coller : l'assistant ne voit pas ta consommation, elle s'affiche dans ton outil d'IA.")
    elif fournisseur == "claude_code":
        u = lire()
        if u.get("session_pct") is not None:
            jauges = [{"libelle": "Session (5 h)", "pct": u["session_pct"], "alerte": u["session_pct"] >= 80}]
            if u.get("semaine_pct") is not None:
                jauges.append({"libelle": "Semaine", "pct": u["semaine_pct"], "alerte": u["semaine_pct"] >= 80})
            limite = bool(u.get("limite_atteinte"))
            lignes.append(("Limite atteinte. " if limite else "") + f"Session : repart à zéro à {_heure_fr(u.get('session_fin'))}. "
                          f"Semaine : {_jour_fr(u.get('semaine_fin'))}. Mesuré à {_heure_fr(u.get('mesure_le'))}.")
        else:
            lignes.append("Pas encore mesuré : la jauge se remplit à la première rédaction, ou avec « Mettre à jour ».")
        actualiser = "Mettre à jour (≈ 400 tokens)"
    elif fournisseur == "ollama":
        lignes.append("Modèle sur ton Mac : ni limite d'abonnement, ni coût.")
    else:
        lignes.append("Facturation à l'usage : pas de jauge d'abonnement. Le suivi des dépenses est sur le site du fournisseur.")
    aujourd_hui, mois = tokens_utilises(fournisseur)
    lignes.append(f"Utilisés par l'assistant : {_nombre(aujourd_hui)} tokens aujourd'hui, {_nombre(mois)} ce mois-ci.")
    return {"titre": titre, "jauges": jauges, "lignes": lignes, "actualiser": actualiser, "limite_atteinte": limite}


def estimer_tokens(texte_envoye: str, sortie: int) -> int:
    return SYSTEME_TOKENS + round(len(texte_envoye) / CARACTERES_PAR_TOKEN) + sortie


def en_pourcentage(tokens: int) -> float | None:
    """% de ta session de 5 h que coûteraient ces tokens, si on a déjà mesuré au moins une rédaction."""
    taux = lire().get("pct_par_1000_tokens")
    return round(tokens / 1000 * taux, 1) if taux else None
