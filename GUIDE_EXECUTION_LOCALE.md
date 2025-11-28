# 💻 GUIDE D'EXÉCUTION EN LOCAL (Sans Docker)

**Date**: 25 octobre 2025  
**Système d'exploitation**: Windows  
**Python**: 3.9+  

---

## 🎯 OBJECTIF

Ce guide vous permet d'exécuter la plateforme école **en mode local** sur votre machine Windows, sans utiliser Docker. Cela est utile pour:

- 🔧 Développement et débogage
- 🧪 Tests unitaires et d'intégration
- 📚 Apprentissage de l'architecture
- 🚀 Performance optimale (accès direct aux ressources)

---

## 📋 PRÉREQUIS

### 1. Logiciels nécessaires

| Logiciel | Version | Téléchargement |
|----------|---------|----------------|
| **Python** | 3.9 - 3.12 | https://www.python.org/downloads/ |
| **PostgreSQL** | 14+ | https://www.postgresql.org/download/windows/ |
| **Redis** | 7+ | https://github.com/microsoftarchive/redis/releases |
| **Git** | 2.30+ | https://git-scm.com/downloads |

### 2. Outils optionnels (recommandés)

- **pgAdmin 4** : Interface graphique pour PostgreSQL
- **Redis Commander** : Interface pour Redis (`npm install -g redis-commander`)
- **Postman** : Test des API
- **VS Code** : Éditeur de code avec extensions Python

---

## 🔧 INSTALLATION DES PRÉREQUIS

### Étape 1: Python

```powershell
# Vérifier l'installation
python --version
# Doit afficher: Python 3.9.x ou supérieur

# Vérifier pip
pip --version
```

**Si Python n'est pas installé:**
1. Télécharger depuis python.org
2. ✅ Cocher "Add Python to PATH" pendant l'installation
3. Redémarrer le terminal

### Étape 2: PostgreSQL

```powershell
# Vérifier l'installation
psql --version
# Doit afficher: psql (PostgreSQL) 14.x
```

**Installation PostgreSQL:**
1. Télécharger l'installateur Windows
2. Définir le mot de passe `postgres` (ou autre, à noter)
3. Port par défaut: `5432`
4. Installer Stack Builder (optionnel)

**Configuration après installation:**

```powershell
# Se connecter à PostgreSQL
psql -U postgres

# Créer les bases de données
CREATE DATABASE auth_db;
CREATE DATABASE school_db;
CREATE DATABASE evaluation_db;
CREATE DATABASE communication_db;
CREATE DATABASE accounting_db;
CREATE DATABASE reporting_db;

# Vérifier
\l
\q
```

### Étape 3: Redis

```powershell
# Option 1: Via Chocolatey (recommandé)
choco install redis-64

# Option 2: Téléchargement manuel
# Télécharger depuis GitHub (Microsoft Archive)
# Extraire dans C:\Program Files\Redis

# Démarrer Redis
redis-server

# Dans un autre terminal, tester
redis-cli
ping
# Doit afficher: PONG
```

**Démarrer Redis en arrière-plan (service Windows):**

```powershell
# Installer comme service
redis-server --service-install

# Démarrer le service
redis-server --service-start

# Vérifier le statut
redis-server --service-status
```

### Étape 4: RabbitMQ (Optionnel)

RabbitMQ n'est pas strictement nécessaire pour le développement de base.

```powershell
# Installation via Chocolatey
choco install rabbitmq

# Démarrer RabbitMQ
rabbitmq-server

# Interface de gestion: http://localhost:15672
# User/Pass par défaut: guest/guest
```

---

## 📦 INSTALLATION DU PROJET

### Étape 1: Cloner le repository

```powershell
# Cloner le projet
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi\Ecole\backend
```

### Étape 2: Créer les environnements virtuels

**Option A: Environnement unique (simple)**

```powershell
# Créer l'environnement virtuel
python -m venv .venv

# Activer
.\.venv\Scripts\Activate.ps1

# Installer les dépendances globales
pip install --upgrade pip
pip install -r requirements.txt
```

**Option B: Environnement par service (recommandé pour développement)**

```powershell
# Pour chaque service
cd microservices\auth-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd ..\school-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Répéter pour chaque service...
```

### Étape 3: Configuration des variables d'environnement

Créer un fichier `.env` dans chaque service:

