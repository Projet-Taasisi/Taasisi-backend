# Script d'installation des dépendances pour Windows
# Installation complète de toutes les dépendances Python nécessaires

param(
    [switch]$SkipVenv,
    [switch]$DevOnly,
    [switch]$Help
)

# Colors
function Write-Success { Write-Host $args -ForegroundColor Green }
function Write-Warning { Write-Host $args -ForegroundColor Yellow }
function Write-Error { Write-Host $args -ForegroundColor Red }
function Write-Info { Write-Host $args -ForegroundColor Cyan }

if ($Help) {
    Write-Info "Usage: .\scripts\install-dependencies.ps1 [options]"
    Write-Info ""
    Write-Info "Options:"
    Write-Info "  -SkipVenv    Ne pas créer/activer l'environnement virtuel"
    Write-Info "  -DevOnly     Installer uniquement les dépendances de développement"
    Write-Info "  -Help        Afficher cette aide"
    exit 0
}

Write-Info ""
Write-Info "=========================================="
Write-Info "  Installation des Dépendances"
Write-Info "  Plateforme École"
Write-Info "=========================================="
Write-Info ""

$BACKEND_DIR = Split-Path -Parent $PSScriptRoot
$VENV_PATH = Join-Path $BACKEND_DIR ".venv"

# Vérifier Python
Write-Warning "[INFO] Verification de Python..."
try {
    $pythonVersion = python --version 2>&1
    Write-Success "✅ Python détecté: $pythonVersion"
    
    # Vérifier version minimale
    if ($pythonVersion -match "Python (\d+)\.(\d+)") {
        $major = [int]$matches[1]
        $minor = [int]$matches[2]
        
        if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 9)) {
            Write-Error "❌ Python 3.9+ requis. Version détectée: $pythonVersion"
            Write-Info "   Télécharger: https://www.python.org/downloads/"
            exit 1
        }
    }
}
catch {
    Write-Error "❌ Python n'est pas installé ou n'est pas dans le PATH"
    Write-Info "   Télécharger: https://www.python.org/downloads/"
    exit 1
}

# Créer/activer environnement virtuel
if (-not $SkipVenv) {
    Write-Warning "🐍 Configuration de l'environnement virtuel..."
    
    if (-not (Test-Path $VENV_PATH)) {
        Write-Info "   Création de l'environnement virtuel..."
        python -m venv $VENV_PATH
        
        if ($LASTEXITCODE -ne 0) {
            Write-Error "❌ Échec de la création de l'environnement virtuel"
            exit 1
        }
        
        Write-Success "✅ Environnement virtuel créé"
    }
    else {
        Write-Info "   Environnement virtuel existant détecté"
    }
    
    # Activer l'environnement virtuel
    Write-Info "   Activation de l'environnement virtuel..."
    $activateScript = Join-Path $VENV_PATH "Scripts\Activate.ps1"
    
    if (Test-Path $activateScript) {
        & $activateScript
        Write-Success "✅ Environnement virtuel activé"
    }
    else {
        Write-Error "❌ Script d'activation non trouvé"
        exit 1
    }
}

# Mettre à jour pip
Write-Warning "📦 Mise à jour de pip..."
python -m pip install --upgrade pip --quiet

if ($LASTEXITCODE -eq 0) {
    $pipVersion = pip --version
    Write-Success "✅ pip mis à jour: $pipVersion"
}
else {
    Write-Error "❌ Échec de la mise à jour de pip"
}

# Installer les dépendances principales
if (-not $DevOnly) {
    Write-Warning "📚 Installation des dépendances principales..."
    Write-Info ""
    
    Push-Location $BACKEND_DIR
    
    $requirementsFile = Join-Path $BACKEND_DIR "requirements.txt"
    if (Test-Path $requirementsFile) {
        Write-Info "   Installation depuis requirements.txt..."
        pip install -r requirements.txt
        
        if ($LASTEXITCODE -eq 0) {
            Write-Success "✅ Dépendances principales installées"
        }
        else {
            Write-Error "❌ Échec de l'installation des dépendances principales"
            Pop-Location
            exit 1
        }
    }
    else {
        Write-Warning "⚠️  requirements.txt non trouvé"
    }
    
    Pop-Location
}

