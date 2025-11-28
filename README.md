# 🏫 Plateforme École - Système de Gestion Scolaire

[![CI Status](https://github.com/GuelorKasereka/Projet-Taasisi/workflows/CI/badge.svg)](https://github.com/GuelorKasereka/Projet-Taasisi/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/docker-%230db7ed.svg?style=flat&logo=docker&logoColor=white)](https://www.docker.com/)

> **Statut du projet** : 🟡 **Prêt avec réserves** - Backend fonctionnel, frontend en développement

Système de gestion scolaire moderne basé sur une architecture microservices, conçu pour les établissements éducatifs souhaitant digitaliser leurs processus administratifs et pédagogiques.

## 🚀 Tech Stack

### Backend
- **Framework** : FastAPI 0.104.1 (Python 3.9+)
- **Base de données** : PostgreSQL 14 (une DB par microservice)
- **Cache** : Redis 7
- **Message Queue** : RabbitMQ
- **ORM** : SQLAlchemy 2.0 avec Alembic
- **Authentification** : JWT + Firebase Auth (OTP)
- **Conteneurisation** : Docker & Docker Compose

### Outils de développement
- **Linting** : Ruff + Black
- **Tests** : Pytest + Coverage
- **CI/CD** : GitHub Actions
- **Sécurité** : Bandit + Safety + detect-secrets
- **Monitoring** : Prometheus metrics

## 🏗️ Architecture

### Microservices (7 services)
```
┌─────────────────┐    ┌──────────────────────────────────────┐
│   Gateway       │    │            Services Backend          │
│   (Port 8000)   │────┤                                      │
└─────────────────┘    │  ┌─────────────┐ ┌─────────────────┐ │
                       │  │Auth Service │ │ School Service  │ │
                       │  │(Port 8001)  │ │ (Port 8002)     │ │
                       │  └─────────────┘ └─────────────────┘ │
                       │                                      │
                       │  ┌─────────────┐ ┌─────────────────┐ │
                       │  │Evaluation   │ │Communication    │ │
                       │  │(Port 8004)  │ │ (Port 8006)     │ │
                       │  └─────────────┘ └─────────────────┘ │
                       │                                      │
                       │  ┌─────────────┐ ┌─────────────────┐ │
                       │  │Comptabilité │ │ Reporting       │ │
                       │  │(Port 8007)  │ │ (Port 8009)     │ │
                       │  └─────────────┘ └─────────────────┘ │
                       └──────────────────────────────────────┘
```

### Services détaillés
- **🔐 Auth Service** : Authentification JWT/Firebase, gestion utilisateurs
- **🏫 School Service** : Écoles, classes, élèves, enseignants, discipline
- **📊 Evaluation Service** : Notes, bulletins, évaluations
- **💬 Communication Service** : Notifications SMS/Email, messages
- **💰 Comptabilité Service** : Frais scolaires, paiements, comptabilité
- **📈 Reporting Service** : Rapports, statistiques, tableaux de bord
- **🌐 Gateway** : Point d'entrée unique, routage, load balancing

### Multi-tenant
Chaque service supporte le multi-tenant avec isolation par schéma PostgreSQL, permettant de gérer plusieurs établissements scolaires de manière sécurisée.

## 🛠️ Setup Local

### 🪟 Utilisateurs Windows
**Le projet est 100% compatible Windows !** Consultez la documentation dédiée :
- **[Guide Windows Complet](WINDOWS_SETUP.md)** - Installation et configuration détaillées
- **[Quick Start Windows](demarrage_rapide/QUICK_START_WINDOWS.md)** - Démarrage rapide en 2 minutes

```powershell
# Démarrage rapide Windows
.\scripts\start-docker.ps1
```

### Prérequis
- **Docker** & **Docker Compose** v2+
- **Python** 3.9+ (pour développement local)
- **Git** 2.30+

### Installation rapide (Linux/Mac)
```bash
# 1. Cloner le repository
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi

# 2. Configurer l'environnement
cp .env.example .env
cp backend/.env.example backend/.env

# 3. Démarrer l'infrastructure complète
cd backend/docker
docker compose up -d --build

# 4. Vérifier le démarrage (attendre 30s)
curl http://localhost:8000/health  # Gateway
curl http://localhost:8001/health  # Auth Service
curl http://localhost:8002/health  # School Service
```

### Développement local (optionnel)

**Linux/Mac :**
```bash
# Créer environnement virtuel Python
cd backend
python -m venv .venv
source .venv/bin/activate

# Installer dépendances
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Configurer pre-commit hooks
pre-commit install
```

**Windows (PowerShell) :**
```powershell
# Créer environnement virtuel Python
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Installer dépendances
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Configurer pre-commit hooks
pre-commit install
```

## 🧪 Tests

### Tests d'intégration complets
```bash
# Test complet de tous les services
cd backend
python test_docker_complete.py

# Test des services individuels
python test_docker_services.py

# Tests unitaires (par service)
cd microservices/auth-service
pytest tests/ -v --cov=app
```

### CI/CD
Les tests sont automatiquement exécutés sur GitHub Actions :
- **Linting** : Ruff + Black sur tous les services
- **Tests unitaires** : Pytest avec coverage
- **Sécurité** : Bandit + Safety scan
- **Docker** : Build et test des conteneurs
- **Documentation** : Validation des liens Markdown

## 🗄️ Migrations Base de Données

### Alembic (par service)
```bash
# Générer une migration
cd backend/microservices/auth-service
alembic revision --autogenerate -m "Description migration"

# Appliquer les migrations
alembic upgrade head

# Vérifier l'état
alembic current
alembic history
```

### Initialisation données
```bash
# Données de test (à implémenter)
python backend/scripts/seed_data.py --env=development
```

## 📚 Documentation API

### Endpoints principaux
- **Gateway** : http://localhost:8000/docs
- **Auth Service** : http://localhost:8001/docs
- **School Service** : http://localhost:8002/docs
- **Evaluation Service** : http://localhost:8004/docs
- **Communication Service** : http://localhost:8006/docs
- **Comptabilité Service** : http://localhost:8007/docs
- **Reporting Service** : http://localhost:8009/docs

### Génération client TypeScript
```bash
# Générer client TS depuis OpenAPI
npx openapi-generator-cli generate \
  -i http://localhost:8000/openapi.json \
  -g typescript-axios \
  -o frontend/src/api/
```

## 🚀 Déploiement

### Staging
```bash
# Déploiement automatique via GitHub Actions
git push origin develop
# → Déclenche deploy-staging.yml
```

### Production
```bash
# Tag de release
git tag v1.0.0
git push origin v1.0.0
# → Déclenche deploy-production.yml
```

### Configuration secrets
- **GitHub Secrets** : Variables d'environnement sensibles
- **Firebase** : Clés de service pour authentification OTP
- **Twilio** : Credentials SMS (communication-service)
- **Database** : URLs de connexion production

## 🌿 Stratégie de Branches

### GitFlow
- **`main`** : Production stable
- **`develop`** : Développement principal
- **`feature/*`** : Nouvelles fonctionnalités
- **`release/*`** : Préparation releases
- **`hotfix/*`** : Corrections urgentes

### Protections
- **Required reviews** : 2 approbations minimum
- **Status checks** : CI doit passer
- **Linear history** : Rebase obligatoire
- **Admin restrictions** : Pas de push direct sur main/develop

## 👥 Contribution

### Workflow
1. **Fork** le repository
2. **Créer** une branche feature : `git checkout -b feature/ma-fonctionnalite`
3. **Développer** avec tests et documentation
4. **Commit** selon [Conventional Commits](https://www.conventionalcommits.org/)
5. **Push** et créer une **Pull Request**

### Standards
- **Code style** : Ruff + Black (auto-formatage)
- **Tests** : Coverage minimum 80%
- **Documentation** : Docstrings pour toutes les fonctions publiques
- **Sécurité** : Pas de secrets en dur, scan automatique

Voir [CONTRIBUTING.md](CONTRIBUTING.md) pour le guide détaillé.

## 🚀 Onboarding Nouveau Développeur

### Setup rapide (10 étapes)
1. **Cloner** : `git clone https://github.com/GuelorKasereka/Projet-Taasisi.git`
2. **Configurer** : `cp .env.example .env && cp backend/.env.example backend/.env`
3. **Démarrer** : `cd backend/docker && docker compose up -d --build`
4. **Tester** : `python backend/test_docker_complete.py`
5. **Venv** : `cd backend && python -m venv .venv && source .venv/bin/activate`
6. **Dépendances** : `pip install -r requirements.txt`
7. **Pre-commit** : `pre-commit install`
8. **IDE** : Configurer Ruff + Black dans votre éditeur
9. **Branche test** : `git checkout -b test/mon-nom`
10. **Premier commit** : Modifier ce README, commit, push, créer PR

## 📞 Liens & Contact

- **🔗 Repository** : [GitHub](https://github.com/GuelorKasereka/Projet-Taasisi)
- **🐛 Issues** : [Bug Reports](https://github.com/GuelorKasereka/Projet-Taasisi/issues)
- **📧 Contact** : kaserekaonotese@gmail.com
- **👤 Auteur** : Guelor Kasereka

## 📄 Licence

Ce projet est sous licence [MIT](LICENSE) - voir le fichier LICENSE pour plus de détails.

---

**🎯 Prêt à contribuer ?** Suivez le guide d'onboarding ci-dessus et rejoignez l'aventure !
