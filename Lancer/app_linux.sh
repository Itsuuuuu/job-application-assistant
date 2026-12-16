#!/usr/bin/env bash
# Lance l'assistant de candidature (Linux) : installe ce qu'il faut la première fois, puis ouvre le navigateur.
# Double-clic (si ton gestionnaire de fichiers le permet) ou, dans un terminal : ./lancer/app_linux.sh

cd "$(dirname "$0")/../Logiciel" || exit 1
ADRESSE="http://127.0.0.1:8000"

PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Il faut Python 3.10 ou plus récent (paquet python3 et python3-venv de ta distribution)."
  exit 1
fi

if ! code/.venv/bin/python -c "import flask, reportlab, pypdf, yaml, pydantic, requests, jinja2, keyring, cryptography, sqlcipher3" >/dev/null 2>&1; then
  echo "Installation (une seule fois, environ une minute)…"
  rm -rf code/.venv
  "$PY" -m venv code/.venv && code/.venv/bin/python -m pip install -q -r code/requirements.txt || {
    echo "Installation impossible : vérifie ta connexion internet (et le paquet python3-venv)."; exit 1; }
fi
# Versions changées (mise à jour de sécurité dans requirements.txt) : on les installe, une fois.
if ! code/.venv/bin/python -c 'import os, sys; e = "code/.venv/.dependances"; sys.exit(not (os.path.exists(e) and os.path.getmtime(e) >= os.path.getmtime("code/requirements.txt")))'; then
  echo "Mise à jour des bibliothèques…"
  code/.venv/bin/python -m pip install -q -r code/requirements.txt && touch code/.venv/.dependances || echo "Mise à jour impossible (connexion ?) : l'assistant démarre quand même."
fi

echo "Assistant de candidature : $ADRESSE  (Ctrl+C pour l'arrêter)"
cd code && exec .venv/bin/python -m app
