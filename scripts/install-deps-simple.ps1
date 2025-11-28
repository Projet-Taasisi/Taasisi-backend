# Script d'installation simplifié des dépendances
# Version sans emojis pour compatibilité PowerShell

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  Installation des Dependances" -ForegroundColor Cyan
Write-Host "  Plateforme Ecole" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

$BACKEND_DIR = Split-Path -Parent $PSScriptRoot
$VENV_PATH = Join-Path $BACKEND_DIR ".venv"

# 1. Verifier Python
Write-Host "[1/6] Verification de Python..." -ForegroundColor Yellow
try {
    $pythonVersion = python --version 2>&1
    Write-Host "OK - Python detecte: $pythonVersion" -ForegroundColor Green
}
catch {
    Write-Host "ERREUR - Python non trouve" -ForegroundColor Red
    Write-Host "Telecharger: https://www.python.org/downloads/" -ForegroundColor White
    exit 1
}

# 2. Creer environnement virtuel
Write-Host "" 
Write-Host "[2/6] Creation de l'environnement virtuel..." -ForegroundColor Yellow

if (-not (Test-Path $VENV_PATH)) {
    python -m venv $VENV_PATH
    Write-Host "OK - Environnement virtuel cree" -ForegroundColor Green
}
else {
    Write-Host "OK - Environnement virtuel existant" -ForegroundColor Green
}

# 3. Activer l'environnement virtuel
Write-Host ""
Write-Host "[3/6] Activation de l'environnement virtuel..." -ForegroundColor Yellow
$activateScript = Join-Path $VENV_PATH "Scripts\Activate.ps1"

if (Test-Path $activateScript) {
    & $activateScript
    Write-Host "OK - Environnement virtuel active" -ForegroundColor Green
}
else {
    Write-Host "ERREUR - Script d'activation non trouve" -ForegroundColor Red
    exit 1
}

# 4. Mettre à jour pip
Write-Host ""
Write-Host "[4/6] Mise a jour de pip..." -ForegroundColor Yellow
python -m pip install --upgrade pip --quiet
Write-Host "OK - pip mis a jour" -ForegroundColor Green

# 5. Installer dépendances principales
Write-Host ""
Write-Host "[5/6] Installation des dependances principales..." -ForegroundColor Yellow
Push-Location $BACKEND_DIR

$requirementsFile = Join-Path $BACKEND_DIR "requirements.txt"
if (Test-Path $requirementsFile) {
    pip install -r requirements.txt
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host "OK - Dependances principales installees" -ForegroundColor Green
    }
    else {
        Write-Host "ERREUR - Echec de l'installation" -ForegroundColor Red
        Pop-Location
        exit 1
    }
}

Pop-Location

# 6. Installer outils de développement
Write-Host ""
Write-Host "[6/6] Installation des outils de developpement..." -ForegroundColor Yellow

$devPackages = @(
    "ruff",
    "black",
    "isort",
    "pytest",
    "pytest-cov",
    "httpx",
    "pre-commit",
    "faker",
    "requests"
)

foreach ($package in $devPackages) {
    pip install $package --quiet
}

Write-Host "OK - Outils de developpement installes" -ForegroundColor Green

# Installation des hooks pre-commit
Write-Host ""
Write-Host "Configuration des hooks pre-commit..." -ForegroundColor Yellow
Push-Location $BACKEND_DIR

try {
    pre-commit install 2>&1 | Out-Null
    Write-Host "OK - Hooks pre-commit installes" -ForegroundColor Green
}
catch {
    Write-Host "ATTENTION - Pre-commit non disponible" -ForegroundColor Yellow
}

Pop-Location

# Verification
Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  Verification des Installations" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

$criticalPackages = @("fastapi", "uvicorn", "sqlalchemy", "pydantic", "alembic")

foreach ($package in $criticalPackages) {
    try {
        $version = pip show $package 2>&1 | Select-String "Version:"
        if ($version) {
            $versionNum = $version -replace '.*Version: ', ''
            Write-Host "  OK  $package : $versionNum" -ForegroundColor Green
        }
    }
    catch {
        Write-Host "  ERREUR  $package : Non installe" -ForegroundColor Red
    }
}

# Résumé
Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  Installation Terminee!" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Prochaines etapes:" -ForegroundColor Yellow
Write-Host "  1. Demarrer Docker:    .\scripts\start-docker.ps1" -ForegroundColor White
Write-Host "  2. Lancer les tests:   pytest tests/" -ForegroundColor White
Write-Host "  3. Verifier le code:   ruff check ." -ForegroundColor White
Write-Host ""
Write-Host "Pour reactiver l'environnement virtuel plus tard:" -ForegroundColor Yellow
Write-Host "  .\.venv\Scripts\Activate.ps1" -ForegroundColor White
Write-Host ""
