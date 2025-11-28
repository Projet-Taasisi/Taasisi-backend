# 📦 Analyse Complète des Dépendances - Plateforme École

**Date d'analyse :** 24 octobre 2025  
**Python détecté :** 3.12.8  
**Docker :** 28.4.0  
**Docker Compose :** v2.39.4

---

## 🎯 Vue d'Ensemble

Le projet **Plateforme École** utilise une architecture microservices avec les technologies suivantes :

### Infrastructure (via Docker)
- ✅ PostgreSQL 14 (7 bases de données indépendantes)
- ✅ Redis 7
- ✅ RabbitMQ (optionnel, via aio-pika)

### Backend (Python 3.9+)
- ✅ FastAPI 0.104.1
- ✅ SQLAlchemy 2.0.15
- ✅ Alembic 1.11.1

---

## 📋 Dépendances par Catégorie

### 1. Framework Web & API

| Package | Version | Usage |
|---------|---------|-------|
| **fastapi** | 0.104.1 | Framework web moderne et rapide |
| **uvicorn** | 0.22.0 | Serveur ASGI pour FastAPI |
| **python-multipart** | 0.0.6 | Support upload de fichiers |
| **httpx** | 0.25.2 | Client HTTP asynchrone (gateway) |

### 2. Base de Données & ORM

| Package | Version | Usage |
|---------|---------|-------|
| **sqlalchemy** | 2.0.15 | ORM pour PostgreSQL |
| **psycopg2-binary** | 2.9.9 | Driver PostgreSQL (synchrone) |
| **asyncpg** | 0.29.0 | Driver PostgreSQL asynchrone |
| **alembic** | 1.11.1 | Migrations de base de données |

### 3. Validation & Configuration

| Package | Version | Usage |
|---------|---------|-------|
| **pydantic[email]** | 2.10.6 | Validation des données |
| **email-validator** | 2.0.0 | Validation d'emails |
| **pydantic-settings** | 2.1.0 | Gestion de configuration |

### 4. Authentification & Sécurité

| Package | Version | Usage |
|---------|---------|-------|
| **python-jose[cryptography]** | 3.3.0 | JWT tokens |
| **passlib[bcrypt]** | 1.7.4 | Hachage de mots de passe |
| **firebase-admin** | ≥6.0.0 | Auth Firebase (OTP) |

### 5. Cache & Message Queue

| Package | Version | Usage |
|---------|---------|-------|
| **redis** | latest | Cache et session store |
| **fastapi-cache2[redis]** | 0.2.1 | Cache FastAPI avec Redis |
| **aio-pika** | 9.3.1 | Client RabbitMQ asynchrone |

### 6. HTTP & Communication

| Package | Version | Usage |
|---------|---------|-------|
| **aiohttp** | 3.9.1 | Client HTTP asynchrone |
| **httpx** | 0.25.2 | Client HTTP moderne (gateway) |

### 7. Monitoring & Métriques

| Package | Version | Usage |
|---------|---------|-------|
| **prometheus-client** | 0.19.0 | Métriques Prometheus |

---

## 🛠️ Outils de Développement

### Linting & Formatage

| Outil | Version | Usage |
|-------|---------|-------|
| **ruff** | 0.1.3+ | Linter Python ultra-rapide |
| **black** | 23.9.1 | Formateur de code |
| **isort** | 5.12.0 | Tri des imports |

### Tests & Qualité

| Outil | Version | Usage |
|-------|---------|-------|
| **pytest** | latest | Framework de tests |
| **coverage** | latest | Couverture de code |
| **mypy** | latest | Vérification de types |

### Sécurité

| Outil | Version | Usage |
|-------|---------|-------|
| **detect-secrets** | 1.4.0 | Détection de secrets |
| **bandit** | latest | Analyse de sécurité |
| **safety** | latest | Scan de vulnérabilités |

### Pre-commit Hooks

| Hook | Usage |
|------|-------|
| **trailing-whitespace** | Supprime espaces en fin de ligne |
| **end-of-file-fixer** | Ajoute ligne vide en fin de fichier |
| **check-yaml** | Valide fichiers YAML |
| **check-json** | Valide fichiers JSON |
| **check-toml** | Valide fichiers TOML |
| **check-merge-conflict** | Détecte conflits de merge |
| **debug-statements** | Détecte print() oubliés |
| **detect-private-key** | Détecte clés privées |
| **hadolint-docker** | Lint des Dockerfiles |

---

## 📊 Dépendances par Microservice

