# Scripts Grimoire IT

Scripts et petits outils publiés avec les fiches de Grimoire IT, un site de fiches pour techniciens et administrateurs systèmes. Le site est en préparation : ce dépôt se remplira avec ses premières fiches.

## Avertissement

Les scripts et outils proposés par Grimoire IT sont fournis tels quels, sans garantie d'aucune sorte. Vous les exécutez sous votre seule responsabilité, après les avoir lus et essayés hors production. Dans les limites permises par la loi, Grimoire IT et son éditeur ne pourront être tenus responsables d'aucun dommage, perte de données ou interruption de service résultant de leur utilisation.

Chaque script reprend cet avertissement dans son en-tête.

## Télécharger un outil

Chaque version d'un outil est publiée dans les [publications du dépôt](https://github.com/grimoireit/scripts/releases), sous la forme d'une archive `<outil>-<version>.zip`. L'archive contient les scripts, un fichier `README.md` qui dit ce que l'outil fait, où il se lance et ce qu'il modifie, et la licence.

Une version publiée ne change jamais : une correction donne une nouvelle version, et l'ancienne reste telle qu'elle était.

### Vérifier le téléchargement

Chaque publication donne l'empreinte SHA-256 de son archive. La comparer à celle du fichier reçu montre que le téléchargement est complet et que le fichier est bien celui qui a été publié.

Sous Windows, dans PowerShell, depuis le dossier où se trouve l'archive, en remplaçant le nom du fichier et l'empreinte par ceux de la publication :

```powershell
(Get-FileHash -Algorithm SHA256 ".\outil-1.0.0.zip").Hash -eq "<empreinte de la publication>"
```

La commande doit répondre `True`.

Sous Linux :

```bash
echo "<empreinte de la publication>  outil-1.0.0.zip" | sha256sum -c -
```

La commande doit répondre `outil-1.0.0.zip: OK`.

Si la réponse est autre, ne lancez rien : le fichier n'est pas celui qui a été publié.

## Avant de lancer un script

- Lisez-le en entier. Son en-tête dit ce qu'il fait, sur quelle machine il se lance, ce qu'il modifie et sur quoi il a été essayé.
- Essayez-le d'abord sur une machine de test.
- Sur un système en service, assurez-vous d'avoir une sauvegarde que vous avez déjà restaurée avec succès.

## Lancer un script PowerShell

Sur un poste Windows, PowerShell refuse par défaut d'exécuter un script. Deux façons de l'autoriser.

Pour votre compte, une fois pour toutes :

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Pour un seul lancement, sans rien changer au réglage :

```powershell
powershell.exe -ExecutionPolicy Bypass -File ".\script.ps1"
```

Un fichier téléchargé garde une marque « venu d'Internet », et les fichiers sortis d'une archive téléchargée la gardent aussi. Avec le premier réglage, cette marque bloque encore le script. Une fois le script lu, cette commande la retire :

```powershell
Unblock-File -Path ".\script.ps1"
```

Les scripts PowerShell du dépôt sont écrits pour Windows PowerShell 5.1, celui que Windows fournit : il n'y a rien à installer pour les lancer.

## Comment un outil arrive ici

1. L'outil est proposé par une demande de fusion. Il a déjà été essayé, et son en-tête dit sur quoi.
2. GitHub le contrôle sur des machines neuves : scripts en ASCII strict, `shellcheck` pour le shell, syntaxe lue par Windows PowerShell 5.1 et par PowerShell 7, en-tête et avertissement présents, aucune forme connue de secret, aucune adresse ni aucun identifiant réel, archive et empreinte conformes à ce qui est annoncé.
3. La demande est relue, puis fusionnée.
4. À la fusion, GitHub compose l'archive et la publie avec son empreinte. Personne ne dépose d'archive à la main.

L'archive se refait à l'identique : les mêmes fichiers donnent les mêmes octets, donc la même empreinte, sur n'importe quelle machine. Pour le vérifier vous-même à partir d'une copie complète du dépôt, placée sur l'étiquette de la version :

```bash
python3 controle/outils.py construire <outil> --sortie /tmp/archive
```

L'empreinte affichée doit être celle de la publication.

## Ce que contient le dépôt

| Chemin | Contenu |
| --- | --- |
| `outils/` | Un dossier par outil : ses scripts, son `README.md` et son manifeste `outil.json` (mode d'emploi dans `outils/README.md`) |
| `controle/controle-depot.sh` | Contrôle général : ASCII strict, `shellcheck`, formes connues de secrets, fichiers interdits |
| `controle/outils.py` | Règles d'un outil, archive, empreinte et préparation d'une publication |
| `controle/syntaxe-powershell.ps1` | Lecture de la syntaxe des scripts PowerShell |
| `controle/publier.sh` | Création des publications, lancé par GitHub à la fusion |
| `controle/textes/` | Le texte de l'avertissement, pour les scripts et pour les pages, et le modèle d'une publication |
| `tests/` | Bancs d'essai des contrôles : `python3 -m unittest discover -s tests` |
| `.github/workflows/controles.yml` | Contrôles automatiques de chaque demande de fusion |
| `.github/workflows/publication.yml` | Publication des nouvelles versions à chaque fusion |
| `CLAUDE.md` | Règles de travail des sessions de Claude sur ce dépôt |

## Conventions

- ASCII strict dans tous les scripts : ni accent, ni apostrophe typographique, ni emoji. Un script s'affiche et s'exécute ainsi de la même façon partout, quel que soit l'encodage de la console.
- L'en-tête de chaque script porte cinq rubriques (`Ce qu'il fait`, `Ou le lancer`, `Ce qu'il modifie`, `Teste sur`, `Version`) et l'avertissement.
- Un script qui modifie quelque chose l'annonce et demande une confirmation avant sa première action.
- Un script qui collecte des informations écrit un rapport par machine.
- Aucun nom de client, aucun nom de machine réel, aucune adresse IP réelle. Les exemples emploient le réseau 10.71.0.0/16, les adresses de documentation (192.0.2.x, 198.51.100.x, 203.0.113.x, 2001:db8::/32) et le domaine `example.com`.
- Un script n'est publié qu'après avoir été testé.

## Signaler un problème

Ouvrez un ticket dans l'onglet Issues, avec la version de l'outil, celle du système, la commande lancée et le message d'erreur. Retirez d'abord les noms de machines, les adresses et tout ce qui identifie le réseau concerné : un ticket est lisible par tous.

## Licence

[MIT](LICENSE).
