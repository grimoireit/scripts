# Les outils

Un dossier par outil. Le nom du dossier est le nom de l'outil : en minuscules, avec des chiffres et des tirets, comme l'adresse de sa fiche sur le site (`nom-de-l-outil`).

Tout ce que contient le dossier part dans l'archive publiée, sauf le manifeste `outil.json`. L'archive reçoit en plus la licence du dépôt.

```text
outils/
  nom-de-l-outil/
    outil.json              le manifeste : version, essai, journal, empreinte
    README.md               ce que fait l'outil, où il se lance, ce qu'il modifie, comment s'en servir
    Nom-de-l-outil.ps1      le ou les scripts
```

## Le manifeste

```json
{
  "resume": "Une phrase qui dit ce que fait l'outil, de 20 à 200 caractères.",
  "version": "1.0.0",
  "teste_sur": ["Windows 11 24H2, Windows PowerShell 5.1"],
  "teste_le": "2026-12-01",
  "journal": [
    { "version": "1.0.0", "date": "2026-12-02", "note": "Première version." }
  ],
  "empreinte": "0000000000000000000000000000000000000000000000000000000000000000"
}
```

| Champ | Contenu |
| --- | --- |
| `resume` | Ce que fait l'outil, en une phrase. Il ouvre le texte de la publication |
| `version` | Trois nombres : `1.0.0`. Le premier change quand l'usage change, le deuxième pour un ajout, le troisième pour une correction |
| `teste_sur` | Les systèmes sur lesquels l'outil a réellement été essayé, avec leur version |
| `teste_le` | La date du dernier essai |
| `journal` | Une entrée par version, la plus récente en premier. La première porte la version en cours ; sa date devient celle des fichiers de l'archive |
| `empreinte` | L'empreinte SHA-256 de l'archive. Elle ne s'écrit pas à la main : `python3 controle/outils.py empreinte nom-de-l-outil --ecrire` |

Un champ inconnu est refusé.

## L'en-tête d'un script

Chaque script (`.ps1`, `.psm1`, `.cmd`, `.bat`, `.sh`) commence, dans ses 80 premières lignes, par cinq rubriques et par l'avertissement de responsabilité, recopié mot pour mot de `controle/textes/avertissement.txt`. La marque de commentaire est celle du langage : `#`, `REM` ou `::`.

```powershell
# Nom-de-l-outil.ps1 - ce que fait l'outil, en une ligne
#
# Ce qu'il fait    : ...
# Ou le lancer     : ...
# Ce qu'il modifie : ...
# Teste sur        : ...
# Version          : 1.0.0
#
# AVERTISSEMENT
# Ce script est fourni tel quel, sans garantie d'aucune sorte.
# Vous l'executez sous votre seule responsabilite : lisez-le, essayez-le hors
# production et assurez-vous d'avoir une sauvegarde restauree avec succes avant
# de l'employer sur un systeme en service.
# Dans les limites permises par la loi, Grimoire IT et son editeur ne pourront
# etre tenus responsables d'aucun dommage, perte de donnees ou interruption de
# service resultant de son utilisation.
# Licence MIT : voir le fichier LICENSE.
```

La version de l'en-tête est celle du manifeste. Le script affiche aussi l'avertissement à son lancement et dans son aide ; s'il modifie quelque chose, il demande de l'accepter avant sa première action. Le contrôle ne voit pas ce dernier point : il se relit.

## Ce que le contrôle refuse

`python3 controle/outils.py controler` dit ce qu'il reste à corriger. Il refuse notamment :

- un nom de fichier avec une espace ou un accent, un type de fichier qui n'est pas du texte (`.exe`, `.zip`, `.reg`…), un lien, un fichier de plus de 1 Mo ;
- un script qui n'est pas en ASCII strict ;
- une rubrique absente, une version d'en-tête différente de celle du manifeste, un avertissement absent ou modifié ;
- une adresse IP ou une adresse MAC qui n'est pas une adresse d'exemple, un identifiant de la forme GUID, une adresse e-mail hors de `example.com` et des domaines en `.example` ou en `.test` ;
- une empreinte qui n'est pas celle de l'archive ;
- une modification des fichiers d'une version déjà publiée.

Un signalement à tort se lève en ajoutant `controle-depot: faux positif` sur la ligne. La mention dit que la valeur est publique ou inventée, et qu'elle a été vérifiée : un identifiant d'application connu de tous, un numéro de version à quatre nombres. Elle ne sert jamais à faire passer une vraie valeur.

Le contrôle reconnaît des formes. Il ne voit ni un nom de client, ni un nom de machine, ni un numéro de série : chaque fichier se relit avant d'être envoyé.

## Publier une nouvelle version

1. Modifier les fichiers, monter `version` dans le manifeste et dans l'en-tête de chaque script, ajouter une entrée en tête du `journal`.
2. Essayer l'outil, puis mettre à jour `teste_sur` et `teste_le`.
3. `python3 controle/outils.py empreinte nom-de-l-outil --ecrire`.
4. Lancer les contrôles, puis ouvrir une demande de fusion. La fusion publie la version.