# Installer les outils de développement
Write-Warning "🔧 Installation des outils de développement..."
Write-Info ""

$devPackages = @(
    "ruff==0.1.3",
    "black==23.9.1",
    "isort==5.12.0",
    "pytest",
    "pytest-cov",
    "pytest-asyncio",
    "httpx",
    "mypy",
    "pre-commit",
    "detect-secrets",
    "faker",
    "requests"
)

foreach ($package in $devPackages) {
    $packageName = $package.Split("==")[0]
    Write-Info "   Installation de $packageName..."
    pip install $package --quiet
    
    if ($LASTEXITCODE -eq 0) {
        Write-Success "      ✅ $packageName"
    }
    else {
        Write-Warning "      ⚠️  Échec de $packageName (non critique)"
    }
}

Write-Success ""
Write-Success "✅ Outils de développement installés"

# Installer les hooks pre-commit
if (-not $SkipVenv) {
    Write-Warning "🔗 Configuration des hooks pre-commit..."
    
    $preCommitConfig = Join-Path $BACKEND_DIR ".pre-commit-config.yaml"
    if (Test-Path $preCommitConfig) {
        Push-Location $BACKEND_DIR
        
        try {
            pre-commit install 2>&1 | Out-Null
            
            if ($LASTEXITCODE -eq 0) {
                Write-Success "✅ Hooks pre-commit installés"
            }
            else {
                Write-Warning "⚠️  Échec de l'installation des hooks (non critique)"
            }
        }
        catch {
            Write-Warning "⚠️  Pre-commit non disponible (non critique)"
        }
        
        Pop-Location
    }
}

# Vérifier les installations
Write-Warning ""
Write-Warning "🧪 Vérification des installations..."
Write-Info ""

$criticalPackages = @("fastapi", "uvicorn", "sqlalchemy", "pydantic", "alembic")

$allInstalled = $true
foreach ($package in $criticalPackages) {
    try {
        $version = pip show $package 2>&1 | Select-String "Version:"
        if ($version) {
            Write-Success "   ✅ $package : $($version -replace '.*Version: ', '')"
        }
        else {
            Write-Error "   ❌ $package : Non installé"
            $allInstalled = $false
        }
    }
    catch {
        Write-Error "   ❌ $package : Non installé"
        $allInstalled = $false
    }
}

# Afficher résumé
Write-Info ""
Write-Info "=========================================="
Write-Info "  Résumé de l'Installation"
Write-Info "=========================================="
Write-Info ""

if ($allInstalled) {
    Write-Success "✅ Toutes les dépendances critiques sont installées !"
}
else {
    Write-Warning "⚠️  Certaines dépendances critiques manquent"
}

Write-Info ""
Write-Info "Packages installés:"
pip list | Select-String -Pattern "fastapi|uvicorn|sqlalchemy|pydantic|alembic|ruff|black|pytest"

Write-Info ""
Write-Info "=========================================="
Write-Info "  Prochaines Étapes"
Write-Info "=========================================="
Write-Info ""

if (-not $SkipVenv) {
    Write-Success "✅ L'environnement virtuel est activé"
    Write-Info ""
    Write-Info "Pour désactiver:"
    Write-Info "   deactivate"
    Write-Info ""
    Write-Info "Pour réactiver plus tard:"
    Write-Info "   .\.venv\Scripts\Activate.ps1"
}

Write-Info ""
Write-Info "Commandes utiles:"
Write-Success "   Démarrer Docker:     .\scripts\start-docker.ps1"
Write-Success "   Lancer les tests:    pytest tests/"
Write-Success "   Vérifier le code:    ruff check ."
Write-Success "   Formater le code:    black ."
Write-Info ""

Write-Success "🎉 Installation terminée avec succès !"
Write-Info ""
