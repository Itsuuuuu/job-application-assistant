#!/bin/zsh
# Double-clic : crée sur le Bureau un fichier .zip de l'assistant, prêt à donner à quelqu'un.
# Ce qui reste PRIVÉ et n'est jamais copié : mes_documents/ (profil, CV…), mes_cv/, sauvegardes/, ta clé, tes données,
# l'historique git.

cd "$(dirname "$0")/.." || exit 1
NOM="assistant-candidature"
DEST="${1:-$HOME/Desktop/$NOM.zip}"
TMP=$(mktemp -d)

rsync -a \
  --exclude '.git/' --exclude '.venv/' --exclude '.claude/' \
  --include 'mes_projets/LISEZ-MOI.md' --include 'mes_projets/_exemple.yaml' --exclude 'mes_projets/*' \
  --exclude 'mes_documents/' --exclude 'mes_cv/' --exclude 'sauvegardes/' \
  --exclude 'code/donnees/' --exclude 'code/.env' \
  --exclude '__pycache__/' --exclude '.pytest_cache/' --exclude '.DS_Store' \
  ./ "$TMP/$NOM/"

rm -f "$DEST"
(cd "$TMP" && zip -qr "$DEST" "$NOM")
rm -rf "$TMP"

echo "Copie prête : $DEST"
echo "Elle ne contient ni ton profil, ni tes documents, ni tes CV, ni ta clé, ni tes données."
echo "La personne la décompresse, puis double-clique sur lancer/app_mac (Mac) ou lancer/app_windows (Windows)."
if [ -z "$1" ]; then open -R "$DEST"; fi
