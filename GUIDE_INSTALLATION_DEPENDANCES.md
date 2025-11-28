# 🚀 Guide d'Installation des Dépendances - Étape par Étape

**Projet :** Plateforme École  
**Date :** 24 octobre 2025  
**Système :** Windows avec Python 3.12.8

---

## 📋 Prérequis Vérifiés

✅ **Docker Desktop** : 28.4.0 (installé)  
✅ **Docker Compose** : v2.39.4 (installé)  
✅ **Python** : 3.12.8 (installé)  
✅ **Git** : Installé

---

## 🎯 Deux Méthodes d'Installation

### Méthode 1 : Docker Uniquement (RECOMMANDÉE - Aucune dépendance locale)

**Aucune installation Python locale nécessaire !** Toutes les dépendances sont dans les conteneurs.

```powershell
# Étape unique
cd C:\Users\VMT\Projet_Taasisi\Ecole\backend\docker
docker compose up -d --build
```

**Avantages :**
- ✅ Aucune installation de packages Python sur Windows
- ✅ Environnement totalement isolé
- ✅ Configuration identique pour tous

### Méthode 2 : Installation Locale (Pour développement)

Pour développer avec IDE et debugger localement.

---

## 📦 Installation Manuelle - Étape par Étape

### Étape 1 : Créer l'Environnement Virtuel

```powershell
# Naviguer vers le dossier backend
cd C:\Users\VMT\Projet_Taasisi\Ecole\backend

# Créer l'environnement virtuel
python -m venv .venv
```

**Résultat attendu :** Dossier `.venv` créé

---

### Étape 2 : Activer l'Environnement Virtuel

```powershell
# Activer l'environnement
.\.venv\Scripts\Activate.ps1
```

**Résultat attendu :** `(.venv)` apparaît dans le prompt

**Si erreur "ExecutionPolicy" :**
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

### Étape 3 : Mettre à Jour pip

```powershell
python -m pip install --upgrade pip
```

**Résultat attendu :** `Successfully installed pip-XX.X.X`

---

### Étape 4 : Installer les Dépendances Principales

```powershell
pip install fastapi==0.104.1
pip install uvicorn==0.22.0
pip install sqlalchemy==2.0.15
pip install psycopg2-binary==2.9.9
pip install "pydantic[email]==2.10.6"
pip install email-validator==2.0.0
pip install redis
pip install "python-jose[cryptography]==3.3.0"
pip install "passlib[bcrypt]==1.7.4"
pip install python-multipart==0.0.6
pip install alembic==1.11.1
```

**Ou en une seule commande :**
```powershell
pip install -r requirements.txt
```

---

### Étape 5 : Installer les Dépendances Avancées

```powershell
pip install aiohttp==3.9.1
pip install prometheus-client==0.19.0
pip install aio-pika==9.3.1
pip install "fastapi-cache2[redis]==0.2.1"
pip install asyncpg==0.29.0
pip install pydantic-settings==2.1.0
pip install httpx==0.25.2
pip install firebase-admin
```

---

### Étape 6 : Installer les Outils de Développement

```powershell
pip install ruff
pip install black
pip install isort
pip install pytest
pip install pytest-cov
pip install pytest-asyncio
pip install mypy
pip install pre-commit
pip install faker
pip install requests
```

---

### Étape 7 : Installer les Hooks Pre-commit

```powershell
pre-commit install
```

**Résultat attendu :** `pre-commit installed at .git/hooks/pre-commit`

---

## ✅ Vérification de l'Installation

### Vérifier les packages critiques

```powershell
# Vérifier FastAPI
pip show fastapi

# Vérifier tous les packages installés
pip list

# Vérifier les packages spécifiques
pip list | Select-String "fastapi|uvicorn|sqlalchemy|pydantic|alembic"
```

### Résultat Attendu

```
fastapi       0.104.1
uvicorn       0.22.0
sqlalchemy    2.0.15
pydantic      2.10.6
alembic       1.11.1
```

---

## 🧪 Test de l'Installation

### Test 1 : Import Python

```powershell
python -c "import fastapi; print(f'FastAPI version: {fastapi.__version__}')"
python -c "import sqlalchemy; print(f'SQLAlchemy version: {sqlalchemy.__version__}')"
```

### Test 2 : Vérifier uvicorn

```powershell
uvicorn --version
```

---

## 📊 Liste Complète des Dépendances

### Dépendances de Production (Runtime)

