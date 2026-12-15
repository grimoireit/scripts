#!/usr/bin/env bash
# publier.sh - cree une publication GitHub pour chaque version preparee
#
# Ou le lancer : sur la machine de GitHub Actions, par le flux de publication, apres
#                "python3 controle/outils.py preparer-publication". Jamais a la main : c'est la
#                fusion d'une demande dans main qui publie.
# Ce qu'il fait : pour chaque etiquette inscrite dans <dossier>/a-publier.txt, il cree
#                l'etiquette <outil>-v<version> sur le commit de main et une publication qui
#                porte l'archive et le fichier de son empreinte.
# Ce qu'il modifie : le depot sur GitHub, ou il ajoute des etiquettes et des publications. Il
#                ne remplace ni ne supprime rien : une etiquette qui existe deja arrete le script.
#
# Usage :
#   bash controle/publier.sh <dossier prepare>
#
# Il lui faut la commande gh, le jeton du flux dans GH_TOKEN, le depot dans GH_REPO et le commit
# de main dans GITHUB_SHA.
#
# Code de retour : 0 si tout est publie, 1 des qu'une publication echoue, 2 si le dossier prepare
# ou une variable manque.

set -u

dossier=${1:-}
if [ -z "$dossier" ] || [ ! -f "$dossier/a-publier.txt" ]; then
    echo "Usage : bash controle/publier.sh <dossier prepare par outils.py preparer-publication>" >&2
    exit 2
fi
if [ -z "${GITHUB_SHA:-}" ]; then
    echo "GITHUB_SHA manque : ce script se lance dans le flux de publication." >&2
    exit 2
fi

nombre=0
while IFS= read -r etiquette; do
    [ -n "$etiquette" ] || continue
    lot="$dossier/$etiquette"
    if [ ! -f "$lot/titre.txt" ] || [ ! -f "$lot/notes.md" ]; then
        echo "A CORRIGER  $etiquette : lot incomplet dans $lot" >&2
        exit 1
    fi
    titre=$(cat "$lot/titre.txt")
    # L'entree est fermee : gh ne doit pas lire la liste que parcourt cette boucle.
    if ! gh release create "$etiquette" \
        --target "$GITHUB_SHA" \
        --title "$titre" \
        --notes-file "$lot/notes.md" \
        "$lot"/*.zip "$lot"/*.sha256 </dev/null; then
        echo "A CORRIGER  $etiquette : la publication a echoue" >&2
        exit 1
    fi
    echo "OK          $etiquette : publie"
    nombre=$((nombre + 1))
done <"$dossier/a-publier.txt"

echo "Bilan : $nombre version(s) publiee(s)"
exit 0
