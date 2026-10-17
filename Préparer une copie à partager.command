#!/bin/zsh
# Double-clic : crée sur le Bureau un fichier .zip de l'assistant, prêt à donner à quelqu'un.
# Ce qui reste PRIVÉ et n'est jamais copié : ton profil, tes candidatures, ta clé, tes données, l'historique git.

cd "$(dirname "$0")" || exit 1
NOM="assistant-candidature"
DEST="${1:-$HOME/Desktop/$NOM.zip}"
TMP=$(mktemp -d)

rsync -a \
  --exclude '.git/' --exclude '.venv/' --exclude '.claude/' \
  --exclude 'profil/' --exclude 'candidatures/' \
  --exclude 'code/donnees/' --exclude 'code/.env' \
  --exclude '__pycache__/' --exclude '.pytest_cache/' --exclude '.DS_Store' \
  ./ "$TMP/$NOM/"

rm -f "$DEST"
(cd "$TMP" && zip -qr "$DEST" "$NOM")
rm -rf "$TMP"

echo "Copie prête : $DEST"
echo "Elle ne contient ni ton profil, ni tes candidatures, ni ta clé, ni tes données."
echo "Ton ami la décompresse, puis double-clique sur « Lancer l'assistant » (Mac) ou « Lancer l'assistant (Windows) »."
if [ -z "$1" ]; then open -R "$DEST"; fi
