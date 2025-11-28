# Script de demarrage LOCAL
# Infrastructure Docker + Services Python locaux

$BackendPath = $PSScriptRoot
$VenvActivate = "$BackendPath\.venv\Scripts\Activate.ps1"

Write-Host "Demarrage des services en LOCAL..." -ForegroundColor Cyan
Write-Host ""

# Fonction pour demarrer un service
function Start-Service {
    param([string]$Path, [string]$Name, [int]$Port)
    
    Write-Host "  Demarrage $Name (port $Port)..." -ForegroundColor Green
    
    $cmd = @"
cd '$Path'
& '$VenvActivate'
`$host.ui.RawUI.WindowTitle = '$Name - Port $Port'
`$env:PYTHONPATH='$Path'
uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
"@
    
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd
    Start-Sleep -Seconds 1
}

# Demarrer les services
Start-Service "$BackendPath\microservices\auth-service" "Auth" 8001
Start-Service "$BackendPath\microservices\school-service" "School" 8002
Start-Service "$BackendPath\microservices\evaluation-service" "Evaluation" 8004
Start-Service "$BackendPath\microservices\communication-service" "Communication" 8006
Start-Service "$BackendPath\microservices\comptabilite-service" "Comptabilite" 8007
Start-Service "$BackendPath\microservices\reporting-service" "Reporting" 8009
Start-Service "$BackendPath\microservices\gateway" "Gateway" 8000

Write-Host ""
Write-Host "Tous les services demarrent! Attendez 10-15 secondes..." -ForegroundColor Yellow
Write-Host ""
Write-Host "URLs Documentation:" -ForegroundColor Cyan
Write-Host "  Gateway:  http://localhost:8000/docs" -ForegroundColor White
Write-Host "  Auth:     http://localhost:8001/docs" -ForegroundColor White
Write-Host "  School:   http://localhost:8002/docs" -ForegroundColor White
Write-Host ""
