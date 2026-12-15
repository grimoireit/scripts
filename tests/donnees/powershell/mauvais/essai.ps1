# Script d'essai du controle de syntaxe : une accolade manque, toutes les versions doivent le refuser.
# Il ne sert qu'aux bancs d'essai du depot : ce n'est pas un outil, et il ne se lance pas.
function Get-Salut {
    param([string]$Qui)
    if ($Qui -eq '') {
        return 'bonjour'
    return ('bonjour {0}' -f $Qui)
}

Write-Output (Get-Salut -Qui 'essai')
