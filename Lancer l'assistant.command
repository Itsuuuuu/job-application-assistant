#!/bin/zsh
# Double-clic : lance l'assistant de candidature et l'ouvre dans le navigateur.
# Pour l'arrêter : ferme cette fenêtre du Terminal (ou Ctrl+C).
# Fonctionne sur n'importe quel Mac : tout est relatif à ce dossier, rien n'est propre à un utilisateur.

cd "$(dirname "$0")" || exit 1
ADRESSE="http://127.0.0.1:8000"

# Déjà lancé ? On ouvre simplement la page.
if lsof -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "L'assistant tourne déjà : ouverture de $ADRESSE"
  open "$ADRESSE"
  exit 0
fi

# Python 3.10 ou plus récent.
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 ou plus récent est nécessaire : https://www.python.org/downloads/"
  read -r; exit 1
fi

# Bibliothèques : installées une seule fois. Un .venv copié depuis un autre Mac ne marche pas : on le refait.
if ! .venv/bin/python -c "import flask, reportlab, pypdf, yaml, pydantic, requests, jinja2" >/dev/null 2>&1; then
  echo "Installation (une seule fois, environ une minute)…"
  rm -rf .venv
  "$PY" -m venv .venv && .venv/bin/pip install -q -r code/requirements.txt || {
    echo "Installation impossible : vérifie ta connexion internet et ta version de Python."; read -r; exit 1; }
fi

# Fichier de clé (La Bonne Alternance) : créé vide au premier lancement.
[ -f code/.env ] || cp code/.env.exemple code/.env

echo "Assistant de candidature : $ADRESSE"
echo "Ferme cette fenêtre pour l'arrêter."
cd code && ../.venv/bin/python -m app serveur
