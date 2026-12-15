# Script d'essai du controle de syntaxe : toutes les versions de PowerShell doivent l'accepter.
# Il ne sert qu'aux bancs d'essai du depot : ce n'est pas un outil.
param(
    [string]$Nom = 'essai'
)

function Get-Salut {
    param([string]$Qui)
    if ($Qui -eq '') {
        return 'bonjour'
    }
    return ('bonjour {0}' -f $Qui)
}

Write-Output (Get-Salut -Qui $Nom)
