# 🪟 Guide de Démarrage Windows - Plateforme École

Ce guide explique comment démarrer et développer la Plateforme École sur **Windows 10/11**.

## 📋 Table des Matières

1. [Prérequis](#-prérequis)
2. [Installation Rapide (Docker)](#-installation-rapide-docker)
3. [Installation Complète (Développement)](#-installation-complète-développement)
4. [Méthodes de Démarrage](#-méthodes-de-démarrage)
5. [Compatibilité Windows vs Linux](#-compatibilité-windows-vs-linux)
6. [Dépannage](#-dépannage)
7. [FAQ](#-faq)

---

## ✅ Prérequis

### Obligatoires pour Docker
- **Windows 10/11** (64-bit) avec WSL 2 activé
- **Docker Desktop for Windows** v4.0+ ([Télécharger](https://www.docker.com/products/docker-desktop))
- **Git for Windows** ([Télécharger](https://git-scm.com/download/win))

### Optionnels pour Développement Local
- **Python 3.9+** ([Télécharger](https://www.python.org/downloads/))
- **Visual Studio Code** avec extensions Python et PowerShell
- **Windows Terminal** (recommandé, disponible sur Microsoft Store)

### Vérification des prérequis
```powershell
# Vérifier Docker
docker --version
docker compose version

# Vérifier Python
python --version

# Vérifier Git
git --version
```

---

## 🚀 Installation Rapide (Docker)

**Temps estimé : 10-15 minutes**

Cette méthode est **100% compatible Windows** et ne nécessite aucun script Linux.

### Étape 1 : Cloner le Repository

```powershell
# Ouvrir PowerShell ou Windows Terminal
cd C:\Users\VotreNom\Documents
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi\Ecole\backend
```

### Étape 2 : Configurer l'Environnement

```powershell
# Copier les fichiers d'environnement
Copy-Item .env.example .env -ErrorAction SilentlyContinue
```

**Note :** Éditez le fichier `.env` si nécessaire avec vos configurations.

### Étape 3 : Démarrage avec Docker

**Option A : Démarrage automatique (recommandé)**
```powershell
.\scripts\start-docker.ps1
```

**Option B : Démarrage manuel**
```powershell
cd docker
docker compose up -d --build
```

### Étape 4 : Vérification

Attendez environ 30 secondes, puis testez les services :

```powershell
# Test manuel avec curl (Git Bash) ou PowerShell
Invoke-WebRequest http://localhost:8000/health

# Ou ouvrir dans le navigateur
start http://localhost:8000/docs
```

### ✅ Services Disponibles

| Service | URL | Documentation |
|---------|-----|---------------|
| Gateway | http://localhost:8000 | http://localhost:8000/docs |
| Auth Service | http://localhost:8001 | http://localhost:8001/docs |
| School Service | http://localhost:8002 | http://localhost:8002/docs |
| Evaluation | http://localhost:8004 | http://localhost:8004/docs |
| Communication | http://localhost:8006 | http://localhost:8006/docs |
| Comptabilité | http://localhost:8007 | http://localhost:8007/docs |
| Reporting | http://localhost:8009 | http://localhost:8009/docs |

---

## 💻 Installation Complète (Développement)

Pour développer localement avec un environnement virtuel Python.

### Méthode 1 : Script PowerShell Automatisé

```powershell
# Configuration complète (Docker + Environnement de développement)
.\scripts\setup.ps1

# Ou avec options
.\scripts\setup.ps1 -DockerOnly      # Docker uniquement
.\scripts\setup.ps1 -DevOnly         # Dev uniquement (sans Docker)
.\scripts\setup.ps1 -SeedData        # Inclure données de test
```

### Méthode 2 : Configuration Manuelle

#### 1. Créer l'environnement virtuel Python

```powershell
# Depuis le dossier backend
python -m venv .venv

# Activer l'environnement virtuel
.\.venv\Scripts\Activate.ps1

# Si vous avez une erreur de politique d'exécution
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

#### 2. Installer les dépendances

```powershell
# Mettre à jour pip
python -m pip install --upgrade pip

# Installer les dépendances
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

#### 3. Installer les hooks pre-commit

```powershell
pip install pre-commit
pre-commit install
```

#### 4. Démarrer Docker

```powershell
cd docker
docker compose up -d --build
```

---

## 🎯 Méthodes de Démarrage

### Option 1 : Docker Compose (Recommandé pour Windows)

```powershell
cd backend\docker
docker compose up -d          # Démarrer en arrière-plan
docker compose logs -f        # Voir les logs
docker compose ps             # Statut des services
docker compose down           # Arrêter tous les services
docker compose restart        # Redémarrer
```

### Option 2 : Script PowerShell

```powershell
# Démarrage rapide
.\scripts\start-docker.ps1

# Déploiement complet
.\scripts\deploy.ps1
```

### Option 3 : Développement Local (Service Individuel)

```powershell
# Activer l'environnement virtuel
.\.venv\Scripts\Activate.ps1

# Démarrer un service spécifique
cd microservices\auth-service
uvicorn app.main:app --reload --port 8001
```

---

## 🔄 Compatibilité Windows vs Linux

### ✅ Ce qui Fonctionne Nativement sur Windows

| Composant | Windows | Explication |
|-----------|---------|-------------|
| **Docker Compose** | ✅ 100% compatible | Docker Desktop gère tout |
| **Images Docker** | ✅ 100% compatible | Utilise WSL 2 en arrière-plan |
| **Scripts PowerShell** | ✅ Natif Windows | Scripts `.ps1` créés spécifiquement |
| **Python venv** | ✅ Compatible | Activation avec `.venv\Scripts\Activate.ps1` |
| **Développement** | ✅ Compatible | VS Code avec extensions Python |

### ⚠️ Scripts Shell (.sh) - Incompatibles Windows Natif

Les scripts suivants ne fonctionnent **PAS** directement sous PowerShell/CMD :
- `scripts/setup.sh` → **Remplacé par** `scripts/setup.ps1`
- `scripts/deploy.sh` → **Remplacé par** `scripts/deploy.ps1`
- `docker/postgres/init-multiple-databases.sh` → **Fonctionne dans le conteneur** (Linux)

**Solutions :**
1. **Utiliser les scripts PowerShell** (recommandé)
2. Utiliser **Git Bash** pour exécuter les scripts `.sh`
3. Utiliser **WSL 2** (Windows Subsystem for Linux)

### Pourquoi Docker Fonctionne Malgré les Scripts .sh ?

Le script `init-multiple-databases.sh` s'exécute **DANS le conteneur PostgreSQL** qui est Linux. Votre machine Windows ne l'exécute pas directement, c'est Docker qui le fait dans un environnement Linux isolé.

```yaml
# docker-compose.yml
volumes:
  - ./init-multiple-databases.sh:/docker-entrypoint-initdb.d/init-multiple-databases.sh
  # ↑ Ce script s'exécute DANS le conteneur (Linux), pas sur Windows
```

---

## 🛠️ Dépannage

### Problème 1 : "docker: command not found"

**Solution :**
1. Installer Docker Desktop for Windows
2. Redémarrer Windows
3. Vérifier que Docker Desktop est en cours d'exécution (icône dans la barre des tâches)

### Problème 2 : "WSL 2 installation is incomplete"

**Solution :**
```powershell
# Ouvrir PowerShell en Admin
wsl --install
wsl --set-default-version 2

# Redémarrer Windows
```

### Problème 3 : Scripts PowerShell refusés

**Erreur :** `cannot be loaded because running scripts is disabled`

**Solution :**
```powershell
# Ouvrir PowerShell en Admin
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Problème 4 : Port déjà utilisé (EADDRINUSE)

**Solution :**
```powershell
# Trouver le processus utilisant le port 8000
netstat -ano | findstr :8000

# Tuer le processus (remplacer PID)
taskkill /PID <PID> /F

# Ou changer le port dans docker-compose.yml
```

### Problème 5 : Services ne démarrent pas

**Diagnostic :**
```powershell
cd backend\docker

# Voir les logs
docker compose logs

# Logs d'un service spécifique
docker compose logs auth-service

# Statut des conteneurs
docker compose ps
```

**Solutions courantes :**
```powershell
# Rebuild complet
docker compose down -v
docker compose build --no-cache
docker compose up -d

# Vérifier l'espace disque
docker system df
docker system prune -a  # Nettoyer si nécessaire
```

### Problème 6 : Base de données ne se crée pas

**Solution :**
```powershell
# Supprimer les volumes et recréer
cd backend\docker
docker compose down -v
docker compose up -d

# Vérifier les logs de la base de données
docker compose logs auth-db
```

---

## ❓ FAQ

### Puis-je utiliser Git Bash au lieu de PowerShell ?

Oui ! Git Bash permet d'exécuter les scripts `.sh` Linux :
```bash
# Dans Git Bash
./scripts/setup.sh
./scripts/deploy.sh
```

### Dois-je installer WSL 2 ?

WSL 2 est requis pour Docker Desktop mais s'installe automatiquement. Vous n'avez pas besoin de l'utiliser directement.

### Puis-je développer sur Windows sans Docker ?

Oui, mais c'est complexe :
1. Installer PostgreSQL, Redis, RabbitMQ manuellement
2. Configurer chaque service
3. Lancer chaque microservice séparément

**Recommandation :** Utilisez Docker, c'est beaucoup plus simple.

### Comment activer l'environnement virtuel Python ?

```powershell
# PowerShell
.\.venv\Scripts\Activate.ps1

# CMD
.venv\Scripts\activate.bat

# Git Bash
source .venv/Scripts/activate
```

### Les scripts .sh fonctionnent-ils dans le conteneur Docker ?

**Oui !** Les conteneurs Docker utilisent Linux, donc tous les scripts `.sh` fonctionnent normalement à l'intérieur.

### Quelle est la différence entre les scripts .sh et .ps1 ?

| Aspect | Scripts .sh | Scripts .ps1 |
|--------|-------------|--------------|
| Environnement | Linux/Mac/Git Bash | Windows PowerShell |
| Syntaxe | Bash | PowerShell |
| Activation venv | `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| Chemins | `/app` | `C:\app` ou `.\app` |

Les scripts `.ps1` sont des **équivalents fonctionnels** des scripts `.sh` pour Windows.

---

## 📚 Ressources Supplémentaires

### Documentation
- [Docker Desktop for Windows](https://docs.docker.com/desktop/windows/)
- [WSL 2 Documentation](https://docs.microsoft.com/en-us/windows/wsl/)
- [PowerShell Documentation](https://docs.microsoft.com/en-us/powershell/)

### Commandes Utiles Windows

```powershell
# Ouvrir dans VS Code
code .

# Ouvrir dans l'explorateur
explorer .

# Ouvrir dans le navigateur
start http://localhost:8000

# Copier un fichier
Copy-Item source.txt destination.txt

# Lister les fichiers
Get-ChildItem
# ou
ls
```

### Extensions VS Code Recommandées
- **Python** (Microsoft)
- **PowerShell** (Microsoft)
- **Docker** (Microsoft)
- **GitLens**
- **Pylance**
- **Remote - WSL** (si vous utilisez WSL)

---

## 🎯 Résumé - Quick Start

**Pour démarrer rapidement sur Windows :**

```powershell
# 1. Cloner le projet
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi\Ecole\backend

# 2. Copier .env
Copy-Item .env.example .env

# 3. Démarrer avec Docker
.\scripts\start-docker.ps1

# 4. Accéder à l'API
start http://localhost:8000/docs
```

**C'est tout !** 🎉

---

## 📞 Support

Si vous rencontrez des problèmes :

1. **Vérifiez les logs** : `docker compose logs -f`
2. **Consultez cette documentation**
3. **Ouvrez une issue** : [GitHub Issues](https://github.com/GuelorKasereka/Projet-Taasisi/issues)
4. **Contact** : kaserekaonotese@gmail.com

---

**Développé avec ❤️ pour Windows et Linux**
