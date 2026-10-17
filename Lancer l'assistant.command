#!/bin/zsh
# Double-clic : lance l'assistant de candidature et l'ouvre dans le navigateur.
# Pour l'arrêter : ferme cette fenêtre du Terminal (ou Ctrl+C).

cd "$(dirname "$0")" || exit 1
ADRESSE="http://127.0.0.1:8000"

# Déjà lancé ? On ouvre simplement la page.
if lsof -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "L'assistant tourne déjà : ouverture de $ADRESSE"
  open "$ADRESSE"
  exit 0
fi

# Premier lancement : préparation de Python (une seule fois, environ une minute).
if [ ! -x .venv/bin/python ]; then
  echo "Première installation…"
  python3 -m venv .venv && .venv/bin/pip install -q -r code/requirements.txt || {
    echo "Installation impossible : vérifie que Python 3 est installé."; read -r; exit 1; }
fi

echo "Assistant de candidature : $ADRESSE"
echo "Ferme cette fenêtre pour l'arrêter."
cd code && ../.venv/bin/python -m app serveur
