# Prépare (ou retire) les données de DÉMONSTRATION pour la soutenance.
#   .\preparer_demo.ps1              6 comptes « Démo … » inscrits au cours, avec 4 semaines d'activité inventée
#   .\preparer_demo.ps1 -Supprimer   retire ces comptes et toute leur activité
#   .\preparer_demo.ps1 -Cours java  un autre cours (publié) que « python »
# Mot de passe des comptes : demo-mentora-2026 (demo1@demo.mentora.tn … demo6@demo.mentora.tn).
# Les calculs (maîtrise, risque, correction du code) sont réels ; seul l'historique est inventé.
param([string]$Cours = "python", [switch]$Supprimer)
$racine = $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$back = "$racine\backend\.venv\Scripts\python.exe"
$ia = "$racine\ai-service\.venv\Scripts\python.exe"
if ($Supprimer) {
    Push-Location "$racine\ai-service"; & $ia -m mentora.demo vider $Cours "$racine\backend\mentora.db"; Pop-Location
    Push-Location "$racine\backend"; & $back -m app.demo supprimer; Pop-Location
} else {
    Push-Location "$racine\backend"; & $back -m app.demo creer $Cours; $ok = $?; Pop-Location
    if (-not $ok) { exit 1 }
    Push-Location "$racine\ai-service"; & $ia -m mentora.demo remplir $Cours "$racine\backend\mentora.db"; Pop-Location
    Write-Host ""
    Write-Host "Prêt. Professeur : Suivi des étudiants et Tableau de classe. Étudiant : demo1@demo.mentora.tn / demo-mentora-2026" -ForegroundColor Green
}
