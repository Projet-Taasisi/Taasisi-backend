# Script de demarrage LOCAL avec infrastructure Docker
# Lance l'infrastructure (PostgreSQL, Redis, RabbitMQ) via Docker
# puis demarre les services Python localement

$BackendPath = Split-Path -Path $PSScriptRoot -Parent
$DockerDir = "$BackendPath\docker"
$VenvActivate = "$BackendPath\.venv\Scripts\Activate.ps1"

Write-Host "================================================" -ForegroundColor Cyan
Write-Host "  DEMARRAGE LOCAL - Plateforme Ecole" -ForegroundColor Cyan
Write-Host "================================================" -ForegroundColor Cyan
Write-Host ""

# Verifier si Docker est disponible
Write-Host "[1/3] Verification de Docker..." -ForegroundColor Yellow
try {
    docker ps 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERREUR] Docker n'est pas en cours d'execution" -ForegroundColor Red
        Write-Host "         Veuillez demarrer Docker Desktop" -ForegroundColor Yellow
        exit 1
    }
    Write-Host "   Docker est operationnel" -ForegroundColor Green
}
catch {
    Write-Host "[ERREUR] Docker n'est pas installe ou accessible" -ForegroundColor Red
    exit 1
}

# Demarrer l'infrastructure Docker
Write-Host ""
Write-Host "[2/3] Demarrage de l'infrastructure Docker..." -ForegroundColor Yellow
Push-Location $DockerDir
docker compose -f docker-compose.infra.yml up -d
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERREUR] Echec du demarrage de l'infrastructure Docker" -ForegroundColor Red
    Pop-Location
    exit 1
}
Pop-Location

Write-Host "   Attente de l'initialisation des bases de donnees (15s)..." -ForegroundColor Yellow
Start-Sleep -Seconds 15

# Verifier que les services sont prets
Write-Host "   Verification des services d'infrastructure..." -ForegroundColor Yellow
$infraReady = $true
$checks = @(
    @{Name = "PostgreSQL Auth"; Port = 5433 },
    @{Name = "PostgreSQL School"; Port = 5434 },
    @{Name = "PostgreSQL Evaluation"; Port = 5436 },
    @{Name = "PostgreSQL Communication"; Port = 5437 },
    @{Name = "PostgreSQL Accounting"; Port = 5438 },
    @{Name = "PostgreSQL Reporting"; Port = 5435 },
    @{Name = "Redis"; Port = 6300 }
)

foreach ($check in $checks) {
    try {
        $connection = New-Object System.Net.Sockets.TcpClient
        $connection.Connect("localhost", $check.Port)
        $connection.Close()
        Write-Host "   [OK] $($check.Name) (port $($check.Port))" -ForegroundColor Green
    }
    catch {
        Write-Host "   [FAIL] $($check.Name) (port $($check.Port))" -ForegroundColor Red
        $infraReady = $false
    }
}

if (-not $infraReady) {
    Write-Host "[ERREUR] L'infrastructure n'est pas prete. Verifiez Docker." -ForegroundColor Red
    exit 1
}

# Demarrer les services Python
Write-Host ""
Write-Host "[3/3] Demarrage des services Python..." -ForegroundColor Yellow

