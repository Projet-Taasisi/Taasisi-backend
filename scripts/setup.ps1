# Script de configuration pour Windows (PowerShell)
# Équivalent de setup.sh pour Windows
#
# Usage:
#     .\scripts\setup.ps1                    # Configuration complète
#     .\scripts\setup.ps1 -DockerOnly        # Docker uniquement
#     .\scripts\setup.ps1 -DevOnly           # Environnement dev uniquement
#     .\scripts\setup.ps1 -SeedData          # Inclure les données de test

param(
    [switch]$DockerOnly,
    [switch]$DevOnly,
    [switch]$SeedData,
    [switch]$Help
)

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

if ($Help) {
    Write-Info "Usage: .\scripts\setup.ps1 [options]"
    Write-Info ""
    Write-Info "Options:"
    Write-Info "  -DockerOnly    Configuration Docker uniquement"
    Write-Info "  -DevOnly       Environnement de développement uniquement"
    Write-Info "  -SeedData      Inclure les données de test"
    Write-Info "  -Help          Afficher cette aide"
    exit 0
}

Write-Info "🏫 Configuration de la Plateforme École (Windows)"
Write-Info "=================================================="

# Configuration
$PROJECT_ROOT = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$BACKEND_DIR = Join-Path $PROJECT_ROOT "backend"
$DOCKER_DIR = Join-Path $BACKEND_DIR "docker"

# Function to check prerequisites
function Test-Prerequisites {
    Write-Warning "🔍 Vérification des prérequis..."
    
    # Check Docker
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Error "❌ Docker n'est pas installé. Installez Docker Desktop pour Windows."
        Write-Info "   Télécharger: https://www.docker.com/products/docker-desktop"
        exit 1
    }
    
    # Check Docker Compose
    $dockerComposeVersion = docker compose version 2>$null
    if (-not $dockerComposeVersion) {
        Write-Error "❌ Docker Compose n'est pas disponible"
        Write-Info "   Assurez-vous d'avoir Docker Desktop avec Compose v2+"
        exit 1
    }
    
    # Check Python
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        Write-Error "❌ Python n'est pas installé"
        Write-Info "   Télécharger: https://www.python.org/downloads/"
        exit 1
    }
    
    $pythonVersion = python --version
    Write-Success "✅ Prérequis validés"
    Write-Info "   Docker: $(docker --version)"
    Write-Info "   Docker Compose: $dockerComposeVersion"
    Write-Info "   Python: $pythonVersion"
}

# Function to setup environment files
function Initialize-Environment {
    Write-Warning "📝 Configuration des fichiers d'environnement..."
    
    # Root .env
    $rootEnv = Join-Path $PROJECT_ROOT ".env"
    $rootEnvExample = Join-Path $PROJECT_ROOT ".env.example"
    if (-not (Test-Path $rootEnv) -and (Test-Path $rootEnvExample)) {
        Copy-Item $rootEnvExample $rootEnv
        Write-Success "✅ Créé .env principal"
    }
    
    # Backend .env
    $backendEnv = Join-Path $BACKEND_DIR ".env"
    $backendEnvExample = Join-Path $BACKEND_DIR ".env.example"
    if (-not (Test-Path $backendEnv) -and (Test-Path $backendEnvExample)) {
        Copy-Item $backendEnvExample $backendEnv
        Write-Success "✅ Créé .env backend"
    }
    
    Write-Warning "⚠️  Pensez à configurer les variables d'environnement dans les fichiers .env"
}

# Function to setup Docker environment
function Initialize-Docker {
    Write-Warning "🐳 Configuration de l'environnement Docker..."
    
    Push-Location $DOCKER_DIR
    
    try {
        # Build all services
        Write-Warning "🏗️  Construction des images Docker..."
        docker compose build --parallel
        
        # Start infrastructure services first
        Write-Warning "🚀 Démarrage de l'infrastructure..."
        docker compose up -d redis auth-db school-db evaluation-db communication-db accounting-db reporting-db
        
        # Wait for databases
        Write-Warning "⏳ Attente de l'initialisation des bases de données (10s)..."
        Start-Sleep -Seconds 10
        
        # Start application services
        Write-Warning "🚀 Démarrage des services applicatifs..."
        docker compose up -d
        
        # Wait for services to be ready
        Write-Warning "⏳ Attente du démarrage des services (30s)..."
        Start-Sleep -Seconds 30
        
        # Test services
        Test-Services
    }
    finally {
        Pop-Location
    }
}

# Function to setup development environment
function Initialize-Development {
    Write-Warning "💻 Configuration de l'environnement de développement..."
    
    $venvPath = Join-Path $BACKEND_DIR ".venv"
    
    # Create main virtual environment
    if (-not (Test-Path $venvPath)) {
        Write-Warning "🐍 Création de l'environnement virtuel..."
        Push-Location $BACKEND_DIR
        
        try {
            python -m venv .venv
            
            # Activate and install dependencies
            $activateScript = Join-Path $venvPath "Scripts\Activate.ps1"
            & $activateScript
            
            Write-Warning "📦 Installation des dépendances..."
            python -m pip install --upgrade pip
            pip install -r requirements.txt
            
            $requirementsDev = Join-Path $BACKEND_DIR "requirements-dev.txt"
            if (Test-Path $requirementsDev) {
                pip install -r requirements-dev.txt
            }
            
            deactivate
            Write-Success "✅ Environnement virtuel créé"
        }
        finally {
            Pop-Location
        }
    }
    
    # Setup pre-commit hooks
    $preCommitConfig = Join-Path $BACKEND_DIR ".pre-commit-config.yaml"
    if (Test-Path $preCommitConfig) {
        Write-Warning "🔧 Installation des hooks pre-commit..."
        Push-Location $BACKEND_DIR
        
        try {
            $activateScript = Join-Path $venvPath "Scripts\Activate.ps1"
            & $activateScript
            pip install pre-commit
            pre-commit install
            deactivate
            Write-Success "✅ Hooks pre-commit installés"
        }
        finally {
            Pop-Location
        }
    }
}

