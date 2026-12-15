# syntaxe-powershell.ps1 - lecture de la syntaxe des scripts PowerShell du depot
#
# Ce qu'il fait    : il donne chaque script .ps1 et .psm1 a lire a l'analyseur de PowerShell, sans
#                    rien executer, et liste les erreurs de syntaxe.
# Ou le lancer     : a la racine d'une copie du depot, sur une machine de GitHub Actions ou sur un
#                    poste de travail. Lance par Windows PowerShell 5.1 (powershell.exe), il dit si
#                    un script se lit avec le PowerShell livre avec Windows ; lance par PowerShell 7
#                    (pwsh), s'il se lit avec le plus recent.
# Ce qu'il modifie : rien.
# Teste sur        : Windows PowerShell 5.1 (Windows Server 2025) et PowerShell 7.6 (Ubuntu 24.04),
#                    sur les machines de GitHub Actions, le 15 decembre 2026.
#
# Usage :
#   powershell.exe -ExecutionPolicy Bypass -File ".\controle\syntaxe-powershell.ps1"
#   pwsh -File ./controle/syntaxe-powershell.ps1 -Chemin outils,controle
#
# Code de retour : 0 si tout est bon, 1 s'il reste une erreur de syntaxe.

param(
    [string[]]$Chemin = @('outils', 'controle')
)

$ErrorActionPreference = 'Stop'

$edition = 'Windows PowerShell'
if ($PSVersionTable.PSVersion.Major -ge 6) {
    $edition = 'PowerShell'
}
Write-Output ('Syntaxe des scripts PowerShell, lue par {0} {1}' -f $edition, $PSVersionTable.PSVersion)
Write-Output ''

$fichiers = @()
foreach ($entree in $Chemin) {
    foreach ($un in ($entree -split ',')) {
        $un = $un.Trim()
        if ($un -eq '') {
            continue
        }
        if (-not (Test-Path -LiteralPath $un)) {
            Write-Output ('            {0} : chemin absent, rien a lire' -f $un)
            continue
        }
        # Entre @( et ) : une recherche sans resultat donne une liste vide, pas une valeur nulle.
        $fichiers += @(Get-ChildItem -LiteralPath $un -Recurse -File |
                Where-Object { $_.Extension -eq '.ps1' -or $_.Extension -eq '.psm1' })
    }
}
$fichiers = @($fichiers | Sort-Object -Property FullName -Unique)

$bons = 0
$mauvais = 0
foreach ($fichier in $fichiers) {
    $jetons = $null
    $erreurs = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($fichier.FullName, [ref]$jetons, [ref]$erreurs)
    $nom = Resolve-Path -LiteralPath $fichier.FullName -Relative
    if (@($erreurs).Count -gt 0) {
        $mauvais++
        Write-Output ('A CORRIGER  {0} : erreur de syntaxe' -f $nom)
        foreach ($erreur in @($erreurs | Select-Object -First 5)) {
            Write-Output ('              ligne {0} : {1}' -f $erreur.Extent.StartLineNumber, $erreur.Message)
        }
    }
    else {
        $bons++
        Write-Output ('OK          {0}' -f $nom)
    }
}
if ($fichiers.Count -eq 0) {
    Write-Output 'Aucun script PowerShell a lire.'
}
Write-Output ''
Write-Output ('Bilan : {0} bon(s), {1} a corriger' -f $bons, $mauvais)
if ($mauvais -gt 0) {
    exit 1
}
exit 0