# Configuration des services avec leurs URLs de base de donnees
$services = @(
    @{
        Name     = "Auth"
        Port     = 8001
        Path     = "$BackendPath\microservices\auth-service"
        DbUrl    = "postgresql://postgres:postgres@localhost:5433/auth_db"
        RedisUrl = "redis://localhost:6300/0"
    },
    @{
        Name     = "School"
        Port     = 8002
        Path     = "$BackendPath\microservices\school-service"
        DbUrl    = "postgresql://postgres:postgres@localhost:5434/school_db"
        RedisUrl = "redis://localhost:6300/1"
    },
    @{
        Name  = "Evaluation"
        Port  = 8004
        Path  = "$BackendPath\microservices\evaluation-service"
        DbUrl = "postgresql://postgres:postgres@localhost:5436/evaluation_db"
    },
    @{
        Name  = "Communication"
        Port  = 8006
        Path  = "$BackendPath\microservices\communication-service"
        DbUrl = "postgresql://postgres:postgres@localhost:5437/communication_db"
    },
    @{
        Name  = "Comptabilite"
        Port  = 8007
        Path  = "$BackendPath\microservices\comptabilite-service"
        DbUrl = "postgresql://postgres:postgres@localhost:5438/accounting_db"
    },
    @{
        Name     = "Reporting"
        Port     = 8009
        Path     = "$BackendPath\microservices\reporting-service"
        DbUrl    = "postgresql+asyncpg://postgres:postgres@localhost:5435/reporting_db"
        RedisUrl = "redis://localhost:6300/2"
    },
    @{
        Name  = "Gateway"
        Port  = 8000
        Path  = "$BackendPath\microservices\gateway"
        DbUrl = ""
    }
)

foreach ($service in $services) {
    Write-Host "   Demarrage $($service.Name) (port $($service.Port))..." -ForegroundColor Green
    
    $envVars = @"
`$env:DATABASE_URL='$($service.DbUrl)'
`$env:PYTHONPATH='$($service.Path)'
`$env:JWT_SECRET_KEY='a-tres-longue-cle-secrete-aleatoire-pour-le-developpement'
`$env:JWT_ALGORITHM='HS256'
`$env:JWT_EXPIRATION_MINUTES='30'
`$env:RABBITMQ_URL='amqp://guest:guest@localhost:5672/'
`$env:RABBITMQ_HOST='localhost'
"@
    
    if ($service.RedisUrl) {
        $envVars += "`n`$env:REDIS_URL='$($service.RedisUrl)'"
    }
    
    # URLs des autres services (pour inter-service communication)
    $envVars += @"

`$env:AUTH_SERVICE_URL='http://localhost:8001'
`$env:SCHOOL_SERVICE_URL='http://localhost:8002'
`$env:EVALUATION_SERVICE_URL='http://localhost:8004'
`$env:COMMUNICATION_SERVICE_URL='http://localhost:8006'
`$env:ACCOUNTING_SERVICE_URL='http://localhost:8007'
"@
    
    $cmd = @"
cd '$($service.Path)'
& '$VenvActivate'
`$host.ui.RawUI.WindowTitle = '$($service.Name) Service - Port $($service.Port)'
$envVars
uvicorn app.main:app --host 0.0.0.0 --port $($service.Port) --reload
"@
    
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd
    Start-Sleep -Milliseconds 500
}

Write-Host ""
Write-Host "================================================" -ForegroundColor Cyan
Write-Host "  TOUS LES SERVICES SONT EN COURS DE DEMARRAGE" -ForegroundColor Green
Write-Host "================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Attendez 15-30 secondes pour que tous les services soient prets." -ForegroundColor Yellow
Write-Host ""
Write-Host "URLs Documentation:" -ForegroundColor Cyan
Write-Host "   Gateway:       http://localhost:8000/docs" -ForegroundColor White
Write-Host "   Auth:          http://localhost:8001/docs" -ForegroundColor White
Write-Host "   School:        http://localhost:8002/docs" -ForegroundColor White
Write-Host "   Evaluation:    http://localhost:8004/docs" -ForegroundColor White
Write-Host "   Communication: http://localhost:8006/docs" -ForegroundColor White
Write-Host "   Comptabilite:  http://localhost:8007/docs" -ForegroundColor White
Write-Host "   Reporting:     http://localhost:8009/docs" -ForegroundColor White
Write-Host ""
Write-Host "Infrastructure:" -ForegroundColor Cyan
Write-Host "   RabbitMQ UI:   http://localhost:15672 (guest/guest)" -ForegroundColor White
Write-Host ""
Write-Host "Pour arreter:" -ForegroundColor Yellow
Write-Host "   1. Fermez les fenetres PowerShell des services" -ForegroundColor White
Write-Host "   2. cd docker && docker compose -f docker-compose.infra.yml down" -ForegroundColor White
Write-Host ""