# Function to test services
function Test-Services {
    Write-Warning "🧪 Test des services..."
    
    $services = @{
        "8000" = "Gateway"
        "8001" = "Auth Service"
        "8002" = "School Service"
        "8004" = "Evaluation Service"
        "8006" = "Communication Service"
        "8007" = "Comptabilité Service"
        "8009" = "Reporting Service"
    }
    
    foreach ($port in $services.Keys) {
        $name = $services[$port]
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$port/health" -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
            if ($response.StatusCode -eq 200) {
                Write-Success "✅ $name ($port)"
            }
        }
        catch {
            Write-Error "❌ $name ($port)"
        }
    }
}

# Function to seed data
function Initialize-TestData {
    Write-Warning "🌱 Initialisation des données de test..."
    
    Push-Location $BACKEND_DIR
    
    try {
        $venvPath = Join-Path $BACKEND_DIR ".venv"
        $activateScript = Join-Path $venvPath "Scripts\Activate.ps1"
        & $activateScript
        
        # Install faker if not present
        pip install faker requests
        
        # Run seed script
        $seedScript = Join-Path $BACKEND_DIR "scripts\seed_data.py"
        if (Test-Path $seedScript) {
            python $seedScript --env development
            Write-Success "✅ Données de test initialisées"
        }
        
        deactivate
    }
    finally {
        Pop-Location
    }
}

# Function to run tests
function Invoke-Tests {
    Write-Warning "🧪 Exécution des tests..."
    
    Push-Location $BACKEND_DIR
    
    try {
        $venvPath = Join-Path $BACKEND_DIR ".venv"
        $activateScript = Join-Path $venvPath "Scripts\Activate.ps1"
        & $activateScript
        
        # Run comprehensive tests
        python test_docker_complete.py
        
        deactivate
    }
    finally {
        Pop-Location
    }
}

# Function to display summary
function Show-Summary {
    Write-Info ""
    Write-Info "📋 RÉSUMÉ DE LA CONFIGURATION"
    Write-Info "============================="
    
    if ($DockerOnly) {
        Write-Success "✅ Environnement Docker configuré"
    }
    elseif ($DevOnly) {
        Write-Success "✅ Environnement de développement configuré"
    }
    else {
        Write-Success "✅ Configuration complète terminée"
    }
    
    Write-Info ""
    Write-Warning "🚀 COMMANDES UTILES"
    Write-Warning "=================="
    
    Write-Info ""
    Write-Info "Docker:"
    Write-Success "  Démarrer:    cd backend\docker; docker compose up -d"
    Write-Success "  Arrêter:     cd backend\docker; docker compose down"
    Write-Success "  Logs:        cd backend\docker; docker compose logs -f"
    Write-Success "  Rebuild:     cd backend\docker; docker compose build --no-cache"
    
    Write-Info ""
    Write-Info "Développement:"
    Write-Success "  Activer venv:       cd backend; .\.venv\Scripts\Activate.ps1"
    Write-Success "  Tests:              python backend\test_docker_complete.py"
    Write-Success "  Seed data:          python backend\scripts\seed_data.py --env development"
    Write-Success "  Linter:             cd backend; ruff check ."
    
    Write-Info ""
    Write-Info "URLs des services:"
    Write-Success "  Gateway:           http://localhost:8000"
    Write-Success "  Auth Service:      http://localhost:8001/docs"
    Write-Success "  School Service:    http://localhost:8002/docs"
    Write-Success "  Evaluation:        http://localhost:8004/docs"
    Write-Success "  Communication:     http://localhost:8006/docs"
    Write-Success "  Comptabilité:      http://localhost:8007/docs"
    Write-Success "  Reporting:         http://localhost:8009/docs"
    
    if ($SeedData) {
        Write-Info ""
        Write-Success "✅ Données de test initialisées"
    }
    
    Write-Info ""
    Write-Warning "📚 Documentation:"
    Write-Info "  README:            README.md"
    Write-Info "  Guide Windows:     WINDOWS_SETUP.md"
    Write-Info "  Contribution:      CONTRIBUTING.md"
}

# Main execution
function Main {
    Test-Prerequisites
    Initialize-Environment
    
    if ($DockerOnly) {
        Initialize-Docker
    }
    elseif ($DevOnly) {
        Initialize-Development
    }
    else {
        Initialize-Docker
        Initialize-Development
        Invoke-Tests
    }
    
    if ($SeedData) {
        Initialize-TestData
    }
    
    Show-Summary
}

# Execute main function
Main
