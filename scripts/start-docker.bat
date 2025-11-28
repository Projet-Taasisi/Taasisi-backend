@echo off
REM Script de démarrage rapide Docker pour Windows (CMD)
REM Alternative au script PowerShell pour ceux qui préfèrent CMD

echo.
echo ====================================
echo   Demarrage - Plateforme Ecole
echo ====================================
echo.

REM Configuration
set SCRIPT_DIR=%~dp0
set BACKEND_DIR=%SCRIPT_DIR%..
set DOCKER_DIR=%BACKEND_DIR%\docker

REM Vérifier que Docker est disponible
docker --version >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Docker n'est pas installe ou n'est pas en cours d'execution
    echo           Veuillez installer Docker Desktop pour Windows
    pause
    exit /b 1
)

REM Vérifier que Docker est en cours d'exécution
docker ps >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Docker n'est pas en cours d'execution
    echo           Veuillez demarrer Docker Desktop
    pause
    exit /b 1
)

echo [INFO] Demarrage de tous les services...
cd /d "%DOCKER_DIR%"

REM Démarrer les services
docker compose up -d --build
if errorlevel 1 (
    echo [ERREUR] Echec du demarrage des services
    pause
    exit /b 1
)

echo.
echo [INFO] Attente de l'initialisation (30 secondes)...
timeout /t 30 /nobreak >nul

echo.
echo [INFO] Verification des services...
echo.

REM Fonction pour tester un service
call :test_service 8000 "Gateway"
call :test_service 8001 "Auth Service"
call :test_service 8002 "School Service"
call :test_service 8004 "Evaluation Service"
call :test_service 8006 "Communication Service"
call :test_service 8007 "Comptabilite Service"
call :test_service 8009 "Reporting Service"

echo.
echo ====================================
echo   Services Demarres
echo ====================================
echo.
echo Acces rapide:
echo   - API Gateway:    http://localhost:8000
echo   - Documentation:  http://localhost:8000/docs
echo   - Auth Service:   http://localhost:8001/docs
echo.
echo Pour arreter:
echo   cd backend\docker
echo   docker compose down
echo.

pause
exit /b 0

:test_service
set port=%1
set name=%2
curl -s -f http://localhost:%port%/health >nul 2>&1
if errorlevel 1 (
    echo   [X] %name% ^(http://localhost:%port%^) - Non disponible
) else (
    echo   [OK] %name% ^(http://localhost:%port%^)
)
exit /b 0
