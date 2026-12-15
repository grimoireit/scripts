#!/usr/bin/env bash
# controle-depot.sh - controle du depot avant tout envoi
#
# Ou le lancer : a la racine d'une copie du depot, pendant une session de travail ou sur la machine
#                de GitHub Actions. Il ne se lance pas sur un serveur en service.
# Ce qu'il fait : lecture seule, rien n'est modifie. Il verifie que
#   1. les scripts (.sh, .ps1, .psm1, .cmd, .bat) sont en ASCII strict ;
#   2. les scripts shell passent "bash -n" et shellcheck ;
#   3. aucune forme connue de secret n'est deposee (cle privee, jeton, mot de passe en clair) ;
#   4. aucun fichier interdit n'est present (.env, cle privee, coffre de mots de passe) ;
#   5. si CONTROLE_BASE est donne : aucun commit ajoute depuis cette base n'a introduit de secret,
#      meme retire ensuite.
# Limites : les points 3 et 5 reconnaissent des formes connues. C'est un filet, pas une garantie.
#           Les fichiers binaires (images, archives, texte en UTF-16) ne sont pas lus.
# Ce depot est public : tout ce qui y est envoye, meme sur une branche, est visible de tous.
# Le controle se lance donc avant l'envoi, pas apres.
#
# Les regles propres aux outils (manifeste, en-tete, avertissement, archive) sont dans
# controle/outils.py.
#
# Usage :
#   bash controle/controle-depot.sh
#   CONTROLE_BASE=origin/main bash controle/controle-depot.sh
#   SHELLCHECK_OBLIGATOIRE=1 bash controle/controle-depot.sh    (echoue si shellcheck manque)
#
# Faux positif aux points 3 et 5 : ecrire la valeur d'exemple entre chevrons, <mot-de-passe>,
# ou ajouter la mention "controle-depot: faux positif" sur la ligne signalee.
#
# Code de retour : 0 si tout est bon, 1 s'il reste quelque chose a corriger, 2 si le script
# n'est pas lance dans un depot Git.

set -u

VERSION="1"
MOI="controle/controle-depot.sh"
MENTION="controle-depot: faux positif"

nb_ok=0
nb_ko=0
secret_vu=0

ok() {
    nb_ok=$((nb_ok + 1))
    printf 'OK          %s\n' "$1"
}

ko() {
    nb_ko=$((nb_ko + 1))
    printf 'A CORRIGER  %s\n' "$1"
}

detail() {
    # $1 : nombre de lignes a montrer. Le texte arrive sur l'entree standard.
    head -n "$1" | cut -c 1-160 | sed 's/^/              /'
}

if ! racine=$(git rev-parse --show-toplevel 2>/dev/null); then
    echo "Ce script se lance dans une copie du depot Git." >&2
    exit 2
fi
cd "$racine" || exit 2

echo "Controle du depot, version $VERSION"
echo "Dossier : $racine"
echo

# Fichiers suivis par Git, et fichiers nouveaux que Git n'ignore pas.
mapfile -d '' -t fichiers < <(git ls-files -z --cached --others --exclude-standard)

scripts=()
scripts_shell=()
for f in "${fichiers[@]}"; do
    [ -f "$f" ] || continue
    case "$f" in
        *.sh)
            scripts+=("$f")
            scripts_shell+=("$f")
            ;;
        *.ps1 | *.psm1 | *.cmd | *.bat)
            scripts+=("$f")
            ;;
    esac
done

# --- 1. ASCII strict dans les scripts
echo "1. Scripts en ASCII strict (${#scripts[@]} script(s))"
for f in "${scripts[@]}"; do
    # Tout octet hors de l'ASCII imprimable et des blancs est refuse.
    if lignes=$(LC_ALL=C grep -n -e '[^[:print:][:space:]]' -- "$f"); then
        ko "$f : caractere hors ASCII"
        detail 5 <<<"$lignes"
    else
        ok "$f"
    fi
done
echo

# --- 2. Scripts shell : syntaxe et shellcheck
echo "2. Scripts shell : syntaxe et shellcheck (${#scripts_shell[@]} script(s))"
shellcheck_present=0
if command -v shellcheck >/dev/null 2>&1; then
    shellcheck_present=1
elif [ "${SHELLCHECK_OBLIGATOIRE:-0}" = "1" ]; then
    ko "shellcheck est absent de cette machine"
else
    echo "            shellcheck est absent : seule la syntaxe est verifiee"
fi
for f in "${scripts_shell[@]}"; do
    if ! sortie=$(bash -n -- "$f" 2>&1); then
        ko "$f : erreur de syntaxe"
        detail 5 <<<"$sortie"
        continue
    fi
    if [ "$shellcheck_present" = "1" ]; then
        if sortie=$(shellcheck -- "$f" 2>&1); then
            ok "$f"
        else
            ko "$f : remarques de shellcheck"
            detail 20 <<<"$sortie"
        fi
    else
        ok "$f (syntaxe seulement)"
    fi
done
echo

# --- Formes de secrets reconnues (points 3 et 5)
g="[\"']"         # un guillemet, double ou simple
v="[^\"' \$<{]"   # debut d'une valeur ecrite en clair : ni variable, ni <exemple>, ni {modele}

