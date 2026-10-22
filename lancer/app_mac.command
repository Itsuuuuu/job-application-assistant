#!/bin/zsh
# Double-clic : installe ce qu'il faut (la première fois), puis ouvre l'assistant de candidature dans le navigateur.
# Pour l'arrêter : ferme cette fenêtre du Terminal.

cd "$(dirname "$0")/.." || exit 1
ADRESSE="http://127.0.0.1:8000"

if lsof -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "L'assistant tourne déjà : ouverture de $ADRESSE"
  open "$ADRESSE"
  exit 0
fi

PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Il faut Python 3.10 ou plus récent. La page de téléchargement va s'ouvrir : installe-le, puis relance."
  open "https://www.python.org/downloads/"
  read -r; exit 1
fi

# Bibliothèques : une seule fois. Un environnement copié depuis un autre ordinateur ne marche pas : on le refait.
if ! code/.venv/bin/python -c "import flask, reportlab, pypdf, yaml, pydantic, requests, jinja2, keyring, cryptography, sqlcipher3" >/dev/null 2>&1; then
  echo "Installation (une seule fois, environ une minute)…"
  rm -rf code/.venv
  "$PY" -m venv code/.venv && code/.venv/bin/python -m pip install -q -r code/requirements.txt || {
    echo "Installation impossible : vérifie ta connexion internet, puis relance."; read -r; exit 1; }
fi

echo "Assistant de candidature : $ADRESSE"
echo "Ferme cette fenêtre pour l'arrêter."
cd code && .venv/bin/python -m app