**auth-service/.env:**
```env
# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/auth_db

# JWT
JWT_SECRET_KEY=dev-secret-key-change-in-production-minimum-32-chars
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=60

# Redis
REDIS_URL=redis://localhost:6379/0

# RabbitMQ (optionnel)
RABBITMQ_URL=amqp://guest:guest@localhost:5672/

# Server
HOST=0.0.0.0
PORT=8001
ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=INFO

# CORS
CORS_ORIGINS=http://localhost:3000,http://localhost:8000
```

**school-service/.env:**
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/school_db
REDIS_URL=redis://localhost:6379/1
SECRET_KEY=dev-secret-key-change-in-production
ACCESS_TOKEN_EXPIRE_MINUTES=30
CORS_ORIGINS=http://localhost:3000,http://localhost:8000
PORT=8002
HOST=0.0.0.0
ENVIRONMENT=development
```

**evaluation-service/.env:**
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/evaluation_db
AUTH_SERVICE_URL=http://localhost:8001
SCHOOL_SERVICE_URL=http://localhost:8002
ACCOUNTING_SERVICE_URL=http://localhost:8007
REDIS_URL=redis://localhost:6379/2
PORT=8004
HOST=0.0.0.0
```

**communication-service/.env:**
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/communication_db
AUTH_SERVICE_URL=http://localhost:8001
SCHOOL_SERVICE_URL=http://localhost:8002
REDIS_URL=redis://localhost:6379/3

# Twilio (optionnel pour SMS)
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_PHONE_NUMBER=

PORT=8006
HOST=0.0.0.0
```

**comptabilite-service/.env:**
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/accounting_db
AUTH_SERVICE_URL=http://localhost:8001
SCHOOL_SERVICE_URL=http://localhost:8002
REDIS_URL=redis://localhost:6379/4
PORT=8007
HOST=0.0.0.0
```

**reporting-service/.env:**
```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/reporting_db
JWT_SECRET_KEY=dev-secret-key-change-in-production
REDIS_URL=redis://localhost:6379/5
SCHOOL_SERVICE_URL=http://localhost:8002
EVALUATION_SERVICE_URL=http://localhost:8004
COMMUNICATION_SERVICE_URL=http://localhost:8006
PORT=8009
HOST=0.0.0.0
```

**gateway/.env:**
```env
REDIS_URL=redis://localhost:6379/6
JWT_SECRET_KEY=dev-secret-key-change-in-production
ENVIRONMENT=development
PORT=8000
HOST=0.0.0.0

# URLs des services backend
AUTH_SERVICE_URL=http://localhost:8001
SCHOOL_SERVICE_URL=http://localhost:8002
EVALUATION_SERVICE_URL=http://localhost:8004
COMMUNICATION_SERVICE_URL=http://localhost:8006
ACCOUNTING_SERVICE_URL=http://localhost:8007
REPORTING_SERVICE_URL=http://localhost:8009
```

---

## 🗄️ INITIALISATION DES BASES DE DONNÉES

### Méthode 1: Migrations Alembic (Recommandée)

```powershell
# Auth Service
cd microservices\auth-service
.\.venv\Scripts\Activate.ps1
alembic upgrade head

# School Service
cd ..\school-service
.\.venv\Scripts\Activate.ps1
alembic upgrade head

# Répéter pour chaque service avec Alembic...
```

### Méthode 2: Création automatique au démarrage

Les services créent automatiquement les tables au premier démarrage (via SQLAlchemy `create_all`).

---

## 🚀 DÉMARRAGE DES SERVICES

### Ordre de démarrage recommandé

1. **Infrastructure** (PostgreSQL, Redis) - déjà démarrés
2. **Auth Service** (8001)
3. **School Service** (8002)
4. **Autres services** (8004, 8006, 8007, 8009)
5. **Gateway** (8000)

### Script PowerShell de démarrage

Créer un fichier `start-local.ps1`:

```powershell
# Démarrage de tous les services en local

# Fonction pour démarrer un service dans une nouvelle fenêtre
function Start-Service {
    param(
        [string]$ServicePath,
        [string]$ServiceName,
        [int]$Port
    )
    
    Write-Host "Démarrage de $ServiceName sur le port $Port..." -ForegroundColor Cyan
    
    Start-Process powershell -ArgumentList @"
        -NoExit
        -Command
        cd '$ServicePath';
        .\.venv\Scripts\Activate.ps1;
        `$host.ui.RawUI.WindowTitle = '$ServiceName - Port $Port';
        uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
