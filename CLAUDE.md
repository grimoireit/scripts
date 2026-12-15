# Scripts Grimoire IT : règles pour Claude

Dépôt public des scripts et outils proposés avec les fiches de Grimoire IT. Ce fichier donne à une session ce qu'il faut savoir avant d'y toucher.

## Ce dépôt est public

- Tout ce qui y est envoyé est visible de tous aussitôt, même sur une branche, même avant la fusion, et le reste dans l'historique. Les contrôles se lancent donc avant l'envoi, pas après.
- Rien n'y est envoyé sans l'accord explicite du mainteneur, outil par outil.
- Aucun nom de client, aucun nom de machine réel, aucune adresse réelle, aucun identifiant de compte ou de tenant, aucun secret. Un outil tiré d'une intervention se réécrit avec des valeurs que le lecteur renseigne ; il ne se nettoie pas à la main en espérant n'avoir rien oublié.
- Un script écrit pour un employeur ou pour un client ne se publie qu'avec son accord écrit.
- Les descriptions des demandes de fusion, les messages de commit et les journaux des contrôles sont publics eux aussi.

## Règles de travail

- Répondre en français.
- Ne jamais fusionner, ne jamais écrire dans `main`, ne jamais créer d'étiquette ni de publication : le mainteneur relit et fusionne, et c'est la fusion qui publie.
- Une demande de fusion par outil ou par sujet, avec une description qui dit quoi relire, ce qui a été testé et ce qui ne l'a pas été.
- Fusionner une demande qui ajoute un outil ou une version, c'est la publier dans la minute : la description le dit en tête.
- Après l'ouverture ou un nouvel envoi, attendre la fin des contrôles de GitHub, lire leur résultat et le dire. Ne pas proposer de fusionner tant qu'un contrôle est rouge.

## Avant tout envoi

```bash
git fetch --tags origin
CONTROLE_BASE=origin/main bash controle/controle-depot.sh
python3 controle/outils.py controler
python3 -m unittest discover -s tests
```

Les trois contrôles sans rien à corriger. Si le contrôle des outils répond « Copie partielle du depot », la copie de la session n'a pas tout l'historique : `git fetch --unshallow --tags origin`, puis recommencer. Ils reconnaissent des formes, pas tout : relire chaque fichier ligne à ligne avant de l'envoyer, en cherchant les noms de machines, de personnes, de clients et de domaines.

## Écrire ou modifier un outil

- Le mode d'emploi est dans `outils/README.md` : un dossier par outil, son manifeste `outil.json`, l'en-tête de chaque script.
- ASCII strict dans tous les scripts (shell, PowerShell, batch) : ni accent, ni apostrophe typographique, ni emoji. Shell : `shellcheck` sans remarque.
- PowerShell : écrire pour Windows PowerShell 5.1. GitHub lit la syntaxe de chaque script avec la version 5.1 et avec la version 7 ; une session sans PowerShell ne peut pas le faire elle-même et le dit.
- L'avertissement de responsabilité se recopie mot pour mot de `controle/textes/avertissement.txt`. Son texte a été arrêté par le mainteneur : ne pas le modifier sans sa décision.
- Un script n'est livré qu'une fois testé. Dire sur quoi il a été essayé, et ce qui ne l'a pas été. Lire la syntaxe n'est pas essayer : un outil qui modifie un système se rejoue sur une machine avant d'être proposé.
- Un script qui modifie quelque chose l'annonce et demande une confirmation avant sa première action. Un script qui collecte des informations écrit un rapport par machine.
- Dans le `README.md` de l'outil : dire sur quelle machine chaque commande se lance ; avant toute commande PowerShell, rappeler `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`, ou proposer `powershell.exe -ExecutionPolicy Bypass -File ".\script.ps1"`.
- Une version publiée ne change plus. Toute modification des fichiers d'un outil publié demande une nouvelle version, inscrite en tête du journal.
- La mention `controle-depot: faux positif` sur une ligne lève un signalement à tort. Elle dit que la valeur est publique ou inventée et qu'elle a été vérifiée ; ne jamais s'en servir pour faire passer une vraie valeur.

## La fiche de l'outil sur le site

Chaque outil a sa fiche sur le site, dont le dépôt est à part. Elle reprend la version, l'empreinte et l'adresse de téléchargement :

```text
https://github.com/grimoireit/scripts/releases/download/<outil>-v<version>/<outil>-<version>.zip
```

L'ordre : la demande de ce dépôt d'abord, sa fusion et sa publication, puis la demande du site. Avant de proposer la fusion de celle-ci, télécharger l'archive publiée et vérifier que son empreinte est celle de la fiche.

## Les contrôles eux-mêmes

- `controle/controle-depot.sh` est la copie du contrôle du dépôt du site : hors de l'en-tête et du nom du script, les deux restent identiques. Une forme de secret ajoutée à l'un s'ajoute à l'autre.
- Une règle qui change dans `controle/` s'accompagne d'un cas dans `tests/`.
- Le format de l'archive ne change pas : l'empreinte des versions déjà publiées en dépend. `tests/test_outils.py` garde l'empreinte d'une archive d'essai ; si elle change, c'est le format qui a changé.
- Dans les flux de GitHub, les actions sont désignées par leur commit, avec la version en commentaire. Une montée de version se fait dans une demande de fusion à part.
- Le flux de publication est le seul à pouvoir écrire dans le dépôt. Ne pas donner ce droit à un flux lancé par une demande de fusion.
