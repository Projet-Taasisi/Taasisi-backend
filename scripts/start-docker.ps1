# Script de démarrage rapide Docker pour Windows
# Démarrage simple sans configuration complète
#
# Usage: .\scripts\start-docker.ps1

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

Write-Info "🏫 Démarrage rapide - Plateforme École"
Write-Info "======================================"

# Configuration
$SCRIPT_DIR = Split-Path -Parent $PSScriptRoot
$DOCKER_DIR = Join-Path $SCRIPT_DIR "docker"

# Check Docker is running
try {
    docker ps | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Error "❌ Docker n'est pas en cours d'exécution"
        Write-Warning "   Veuillez démarrer Docker Desktop"
        exit 1
    }
}
catch {
    Write-Error "❌ Impossible de se connecter à Docker"
    Write-Warning "   Assurez-vous que Docker Desktop est installé et en cours d'exécution"
    exit 1
}

# Navigate to docker directory
Push-Location $DOCKER_DIR

try {
    Write-Warning "🚀 Démarrage de tous les services..."
    docker compose up -d --build
    
    if ($LASTEXITCODE -ne 0) {
        Write-Error "❌ Échec du démarrage des services"
        exit 1
    }
    
    Write-Warning "⏳ Attente de l'initialisation (30s)..."
    Start-Sleep -Seconds 30
    
    # Test services
    Write-Warning "🧪 Vérification des services..."
    
    $services = @{
        "8000" = "Gateway"
        "8001" = "Auth Service"
        "8002" = "School Service"
        "8004" = "Evaluation Service"
        "8006" = "Communication Service"
        "8007" = "Comptabilité Service"
        "8009" = "Reporting Service"
    }
    
    $allHealthy = $true
    foreach ($port in $services.Keys) {
        $name = $services[$port]
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$port/health" -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
            if ($response.StatusCode -eq 200) {
                Write-Success "   ✅ $name (http://localhost:$port)"
            }
        }
        catch {
            Write-Error "   ❌ $name (http://localhost:$port) - Non disponible"
            $allHealthy = $false
        }
    }
    
    Write-Info ""
    if ($allHealthy) {
        Write-Success "✅ Tous les services sont opérationnels!"
    }
    else {
        Write-Warning "⚠️  Certains services ont échoué. Vérifiez les logs:"
        Write-Info "   docker compose logs -f"
    }
    
    Write-Info ""
    Write-Warning "📚 Accès rapide:"
    Write-Success "   - API Gateway:    http://localhost:8000"
    Write-Success "   - Documentation:  http://localhost:8000/docs"
    Write-Success "   - Auth Service:   http://localhost:8001/docs"
    Write-Success "   - School Service: http://localhost:8002/docs"
    
    Write-Info ""
    Write-Warning "🛑 Pour arrêter:"
    Write-Success "   cd backend\docker"
    Write-Success "   docker compose down"
}
catch {
    Write-Error "❌ Erreur lors du démarrage: $_"
    exit 1
}
finally {
    Pop-Location
}