| Package | Version | Usage |
|---------|---------|-------|
| fastapi | 0.104.1 | Framework web |
| uvicorn | 0.22.0 | Serveur ASGI |
| sqlalchemy | 2.0.15 | ORM |
| psycopg2-binary | 2.9.9 | Driver PostgreSQL |
| pydantic | 2.10.6 | Validation |
| email-validator | 2.0.0 | Validation email |
| redis | latest | Cache |
| python-jose | 3.3.0 | JWT |
| passlib | 1.7.4 | Hash passwords |
| python-multipart | 0.0.6 | Upload files |
| alembic | 1.11.1 | Migrations |
| aiohttp | 3.9.1 | HTTP client |
| prometheus-client | 0.19.0 | Métriques |
| aio-pika | 9.3.1 | RabbitMQ |
| fastapi-cache2 | 0.2.1 | Cache Redis |
| asyncpg | 0.29.0 | PostgreSQL async |
| pydantic-settings | 2.1.0 | Config |
| httpx | 0.25.2 | HTTP client |
| firebase-admin | latest | Firebase auth |

### Dépendances de Développement

| Package | Usage |
|---------|-------|
| ruff | Linter |
| black | Formateur |
| isort | Tri imports |
| pytest | Tests |
| pytest-cov | Couverture |
| pytest-asyncio | Tests async |
| mypy | Types |
| pre-commit | Hooks |
| faker | Données test |
| requests | HTTP simple |

---

## 🔧 Commandes d'Installation Rapide

### Installation Complète en 3 Commandes

```powershell
# 1. Créer et activer venv
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Installer tout depuis requirements.txt
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Installer outils dev
pip install ruff black isort pytest pytest-cov mypy pre-commit faker requests
pre-commit install
```

---

## 🚦 Statut de l'Installation

Après l'installation, vous devriez avoir :

- ✅ Environnement virtuel `.venv` créé
- ✅ ~40 packages Python installés
- ✅ Taille totale : ~500-600 MB
- ✅ Temps d'installation : 5-10 minutes

---

## 🐳 Alternative : Utiliser Docker (Plus Simple)

Si vous voulez juste **démarrer le projet** sans installer de dépendances locales :

```powershell
# Démarrer tous les services avec Docker
cd C:\Users\VMT\Projet_Taasisi\Ecole\backend\docker
docker compose up -d --build

# Attendre 30 secondes
Start-Sleep -Seconds 30

# Vérifier
docker compose ps
```

**Accéder à l'API :** http://localhost:8000/docs

---

## 🆘 Problèmes Courants

### Problème 1 : "pip: command not found"

**Solution :**
```powershell
python -m pip install --upgrade pip
```

### Problème 2 : "Microsoft Visual C++ required"

**Solution :** Utiliser les versions binary
```powershell
pip install psycopg2-binary  # Au lieu de psycopg2
```

### Problème 3 : "Cannot run scripts"

**Solution :**
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Problème 4 : "No module named 'xxx'"

**Solution :** Vérifier que venv est activé
```powershell
# Réactiver
.\.venv\Scripts\Activate.ps1

# Réinstaller
pip install -r requirements.txt
```

### Problème 5 : Timeout lors de l'installation

**Solution :** Augmenter le timeout
```powershell
pip install --timeout=1000 -r requirements.txt
```

---

## 📝 Fichier requirements.txt Complet

Pour référence, voici le contenu de `requirements.txt` :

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
aio-pika==9.3.1
fastapi-cache2[redis]==0.2.1
asyncpg==0.29.0
pydantic-settings==2.1.0
httpx==0.25.2
firebase-admin>=6.0.0
```

---

## 🎯 Prochaines Étapes

Après l'installation des dépendances :

1. ✅ **Démarrer Docker**
   ```powershell
   cd docker
   docker compose up -d --build
   ```

2. ✅ **Vérifier les services**
   ```powershell
   docker compose ps
   ```

3. ✅ **Tester l'API**
   - Ouvrir : http://localhost:8000/docs
   - Tester : http://localhost:8001/health

4. ✅ **Lancer les tests**
   ```powershell
   pytest tests/ -v
   ```

---

## 📚 Documentation Associée

- **[DEPENDENCIES_ANALYSIS.md](DEPENDENCIES_ANALYSIS.md)** - Analyse complète
- **[QUICK_START_WINDOWS.md](demarrage_rapide/QUICK_START_WINDOWS.md)** - Démarrage rapide
- **[WINDOWS_SETUP.md](WINDOWS_SETUP.md)** - Guide complet Windows

---

## 💡 Recommandation

**Pour ce projet, je recommande la Méthode 1 (Docker uniquement)** car :
- ✅ Aucune installation locale nécessaire
- ✅ Environnement identique à la production
- ✅ Plus rapide et plus simple
- ✅ Isolation complète

Les dépendances locales ne sont nécessaires que si vous voulez :
- Débugger avec un IDE (PyCharm, VS Code)
- Lancer des tests unitaires localement
- Développer sans Docker

---

**✅ Installation des dépendances documentée et prête !**