"@
    Start-Sleep -Seconds 2
}

# Démarrer les services
$BackendPath = $PSScriptRoot

Start-Service "$BackendPath\microservices\auth-service" "Auth Service" 8001
Start-Service "$BackendPath\microservices\school-service" "School Service" 8002
Start-Service "$BackendPath\microservices\evaluation-service" "Evaluation Service" 8004
Start-Service "$BackendPath\microservices\communication-service" "Communication Service" 8006
Start-Service "$BackendPath\microservices\comptabilite-service" "Comptabilité Service" 8007
Start-Service "$BackendPath\microservices\reporting-service" "Reporting Service" 8009
Start-Service "$BackendPath\microservices\gateway" "Gateway" 8000

Write-Host "`n✅ Tous les services sont en cours de démarrage!" -ForegroundColor Green
Write-Host "Attendez 10-15 secondes pour l'initialisation complète.`n" -ForegroundColor Yellow

Write-Host "📚 Accès Documentation API:" -ForegroundColor Cyan
Write-Host "  - Gateway:       http://localhost:8000/docs" -ForegroundColor White
Write-Host "  - Auth:          http://localhost:8001/docs" -ForegroundColor White
Write-Host "  - School:        http://localhost:8002/docs" -ForegroundColor White
Write-Host "  - Evaluation:    http://localhost:8004/docs" -ForegroundColor White
Write-Host "  - Communication: http://localhost:8006/docs" -ForegroundColor White
Write-Host "  - Comptabilité:  http://localhost:8007/docs" -ForegroundColor White
Write-Host "  - Reporting:     http://localhost:8009/docs`n" -ForegroundColor White
```

**Utilisation:**
```powershell
.\start-local.ps1
```

### Démarrage manuel (un par un)

**Terminal 1 - Auth Service:**
```powershell
cd microservices\auth-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

**Terminal 2 - School Service:**
```powershell
cd microservices\school-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```

**Terminal 3 - Evaluation Service:**
```powershell
cd microservices\evaluation-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8004 --reload
```

**Terminal 4 - Communication Service:**
```powershell
cd microservices\communication-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8006 --reload
```

**Terminal 5 - Comptabilité Service:**
```powershell
cd microservices\comptabilite-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8007 --reload
```

**Terminal 6 - Reporting Service:**
```powershell
cd microservices\reporting-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8009 --reload
```

**Terminal 7 - Gateway:**
```powershell
cd microservices\gateway
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## ✅ VÉRIFICATION DU DÉMARRAGE

### Test des health checks

```powershell
# Tester tous les services
$ports = @(8000, 8001, 8002, 8004, 8006, 8007, 8009)
$services = @("Gateway", "Auth", "School", "Evaluation", "Communication", "Comptabilité", "Reporting")

for ($i = 0; $i -lt $ports.Length; $i++) {
    $port = $ports[$i]
    $service = $services[$i]
    
    try {
        $response = Invoke-WebRequest "http://localhost:$port/health" -UseBasicParsing -TimeoutSec 5
        if ($response.StatusCode -eq 200) {
            Write-Host "✅ $service (Port $port): OK" -ForegroundColor Green
        }
    } catch {
        Write-Host "❌ $service (Port $port): FAILED" -ForegroundColor Red
    }
}
```

### Test manuel via navigateur

Ouvrir dans votre navigateur:
- http://localhost:8001/health
- http://localhost:8002/health
- http://localhost:8000/health

---

## 🧪 TESTS UNITAIRES

### Exécuter les tests d'un service

```powershell
cd microservices\auth-service
.\.venv\Scripts\Activate.ps1

# Tests simples
pytest tests/ -v

# Tests avec couverture
pytest tests/ -v --cov=app --cov-report=html

# Ouvrir le rapport de couverture
start htmlcov\index.html
```

### Exécuter tous les tests

```powershell
# Script de test complet
cd backend

# Tester auth-service
cd microservices\auth-service
pytest tests/ -v

# Tester school-service
cd ..\school-service
pytest tests/ -v

# etc...
```

---

## 🔧 DÉBOGAGE

### Activer les logs détaillés

Dans le fichier `.env` de chaque service:
```env
LOG_LEVEL=DEBUG
DEBUG=true
SQL_ECHO=true  # Pour voir les requêtes SQL
```

### Logs en temps réel

Les logs s'affichent directement dans les terminaux de chaque service.

### Connexion directe aux bases de données

```powershell
# PostgreSQL
psql -U postgres -d auth_db

