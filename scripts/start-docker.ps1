# Script de demarrage rapide Docker pour Windows
# Demarrage simple sans configuration complete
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

function Write-SuccessMsg { Write-ColorOutput Green $args }
function Write-WarningMsg { Write-ColorOutput Yellow $args }
function Write-ErrorMsg { Write-ColorOutput Red $args }
function Write-InfoMsg { Write-ColorOutput Cyan $args }

Write-InfoMsg "[ECOLE] Demarrage rapide - Plateforme Ecole"
Write-InfoMsg "============================================"

# Configuration
$SCRIPT_DIR = Split-Path -Parent $PSScriptRoot
$DOCKER_DIR = Join-Path $SCRIPT_DIR "docker"

# Check Docker is running
try {
    docker ps | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-ErrorMsg "[ERREUR] Docker n'est pas en cours d'execution"
        Write-WarningMsg "   Veuillez demarrer Docker Desktop"
        exit 1
    }
}
catch {
    Write-ErrorMsg "[ERREUR] Impossible de se connecter a Docker"
    Write-WarningMsg "   Assurez-vous que Docker Desktop est installe et en cours d'execution"
    exit 1
}

# Navigate to docker directory
Push-Location $DOCKER_DIR

try {
    Write-WarningMsg "[START] Demarrage de tous les services..."
    docker compose up -d --build
    
    if ($LASTEXITCODE -ne 0) {
        Write-ErrorMsg "[ERREUR] Echec du demarrage des services"
        exit 1
    }
    
    Write-WarningMsg "[WAIT] Attente de l'initialisation (30s)..."
    Start-Sleep -Seconds 30
    
    # Test services
    Write-WarningMsg "[TEST] Verification des services..."
    
    $services = @{
        "8000" = "Gateway"
        "8001" = "Auth Service"
        "8002" = "School Service"
        "8004" = "Evaluation Service"
        "8006" = "Communication Service"
        "8007" = "Comptabilite Service"
        "8009" = "Reporting Service"
    }
    
    $allHealthy = $true
    foreach ($port in $services.Keys) {
        $name = $services[$port]
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$port/health" -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
            if ($response.StatusCode -eq 200) {
                Write-SuccessMsg "   [OK] $name (http://localhost:$port)"
            }
        }
        catch {
            Write-ErrorMsg "   [FAIL] $name (http://localhost:$port) - Non disponible"
            $allHealthy = $false
        }
    }
    
    Write-InfoMsg ""
    if ($allHealthy) {
        Write-SuccessMsg "[SUCCESS] Tous les services sont operationnels!"
    }
    else {
        Write-WarningMsg "[WARNING] Certains services ont echoue. Verifiez les logs:"
        Write-InfoMsg "   docker compose logs -f"
    }
    
    Write-InfoMsg ""
    Write-WarningMsg "[INFO] Acces rapide:"
    Write-SuccessMsg "   - API Gateway:    http://localhost:8000"
    Write-SuccessMsg "   - Documentation:  http://localhost:8000/docs"
    Write-SuccessMsg "   - Auth Service:   http://localhost:8001/docs"
    Write-SuccessMsg "   - School Service: http://localhost:8002/docs"
    
    Write-InfoMsg ""
    Write-WarningMsg "[STOP] Pour arreter:"
    Write-SuccessMsg "   cd docker"
    Write-SuccessMsg "   docker compose down"
}
catch {
    Write-ErrorMsg "[ERREUR] Erreur lors du demarrage: $_"
    exit 1
}
finally {
    Pop-Location
}
