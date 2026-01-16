# Script de Reparation Automatique de l'Authentification Taasisi
# Usage: .\repare-auth.ps1

Write-Host "--- Demarrage de la reparation de l'authentification ---" -ForegroundColor Cyan

# 1. Mise a jour du code
Write-Host "[1/4] Mise a jour du code (git pull)..." -ForegroundColor Yellow
git checkout develop
git pull origin develop

# 2. Configuration du fichier .env
$envPath = "microservices/auth-service/.env"
$resetVar = "RESET_ADMIN_PASSWORD=true"

Write-Host "[2/4] Configuration de la variable de reinitialisation..." -ForegroundColor Yellow
if (Test-Path $envPath) {
    $content = Get-Content $envPath
    if (-not ($content -match "RESET_ADMIN_PASSWORD")) {
        Add-Content -Path $envPath -Value "`n$resetVar"
        Write-Host "OK: Variable ajoutee au .env existant." -ForegroundColor Green
    }
    else {
        Write-Host "INFO: La variable est deja presente dans le .env." -ForegroundColor Gray
    }
}
else {
    New-Item -Path $envPath -ItemType File -Value $resetVar
    Write-Host "OK: Fichier .env cree avec la variable." -ForegroundColor Green
}

# 3. Redemarrage de Docker
Write-Host "[3/4] Redemarrage du service d'authentification..." -ForegroundColor Yellow
docker-compose -f docker/docker-compose.yml up --build -d auth-service

Write-Host "Attente du demarrage du service (10s)..." -ForegroundColor Gray
Start-Sleep -Seconds 10

# 4. Diagnostic final
Write-Host "[4/4] Analyse des logs pour confirmation..." -ForegroundColor Yellow
$logs = docker-compose -f docker/docker-compose.yml logs --tail 50 auth-service

if ($logs -match "MOT DE PASSE ADMIN") {
    Write-Host "SUCCESS: Le mot de passe a ete reinitialise a 'Admin@123'." -ForegroundColor Green
}
elseif ($logs -match "authentifie avec succes") {
    Write-Host "INFO: Le service est deja operationnel." -ForegroundColor Cyan
}
else {
    Write-Host "WARNING: Verifiez manuellement les logs via 'docker-compose logs auth-service'." -ForegroundColor Yellow
}

Write-Host "--- Procedure terminee. Testez la connexion avec admin / Admin@123 ---" -ForegroundColor Cyan
