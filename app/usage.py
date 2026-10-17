"""Consommation : % réel de ton abonnement et estimation en tokens avant de lancer Claude.

- Le % vient de Claude lui-même : à chaque appel `claude -p`, il indique l'utilisation de ta session de 5 heures
  et de ta semaine. On garde la dernière valeur dans donnees/usage.json (aucun appel juste pour la lire).
- L'estimation en tokens est calculée par le code (0 token) : taille du texte envoyé + sortie moyenne mesurée.
- Le passage tokens -> % est appris au fil des rédactions (écart de % avant/après, dans la même fenêtre de 5 h).
  C'est une estimation : ton usage de Claude ailleurs au même moment la fausse un peu.
"""

import json
from datetime import datetime
from pathlib import Path

from app.profil import RACINE

CHEMIN_USAGE = RACINE / "donnees" / "usage.json"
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
    apres = {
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


def estimer_tokens(texte_envoye: str, sortie: int) -> int:
    return SYSTEME_TOKENS + round(len(texte_envoye) / CARACTERES_PAR_TOKEN) + sortie


def en_pourcentage(tokens: int) -> float | None:
    """% de ta session de 5 h que coûteraient ces tokens, si on a déjà mesuré au moins une rédaction."""
    taux = lire().get("pct_par_1000_tokens")
    return round(tokens / 1000 * taux, 1) if taux else None
