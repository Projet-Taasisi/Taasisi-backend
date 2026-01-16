# Script de Réparation Automatique de l'Authentification Taasisi
# Usage: .\repare-auth.ps1

Write-Host "🚀 Démarrage de la réparation de l'authentification..." -ForegroundColor Cyan

# 1. Mise à jour du code
Write-Host "📥 Mise à jour du code (git pull)..." -ForegroundColor Yellow
git checkout develop
git pull origin develop

# 2. Configuration du fichier .env
$envPath = "microservices/auth-service/.env"
$resetVar = "RESET_ADMIN_PASSWORD=true"

Write-Host "⚙️  Configuration de la variable de réinitialisation..." -ForegroundColor Yellow
if (Test-Path $envPath) {
    if (-not (Select-String -Path $envPath -Pattern "RESET_ADMIN_PASSWORD")) {
        Add-Content -Path $envPath -Value "`n$resetVar"
        Write-Host "✅ Variable ajoutée au .env existant." -ForegroundColor Green
    } else {
        Write-Host "ℹ️  La variable est déjà présente dans le .env." -ForegroundColor Gray
    }
} else {
    New-Item -Path $envPath -ItemType File -Value $resetVar
    Write-Host "✅ Fichier .env créé avec la variable." -ForegroundColor Green
}

# 3. Redémarrage de Docker
Write-Host "🐳 Redémarrage du service d'authentification..." -ForegroundColor Yellow
docker-compose -f docker/docker-compose.yml up --build -d auth-service

Write-Host "⏳ Attente du démarrage du service (10s)..." -ForegroundColor Gray
Start-Sleep -Seconds 10

# 4. Diagnostic final
Write-Host "🔍 Analyse des logs pour confirmation..." -ForegroundColor Yellow
$logs = docker-compose -f docker/docker-compose.yml logs --tail 50 auth-service

if ($logs -match "MOT DE PASSE ADMIN RÉINITIALISÉ") {
    Write-Host "✨ SUCCÈS : Le mot de passe a été réinitialisé à 'Admin@123'." -ForegroundColor Green
} elseif ($logs -match "authentifié avec succès") {
    Write-Host "✨ INFO : Le service est déjà opérationnel." -ForegroundColor Cyan
} else {
    Write-Host "⚠️  Attention : Vérifiez manuellement les logs via 'docker-compose logs auth-service'." -ForegroundColor Yellow
}

Write-Host "`n🏁 Procédure terminée. Testez la connexion avec admin / Admin@123" -ForegroundColor Cyan
