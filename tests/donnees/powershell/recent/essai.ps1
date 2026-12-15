# Script d'essai du controle de syntaxe : l'operateur ternaire n'existe que depuis PowerShell 7.
# Windows PowerShell 5.1 doit le refuser, PowerShell 7 l'accepter.
# Il ne sert qu'aux bancs d'essai du depot : ce n'est pas un outil.
$nombre = 3
$mot = ($nombre -gt 1) ? 'plusieurs' : 'un seul'
Write-Output $mot
