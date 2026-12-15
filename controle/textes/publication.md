{resume}

**Version {version}**, du {date}. {note}

- Testé sur : {teste_sur} (essai du {teste_le}).
- Fichier : `{archive}`, {taille} octets.
- Empreinte SHA-256 : `{empreinte}`

## Vérifier le téléchargement

Sous Windows, dans PowerShell, depuis le dossier où se trouve le fichier :

```powershell
(Get-FileHash -Algorithm SHA256 ".\{archive}").Hash -eq "{empreinte}"
```

La commande doit répondre `True`.

Sous Linux :

```bash
echo "{empreinte}  {archive}" | sha256sum -c -
```

La commande doit répondre `{archive}: OK`.

Si la réponse est autre, ne lancez rien : le fichier n'est pas celui qui a été publié.

## Avant de lancer

Lisez le script en entier, puis essayez-le sur une machine de test. Le fichier `README.md` de l'archive dit ce que l'outil fait, sur quelle machine il se lance et ce qu'il modifie.

## Avertissement

{avertissement}
