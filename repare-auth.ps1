# Script de Reparation Automatique - Version Infaillible
# Ce script ne contient aucun caractere special pour eviter les erreurs d'encodage.

Write-Host "----------------------------------------------------"
Write-Host "REPARATION AUTHENTIFICATION TAASISI"
Write-Host "----------------------------------------------------"

# 1. Mise a jour du code
Write-Host "[1/4] Git Pull..."
git checkout develop
git pull origin develop

# 2. Configuration .env
$envFile = "microservices/auth-service/.env"
if (-not (Test-Path $envFile)) {
    New-Item -Path $envFile -ItemType File
}

$hasVar = Select-String -Path $envFile -Pattern "RESET_ADMIN_PASSWORD=true"
if (-not $hasVar) {
    Add-Content -Path $envFile -Value "RESET_ADMIN_PASSWORD=true"
    Write-Host "OK: RESET_ADMIN_PASSWORD=true ajoute au .env"
}

# 3. Restart Docker
Write-Host "[3/4] Docker Restart..."
docker-compose -f docker/docker-compose.yml up --build -d auth-service

Write-Host "Attente de 10 secondes..."
Start-Sleep -Seconds 10

# 4. Diagnostic
Write-Host "[4/4] Verification des logs..."
$logs = docker-compose -f docker/docker-compose.yml logs --tail 20 auth-service
Write-Host "--- LOGS DU SERVICE ---"
Write-Host $logs
Write-Host "-----------------------"

if ($logs -match "MOT DE PASSE ADMIN") {
    Write-Host "RESULTAT: Mot de passe admin repare avec succes!" -ForegroundColor Green
}
else {
    Write-Host "RESULTAT: Verifiez les logs ci-dessus. Si 'admin' n'est pas trouve, contactez le dev backend." -ForegroundColor Yellow
}

Write-Host "TERMINE. Testez avec : admin / Admin@123"