### Auth Service
```txt
fastapi==0.104.1
uvicorn==0.22.0
sqlalchemy==2.0.15
psycopg2-binary==2.9.9
pydantic[email]==2.10.6
email-validator==2.0.0
redis
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.6
alembic==1.11.1
firebase-admin>=6.0.0          # Spécifique auth
aiohttp==3.9.1
prometheus-client==0.19.0
aio-pika==9.3.1
fastapi-cache2[redis]==0.2.1
asyncpg==0.29.0
pydantic-settings==2.1.0
```

### School Service
```txt
fastapi==0.104.1
uvicorn==0.22.0
sqlalchemy==2.0.15
psycopg2-binary==2.9.9
pydantic[email]==2.10.6
email-validator==2.0.0
redis
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.6
alembic==1.11.1
aiohttp==3.9.1
prometheus-client==0.19.0
fastapi-cache2[redis]==0.2.1
aio-pika==9.3.1
asyncpg==0.29.0
pydantic-settings==2.1.0
```

### Gateway
```txt
fastapi==0.104.1
uvicorn==0.22.0
sqlalchemy==2.0.15
psycopg2-binary==2.9.9
pydantic[email]==2.10.6
email-validator==2.0.0
redis
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.6
alembic==1.11.1
aiohttp==3.9.1
prometheus-client==0.19.0
httpx==0.25.2                  # Spécifique gateway
fastapi-cache2[redis]==0.2.1
aio-pika==9.3.1
asyncpg==0.29.0
pydantic-settings==2.1.0
```

---

## 🔍 Compatibilité Python

### Version Requise
- **Minimum :** Python 3.9
- **Recommandé :** Python 3.9 à 3.12
- **Détecté :** ✅ Python 3.12.8

### Vérification de Compatibilité

Tous les packages sont compatibles Python 3.12 :

| Package | Python 3.9 | Python 3.10 | Python 3.11 | Python 3.12 |
|---------|-----------|------------|------------|------------|
| fastapi | ✅ | ✅ | ✅ | ✅ |
| uvicorn | ✅ | ✅ | ✅ | ✅ |
| sqlalchemy | ✅ | ✅ | ✅ | ✅ |
| pydantic | ✅ | ✅ | ✅ | ✅ |
| asyncpg | ✅ | ✅ | ✅ | ✅ |

---

## 💾 Taille Estimée des Dépendances

### Installation Complète (avec cache)
- **Packages Python :** ~500 MB
- **Environnement virtuel :** ~600 MB
- **Images Docker :** ~2-3 GB (PostgreSQL, Redis, services)
- **Total estimé :** ~4 GB

### Installation Minimale (Docker uniquement)
- **Images Docker uniquement :** ~2-3 GB

---

## 🚀 Dépendances Système (Windows)

### Obligatoires
- ✅ **Docker Desktop** 4.0+ (installé : 28.4.0)
- ✅ **WSL 2** (requis par Docker Desktop)
- ✅ **Git for Windows** 2.30+
- ✅ **Python** 3.9+ (installé : 3.12.8)

### Optionnelles (Développement)
- **Visual Studio Code** avec extensions :
  - Python (Microsoft)
  - Docker (Microsoft)
  - PowerShell (Microsoft)
- **Windows Terminal** (recommandé)
- **Git Bash** (inclus avec Git for Windows)

---

## 📝 Fichiers de Configuration

### requirements.txt (Backend principal)
```txt
fastapi==0.104.1
uvicorn==0.22.0
sqlalchemy==2.0.15
psycopg2-binary==2.9.9
pydantic[email]==2.10.6
email-validator==2.0.0
redis
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.6
alembic==1.11.1
```

### pyproject.toml
- Configuration Black (formatage)
- Configuration Coverage (tests)
- Configuration MyPy (types)
- Métadonnées du projet

### .pre-commit-config.yaml
- Hooks de pre-commit
- Outils de qualité de code
- Vérifications de sécurité

---

## 🔧 Installation des Dépendances

### Méthode 1 : Avec Docker (Recommandé)

**Aucune installation Python locale nécessaire !**

```powershell
# Toutes les dépendances sont dans les conteneurs Docker
cd backend\docker
docker compose up -d --build
```

✅ **Avantages :**
- Pas d'installation locale de packages Python
- Environnement isolé et reproductible
- Même configuration pour tous les développeurs

### Méthode 2 : Développement Local