# Redis
redis-cli
SELECT 0  # Base de données 0
KEYS *    # Voir toutes les clés
GET <key> # Lire une clé
```

---

## 🛑 ARRÊT DES SERVICES

### Méthode 1: Arrêt manuel
Appuyer sur `Ctrl+C` dans chaque terminal.

### Méthode 2: Script d'arrêt

```powershell
# Tuer tous les processus uvicorn
Get-Process | Where-Object {$_.ProcessName -eq "python" -and $_.CommandLine -like "*uvicorn*"} | Stop-Process -Force
```

---

## ⚡ OPTIMISATIONS POUR LE DÉVELOPPEMENT

### 1. Hot Reload (déjà activé avec --reload)

Les modifications de code sont détectées automatiquement et le service redémarre.

### 2. Pre-commit hooks

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pre-commit install

# Tester
pre-commit run --all-files
```

### 3. Linting et formatage

```powershell
# Installer les outils de développement
pip install -r requirements-dev.txt

# Formatter le code avec Black
black microservices/auth-service/app/

# Linter avec Ruff
ruff check microservices/auth-service/app/
```

---

## 🐛 PROBLÈMES COURANTS

### 1. "Port already in use"

```powershell
# Trouver le processus utilisant le port
netstat -ano | findstr :8001

# Tuer le processus (remplacer <PID>)
taskkill /PID <PID> /F
```

### 2. "Connection refused" (PostgreSQL)

```powershell
# Vérifier que PostgreSQL est démarré
Get-Service postgresql*

# Démarrer si nécessaire
Start-Service postgresql-x64-14
```

### 3. "Connection refused" (Redis)

```powershell
# Vérifier Redis
redis-cli ping

# Si pas de réponse, démarrer
redis-server --service-start
```

### 4. "Module not found"

```powershell
# Réinstaller les dépendances
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 5. "Database does not exist"

```powershell
# Se connecter à PostgreSQL et créer la DB
psql -U postgres
CREATE DATABASE <nom_db>;
\q
```

---

## 📊 MONITORING LOCAL

### 1. Métriques Prometheus

Chaque service expose des métriques sur `/metrics`:
- http://localhost:8001/metrics

### 2. Logs structurés

Les logs sont écrits dans:
- Console (stdout)
- Fichiers `app.log` (si configuré)

### 3. Profiling Python

```powershell
# Installer py-spy
pip install py-spy

# Profiler un service
py-spy top --pid <PID>
```

---

## 🔄 WORKFLOW DE DÉVELOPPEMENT

### 1. Créer une branche

```powershell
git checkout -b feature/ma-fonctionnalite
```

### 2. Développer avec hot reload

Modifier le code, le service redémarre automatiquement.

### 3. Tester

```powershell
pytest tests/ -v
```

### 4. Vérifier le code

```powershell
black app/
ruff check app/
```

### 5. Commit

```powershell
git add .
git commit -m "feat: ma nouvelle fonctionnalité"
```

---

## 📝 DONNÉES DE TEST

### Charger des données initiales

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python scripts/seed_data.py
```

---

## 🎓 RÉSUMÉ - Checklist de démarrage

- [ ] PostgreSQL installé et démarré
- [ ] Redis installé et démarré
- [ ] Python 3.9+ installé
- [ ] Projet cloné
- [ ] Environnements virtuels créés
- [ ] Dépendances installées
- [ ] Fichiers `.env` configurés
- [ ] Bases de données créées
- [ ] Migrations exécutées (si applicable)
- [ ] Services démarrés (ordre: Auth → School → Autres → Gateway)
- [ ] Health checks validés
- [ ] Documentation API accessible

---

## ✅ AVANTAGES DE L'EXÉCUTION LOCALE

✔️ **Performance maximale** (pas de virtualisation)  
✔️ **Débogage facile** (points d'arrêt dans IDE)  
✔️ **Hot reload rapide** (modifications instantanées)  
✔️ **Accès direct aux données** (PostgreSQL, Redis)  
✔️ **Ressources système réduites**  

---

**Fin du guide** ✅

Pour toute question ou problème, consultez la documentation complète dans `ANALYSE_COMPLETE_PROJET.md`.
