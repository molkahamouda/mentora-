# Démarre Mentora : service IA (8001, protégé par clé) puis backend (8000).
# Ctrl + C arrête les deux.
# -Reseau : accessible aux autres machines du reseau local (HTTP, sans chiffrement).
# -Docs : documentation interactive FastAPI sur /api/docs (backend) et :8001/docs (service IA).
param([int]$Port = 8000, [int]$PortIA = 8001, [switch]$Reseau, [switch]$Docs)
$racine = $PSScriptRoot
$env:MENTORA_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:MENTORA_IA = "http://127.0.0.1:$PortIA"
$env:MENTORA_DOCS = $(if ($Docs) { '1' } else { '' })
foreach ($p in $Port, $PortIA) {
    if (Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue) {
        Write-Host "Le port $p est deja utilise : arrete d'abord l'ancien serveur." -ForegroundColor Red
        exit 1
    }
}
$ia = Start-Process -FilePath "$racine\ai-service\.venv\Scripts\python.exe" `
    -ArgumentList '-m', 'uvicorn', 'mentora.api:app', '--port', $PortIA `
    -WorkingDirectory "$racine\ai-service" -PassThru -WindowStyle Hidden
try {
    Write-Host "Mentora : http://127.0.0.1:$Port/" -ForegroundColor Green
    if ($Docs) {
        Write-Host "Documentation API : http://127.0.0.1:$Port/api/docs (backend)  et  http://127.0.0.1:$PortIA/docs (service IA)" -ForegroundColor Cyan
    }
    Push-Location "$racine\backend"
    & .\.venv\Scripts\python.exe -m uvicorn app.main:depuis_environnement --factory --port $Port --host $(if ($Reseau) { '0.0.0.0' } else { '127.0.0.1' })
} finally {
    Pop-Location
    taskkill /PID $ia.Id /T /F | Out-Null
}