```powershell
# 1. Créer environnement virtuel
cd backend
python -m venv .venv

# 2. Activer l'environnement
.\.venv\Scripts\Activate.ps1

# 3. Mettre à jour pip
python -m pip install --upgrade pip

# 4. Installer les dépendances principales
pip install -r requirements.txt

# 5. Installer les outils de développement
pip install ruff black isort pytest pytest-cov mypy pre-commit

# 6. Installer les hooks pre-commit
pre-commit install
```

### Méthode 3 : Installation Complète (Script)

Utilisez le script PowerShell :

```powershell
.\scripts\setup.ps1
```

---

## ⚠️ Dépendances Spéciales

### Firebase Admin (Auth Service)

**Nécessite :**
- Fichier de configuration Firebase (`serviceAccountKey.json`)
- Variables d'environnement Firebase

**Installation :**
```powershell
pip install firebase-admin>=6.0.0
```

### psycopg2-binary

**Note :** Version binary pour faciliter l'installation Windows. Pour production, utiliser `psycopg2` (nécessite compilation).

**Windows :** `psycopg2-binary` fonctionne directement  
**Linux :** `psycopg2-binary` ou `psycopg2`

---

## 🧪 Vérification des Dépendances

### Vérifier Python

```powershell
python --version
# Devrait afficher: Python 3.9+
```

### Vérifier pip

```powershell
pip --version
# Devrait afficher: pip 23.0+
```

### Vérifier Docker

```powershell
docker --version
docker compose version
docker ps
```

### Vérifier les packages installés

```powershell
# Activer venv
.\.venv\Scripts\Activate.ps1

# Lister les packages
pip list

# Vérifier une version spécifique
pip show fastapi
```

---

## 🔄 Mise à Jour des Dépendances

### Mettre à jour toutes les dépendances

```powershell
# Activer venv
.\.venv\Scripts\Activate.ps1

# Mettre à jour pip
python -m pip install --upgrade pip

# Mettre à jour les packages
pip install --upgrade -r requirements.txt
```

### Mettre à jour un package spécifique

```powershell
pip install --upgrade fastapi
```

### Vérifier les vulnérabilités

```powershell
pip install safety
safety check
```

---

## 📊 Résumé Dépendances

### Production (Runtime)
- **Packages Python :** 18 packages principaux
- **Services Docker :** PostgreSQL, Redis
- **Taille totale :** ~2-3 GB (Docker)

### Développement
- **Packages Python :** 25+ packages (prod + dev)
- **Outils :** Ruff, Black, pytest, mypy
- **Taille totale :** ~4 GB (Docker + venv)

---

## ✅ Checklist d'Installation

### Pour Démarrage Rapide (Docker)
- [ ] Docker Desktop installé et démarré
- [ ] Git installé
- [ ] Repository cloné
- [ ] Exécuter `docker compose up -d --build`

### Pour Développement Local
- [ ] Python 3.9+ installé
- [ ] Environnement virtuel créé (`.venv`)
- [ ] Dépendances installées (`pip install -r requirements.txt`)
- [ ] Outils dev installés (ruff, black, pytest)
- [ ] Pre-commit hooks installés

### Pour CI/CD
- [ ] GitHub Actions configuré (déjà fait dans `.github/workflows`)
- [ ] Secrets configurés (Firebase, Twilio, etc.)
- [ ] Tests automatisés fonctionnels

---

## 🆘 Problèmes Courants

### Erreur : "psycopg2 installation failed"

**Solution :**
```powershell
pip install psycopg2-binary
```

### Erreur : "Microsoft Visual C++ required"

Certains packages nécessitent le compilateur C++.

**Solution :**
- Installer [Visual Studio Build Tools](https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio-2022)
- Ou utiliser les versions binary (`psycopg2-binary`)

### Erreur : "No module named 'xxx'"

**Solution :**
```powershell
# Vérifier que venv est activé
.\.venv\Scripts\Activate.ps1

# Réinstaller les dépendances
pip install -r requirements.txt
```

---

## 📚 Documentation Complémentaire

- **[QUICK_START_WINDOWS.md](demarrage_rapide/QUICK_START_WINDOWS.md)** - Démarrage rapide
- **[WINDOWS_SETUP.md](WINDOWS_SETUP.md)** - Guide complet Windows
- **[README.md](README.md)** - Documentation principale

---

## 🎯 Conclusion

Le projet utilise des dépendances modernes et bien maintenues. Toutes les dépendances sont compatibles Windows et Python 3.12.

**Recommandation :** Utiliser Docker pour un démarrage rapide sans installation locale de dépendances Python.

---

_Analyse réalisée le 24 octobre 2025_