# Formes exactes : la casse compte.
motifs_exacts=(
    '-----BEGIN [A-Z ]*PRIVATE KEY( BLOCK)?-----'
    'PuTTY-User-Key-File-[0-9]+:'
    'gh[pousr]_[A-Za-z0-9]{36,}'
    'github_pat_[A-Za-z0-9_]{40,}'
    'sk-(ant|proj)-[A-Za-z0-9_-]{20,}'
    'AKIA[0-9A-Z]{16}'
    'AIza[0-9A-Za-z_-]{35}'
    'xox[abprs]-[A-Za-z0-9-]{10,}'
    'x(keysib|smtpsib)-[a-f0-9]{20,}'
    '[sr]k_live_[0-9A-Za-z]{20,}'
    'eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'
    "[A-Za-z][A-Za-z0-9+.-]*://[^/[:space:]:@]+:[^/[:space:]@\$<{][^/[:space:]@]*@"
)

# Mots suivis d'une valeur entre guillemets : la casse ne compte pas.
motifs_sans_casse=(
    "(mot[_-]?de[_-]?passe|mdp|password|passwd|secret([_-]?key)?|api[_-]?key|token)${g}?[[:space:]]*[:=][[:space:]]*${g}${v}[^\"' ]{7,}${g}"
    "ConvertTo-SecureString[[:space:]]+(-String[[:space:]]+)?${g}${v}[^\"']{3,}${g}"
)

args_exacts=()
for m in "${motifs_exacts[@]}"; do
    args_exacts+=(-e "$m")
done
args_sans_casse=()
for m in "${motifs_sans_casse[@]}"; do
    args_sans_casse+=(-e "$m")
done

lignes_suspectes() {
    # Ecrit les lignes du fichier $1 ou une forme de secret est reconnue, precedees de leur
    # numero. -I : les fichiers binaires sont ignores.
    {
        LC_ALL=C grep -I -n -E "${args_exacts[@]}" -- "$1"
        LC_ALL=C grep -I -n -i -E "${args_sans_casse[@]}" -- "$1"
    } | grep -v -F -e "$MENTION"
}

# --- 3. Formes connues de secrets
echo "3. Formes connues de secrets"
trouve=0
for f in "${fichiers[@]}"; do
    [ -f "$f" ] || continue
    case "$f" in
        "$MOI" | package-lock.json) continue ;;
    esac
    if lignes=$(lignes_suspectes "$f"); then
        trouve=1
        secret_vu=1
        ko "$f : forme de secret reconnue"
        # La valeur n'est pas recopiee : seulement le numero de la ligne.
        cut -d: -f1 <<<"$lignes" | sort -n -u | sed 's/^/ligne /' | detail 10
    fi
done
if [ "$trouve" = "0" ]; then
    ok "aucune forme de secret reconnue dans ${#fichiers[@]} fichier(s)"
fi
echo

# --- 4. Fichiers interdits
echo "4. Fichiers interdits"
trouve=0
for f in "${fichiers[@]}"; do
    nom=${f##*/}
    case "$nom" in
        .env.example | *.pub) continue ;;
        .env | .env.* | *.pem | *.key | *.pfx | *.p12 | *.ppk | *.kdbx | id_rsa | id_rsa.* | id_ed25519 | id_ed25519.*)
            trouve=1
            ko "$f : ce type de fichier ne se depose pas"
            ;;
    esac
done
if [ "$trouve" = "0" ]; then
    ok "aucun fichier interdit"
fi
echo

# --- 5. Secrets introduits par un commit, meme retires ensuite
base=${CONTROLE_BASE:-}
if [ -n "$base" ]; then
    echo "5. Commits ajoutes depuis $base"
    if ! git rev-parse --verify --quiet "${base}^{commit}" >/dev/null 2>&1; then
        ko "base introuvable : $base"
    else
        mapfile -t commits < <(git rev-list --no-merges "${base}..HEAD")
        trouve=0
        for c in "${commits[@]}"; do
            # Lignes ajoutees par le commit, precedees du nom du fichier et d'une tabulation.
            ajouts=$(git show --format= --no-color --no-ext-diff --no-textconv --unified=0 "$c" -- \
                . ":(exclude)package-lock.json" ":(exclude)$MOI" |
                awk '/^\+\+\+ / { f = substr($0, 5); sub(/^b\//, "", f); next }
                     /^\+/ { print f "\t" substr($0, 2) }')
            lignes=$({
                LC_ALL=C grep -E "${args_exacts[@]}" <<<"$ajouts"
                LC_ALL=C grep -i -E "${args_sans_casse[@]}" <<<"$ajouts"
            } | grep -v -F -e "$MENTION")
            if [ -n "$lignes" ]; then
                trouve=1
                secret_vu=1
                ko "commit ${c:0:10} : forme de secret reconnue dans une ligne ajoutee"
                cut -f1 <<<"$lignes" | sort -u | detail 10
            fi
        done
        if [ "$trouve" = "0" ]; then
            ok "aucune forme de secret reconnue dans ${#commits[@]} commit(s)"
        fi
    fi
    echo
fi

echo "Bilan : $nb_ok bon(s), $nb_ko a corriger"
if [ "$secret_vu" = "1" ]; then
    echo "Un secret depose est a tenir pour compromis : le revoquer la ou il a ete cree, puis le"
    echo "retirer. L'effacer du fichier ne suffit pas, il reste dans l'historique."
fi
if [ "$nb_ko" -gt 0 ]; then
    exit 1
fi
exit 0
