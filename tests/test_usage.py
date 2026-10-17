"""Consommation : % réel de l'abonnement (lu dans la réponse de Claude) et estimation du coût en tokens."""

import json
from types import SimpleNamespace

from app import ia, usage


def info(session, semaine=0.2, fin=1792248600, statut="allowed"):
    return {"status": statut, "unifiedWindows": {"five_hour": {"utilization": session, "resetsAt": fin},
                                                 "seven_day": {"utilization": semaine, "resetsAt": fin + 86400}}}


def test_pourcentage_reel_enregistre():
    usage.enregistrer(info(0.41, 0.28))
    lu = usage.lire()
    assert (lu["session_pct"], lu["semaine_pct"], lu["limite_atteinte"]) == (41, 28, False)
    assert lu["session_fin"] and lu["pct_par_1000_tokens"] is None


def test_apprend_le_cout_en_pourcentage_dans_la_meme_fenetre():
    usage.enregistrer(info(0.40))
    usage.enregistrer(info(0.42), tokens=10_000)  # +2 % pour 10 000 tokens
    assert usage.lire()["pct_par_1000_tokens"] == 0.2
    assert usage.en_pourcentage(5_000) == 1.0
    usage.enregistrer(info(0.05, fin=1792266600), tokens=10_000)  # nouvelle fenêtre : pas de mesure faussée
    assert usage.lire()["mesures"] == 1


def test_lancer_claude_lit_le_pourcentage_dans_le_flux(monkeypatch):
    flux = "\n".join([
        json.dumps({"type": "system", "subtype": "init"}),
        json.dumps({"type": "rate_limit_event", "rate_limit_info": info(0.41, 0.28)}),
        json.dumps({"type": "result", "is_error": False, "result": "OK",
                    "usage": {"input_tokens": 9, "cache_creation_input_tokens": 377, "output_tokens": 5}}),
        "Client.listTools() called but server does not advertise tools capability",
    ])

    def faux_run(commande, **options):
        if commande[:3] == ["claude", "auth", "status"]:
            return SimpleNamespace(stdout='{"loggedIn": true}', returncode=0)
        assert "stream-json" in commande and "--verbose" in commande
        return SimpleNamespace(stdout=flux, stderr="", returncode=0)

    monkeypatch.setattr(ia.shutil, "which", lambda nom: "/usr/local/bin/claude")
    monkeypatch.setattr(ia.subprocess, "run", faux_run)
    assert ia.lancer_claude("Bonjour") == ("OK", {"entree": 386, "sortie": 5})
    assert usage.lire()["session_pct"] == 41


def test_estimation_en_tokens():
    assert usage.estimer_tokens("x" * 3500, 100) == usage.SYSTEME_TOKENS + 1000 + 100
