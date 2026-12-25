#!/usr/bin/env bash
# Décompresse un zip déposé dans le dépôt, copie son contenu à la racine (écrase les fichiers existants),
# supprime le zip, puis valide les changements. Utilisation : scripts/deposer_zip.sh chemin/vers/fichier.zip
set -euo pipefail
ZIP="$1"
[ -f "$ZIP" ] || { echo "Zip introuvable : $ZIP"; exit 1; }

TMP="$(mktemp -d)"
unzip -q -o "$ZIP" -d "$TMP"
rm -rf "$TMP/__MACOSX"
find "$TMP" -name '.DS_Store' -delete

# Si le zip contient UN seul dossier à sa racine (ex. « korastudio/ »), on entre dedans.
RACINE="$TMP"
nb_fichiers=$(find "$TMP" -mindepth 1 -maxdepth 1 -type f | wc -l)
nb_dossiers=$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | wc -l)
if [ "$nb_fichiers" -eq 0 ] && [ "$nb_dossiers" -eq 1 ]; then
  RACINE="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d)"
fi

# Jamais touchés : l'historique git et les workflows (GitHub interdit à un workflow de les modifier).
rm -rf "$RACINE/.git" "$RACINE/.github"

[ -n "$(ls -A "$RACINE")" ] || { echo "Le zip est vide."; exit 1; }
cp -a "$RACINE"/. ./
git rm -q -f --ignore-unmatch "$ZIP"
rm -f "$ZIP"
echo "Contenu du zip copié ($(find "$RACINE" -type f | wc -l) fichiers)."
