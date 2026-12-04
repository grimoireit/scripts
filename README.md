# Scripts Grimoire IT

Scripts et petits outils publiés avec les articles de Grimoire IT, un site d'astuces pour techniciens et administrateurs systèmes. Le site est en préparation : ce dépôt se remplira avec ses premiers articles.

## Avant de lancer un script

- Le lire en entier. Chaque script indique dans son en-tête ce qu'il fait, sur quelle machine il se lance et ce qu'il modifie.
- L'essayer d'abord sur une machine de test.
- Garder en tête qu'il est fourni tel quel, sans garantie : voir la [licence](LICENSE).

## Lancer un script PowerShell

Sur un poste Windows, PowerShell refuse par défaut d'exécuter un script. Deux façons de l'autoriser.

Pour son compte, une fois pour toutes :

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Pour un seul lancement, sans rien changer au réglage :

```powershell
powershell.exe -ExecutionPolicy Bypass -File ".\script.ps1"
```

Un fichier téléchargé garde une marque « venu d'Internet », qui le bloque encore avec le premier réglage. Une fois le script lu, cette commande la retire :

```powershell
Unblock-File -Path ".\script.ps1"
```

## Conventions

- ASCII strict dans tous les scripts : ni accent, ni apostrophe typographique, ni emoji. Un script s'affiche et s'exécute ainsi de la même façon partout, quel que soit l'encodage de la console.
- Un script qui collecte des informations écrit un rapport par machine.
- Aucun nom de client, aucun nom de machine réel, aucune adresse IP réelle.
- Un script n'est publié qu'après avoir été testé ; son en-tête dit sur quoi.

## Signaler un problème

Ouvrir un ticket dans l'onglet Issues, avec la version du système, la commande lancée et le message d'erreur. Retirer d'abord les noms de machines, les adresses et tout ce qui identifie le réseau concerné.

## Licence

[MIT](LICENSE).
