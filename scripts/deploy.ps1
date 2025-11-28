# Script de déploiement pour Windows (PowerShell)
# Équivalent de deploy.sh pour Windows
#
# Usage: .\scripts\deploy.ps1

# Colors for terminal output
function Write-ColorOutput($ForegroundColor) {
    $fc = $host.UI.RawUI.ForegroundColor
    $host.UI.RawUI.ForegroundColor = $ForegroundColor
    if ($args) {
        Write-Output $args
    }
    $host.UI.RawUI.ForegroundColor = $fc
}

function Write-Success { Write-ColorOutput Green $args }
function Write-Warning { Write-ColorOutput Yellow $args }
function Write-Error { Write-ColorOutput Red $args }
function Write-Info { Write-ColorOutput Cyan $args }

Write-Success "🚀 Démarrage du déploiement - Système de Gestion Scolaire"
Write-Info "=========================================================="

# Configuration
$PROJECT_ROOT = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$BACKEND_DIR = Join-Path $PROJECT_ROOT "backend"
$DOCKER_DIR = Join-Path $BACKEND_DIR "docker"

# Check if .env file exists
$envFile = Join-Path $BACKEND_DIR ".env"
if (-not (Test-Path $envFile)) {
    Write-Error "❌ Erreur: fichier .env non trouvé."
    Write-Warning "   Veuillez exécuter: .\scripts\setup.ps1"
    exit 1
}

# Navigate to docker directory
Push-Location $DOCKER_DIR

try {
    # Build Docker images
    Write-Warning "🏗️  Construction des images Docker..."
    docker compose build
    
    if ($LASTEXITCODE -ne 0) {
        Write-Error "❌ Échec de la construction des images Docker"
        exit 1
    }
    
    # Deploy with Docker Compose
    Write-Warning "🚀 Déploiement des services avec Docker Compose..."
    docker compose up -d
    
    if ($LASTEXITCODE -ne 0) {
        Write-Error "❌ Échec du déploiement des services"
        exit 1
    }
    
    # Wait for services to start
    Write-Warning "⏳ Attente du démarrage des services (30s)..."
    Start-Sleep -Seconds 30
    
    # Check service status
    Write-Warning "🔍 Vérification du statut des services..."
    docker compose ps
    
    Write-Success ""
    Write-Success "✅ Déploiement terminé avec succès!"
    Write-Info ""
    Write-Warning "🌐 Services en cours d'exécution:"
    Write-Info "   - Gateway:        http://localhost:8000"
    Write-Info "   - Documentation:  http://localhost:8000/docs"
    Write-Info ""
    Write-Warning "📊 Pour surveiller les logs:"
    Write-Success "   docker compose logs -f"
    Write-Info ""
    Write-Warning "🛑 Pour arrêter tous les services:"
    Write-Success "   docker compose down"
}
catch {
    Write-Error "❌ Erreur lors du déploiement: $_"
    exit 1
}
finally {
    Pop-Location
}
