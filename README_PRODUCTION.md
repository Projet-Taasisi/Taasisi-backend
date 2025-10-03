# 🏫 Plateforme École - Système de Gestion Scolaire

[![CI Status](https://github.com/GuelorKasereka/Projet-Taasisi/workflows/CI/badge.svg)](https://github.com/GuelorKasereka/Projet-Taasisi/actions)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue)](https://docker.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104.1-green)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Plateforme complète de gestion scolaire avec architecture microservices pour faciliter l'implication des parents dans le suivi scolaire de leurs enfants dans les écoles secondaires de Bunia/Goma, République Démocratique du Congo.**

## 🚀 Statut du Projet

- ✅ **Backend**: 100% fonctionnel (7 microservices)
- ✅ **Infrastructure**: Docker Compose complet
- ✅ **API Gateway**: Opérationnel avec routage intelligent
- ✅ **Base de données**: 6 bases PostgreSQL dédiées
- ✅ **Frontend Web**: Interface admin React complète
- 🚧 **Mobile**: En développement (Flutter)
- 📈 **Production**: Prêt pour déploiement

## 🏗️ Architecture Technique

### **Stack Technologique**

**Backend (Microservices)**
- **Framework**: FastAPI 0.104.1 + Python 3.9+
- **Base de données**: PostgreSQL 14 (6 bases dédiées)
- **Cache**: Redis 7
- **Messagerie**: RabbitMQ 3
- **API Gateway**: Routage intelligent + Rate limiting
- **Authentification**: JWT + Firebase OTP (hybride)
- **Monitoring**: Prometheus + métriques custom
- **Déploiement**: Docker + Docker Compose

**Frontend**
- **Web Admin**: React 18 + TypeScript + Tailwind CSS
- **Mobile**: Flutter (en développement)
- **Documentation**: Swagger UI + OpenAPI 3.0

### **Architecture Microservices**

| Service | Port | Responsabilités | Base de Données |
|---------|------|----------------|----------------|
| 🌐 **Gateway** | 8000 | Routage, auth, rate limiting | N/A |
| 🔐 **Auth Service** | 8001 | JWT + Firebase OTP, utilisateurs | auth_db (5433) |
| 🏫 **School Service** | 8002 | Écoles, classes, enseignants, élèves | school_db (5434) |
| 📊 **Evaluation Service** | 8004 | Notes, bulletins, évaluations | evaluation_db (5436) |
| 💬 **Communication Service** | 8006 | SMS, notifications, communications | communication_db (5437) |
| 💰 **Comptabilité Service** | 8007 | Frais scolaires, paiements | accounting_db (5438) |
| 📈 **Reporting Service** | 8009 | Rapports, statistiques, analytics | reporting_db (5435) |

**Infrastructure Partagée**
- Redis (6379) - Cache et sessions
- RabbitMQ (5672/15672) - Messagerie inter-services
- PostgreSQL - 6 bases dédiées (ports 5433-5438)

## 🚀 Guide Setup Local

### **Prérequis**

```bash
# Vérifier les prérequis
python --version    # Python 3.9+
docker --version    # Docker 20.10+
docker compose version  # Docker Compose 2.0+
git --version       # Git 2.30+
```

### **Installation Rapide (10 étapes)**

```bash
# 1. Cloner le projet
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi

# 2. Aller dans le backend
cd backend

# 3. Créer l'environnement virtuel
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# .venv\Scripts\activate   # Windows

# 4. Installer les dépendances
pip install -r requirements.txt

# 5. Configurer les variables d'environnement
cp .env.example .env
# Éditer .env avec vos valeurs

# 6. Démarrer l'infrastructure Docker
cd docker
docker compose up -d

# 7. Vérifier que tous les services sont actifs
docker compose ps

# 8. Tester les endpoints de santé
curl http://localhost:8000/health
curl http://localhost:8001/health

# 9. Accéder à la documentation API
open http://localhost:8000/api/docs

# 10. Initialiser les données de test (optionnel)
cd ../
python scripts/init_test_data.py
```

### **Variables d'Environnement (.env)**

```bash
# Base de données
DATABASE_URL=postgresql://postgres:postgres@localhost:5433/auth_db

# JWT Configuration
JWT_SECRET_KEY=your-super-secret-jwt-key-here
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=30

# Redis
REDIS_URL=redis://localhost:6379/0

# RabbitMQ
RABBITMQ_URL=amqp://admin:admin123@localhost:5672/

# Firebase (pour OTP)
GOOGLE_APPLICATION_CREDENTIALS=/path/to/firebase-credentials.json
FIREBASE_PROJECT_ID=your-firebase-project-id

# Twilio (pour SMS)
TWILIO_ACCOUNT_SID=your-twilio-sid
TWILIO_AUTH_TOKEN=your-twilio-token
TWILIO_PHONE_NUMBER=+1234567890

# Environnement
ENVIRONMENT=development
```

## 🧪 Guide Tests

### **Tests d'Intégration**

```bash
# Tests complets Docker
cd backend
python test_docker_complete.py

# Tests services individuels
python test_all_services.py

# Tests de santé standardisés
python test_standardized_health_checks.py
```

### **Tests Unitaires (à implémenter)**

```bash
# Structure recommandée par service
backend/
├── microservices/
│   ├── auth-service/
│   │   ├── tests/
│   │   │   ├── test_auth.py
│   │   │   ├── test_models.py
│   │   │   └── test_api.py
│   │   └── pytest.ini
```

### **CI/CD**

Le projet utilise **GitHub Actions** avec 5 workflows :

- `ci.yml` - Tests et validation continue
- `docker-validation.yml` - Validation Docker
- `security-scan.yml` - Scan de sécurité
- `deploy-staging.yml` - Déploiement staging
- `deploy-production.yml` - Déploiement production

## 🗃️ Guide Migrations DB

### **Alembic Configuration**

```bash
# Initialiser les migrations (déjà fait)
alembic init migrations

# Créer une nouvelle migration
alembic revision --autogenerate -m "Description de la migration"

# Appliquer les migrations
alembic upgrade head

# Voir l'historique
alembic history

# Revenir à une version précédente
alembic downgrade -1
```

### **Migrations par Service**

Chaque microservice gère ses propres migrations :

```bash
# Auth Service
cd microservices/auth-service
alembic upgrade head

# School Service  
cd microservices/school-service
alembic upgrade head
```

## 📚 Documentation API

### **Endpoints Principaux**

- **Gateway**: http://localhost:8000/api/docs
- **Auth Service**: http://localhost:8001/docs
- **School Service**: http://localhost:8002/docs
- **Evaluation Service**: http://localhost:8004/docs
- **Communication Service**: http://localhost:8006/docs
- **Comptabilité Service**: http://localhost:8007/docs
- **Reporting Service**: http://localhost:8009/docs

### **Génération Client TypeScript**

```bash
# Installer openapi-generator
npm install -g @openapitools/openapi-generator-cli

# Générer le client TypeScript
openapi-generator-cli generate \
  -i http://localhost:8000/api/openapi.json \
  -g typescript-axios \
  -o frontend/src/api/generated
```

## 🚀 Déploiement

### **Staging**

```bash
# Déploiement automatique via GitHub Actions
git push origin develop

# Ou déploiement manuel
cd backend/docker
docker compose -f docker-compose.staging.yml up -d
```

### **Production**

```bash
# Via GitHub Actions (recommandé)
git tag v1.0.0
git push origin v1.0.0

# Ou déploiement manuel
cd backend/docker
docker compose -f docker-compose.prod.yml up -d
```

### **Secrets de Production**

- Utiliser **GitHub Secrets** pour les variables sensibles
- Configurer **Vault** pour la gestion avancée des secrets
- Jamais de secrets en dur dans le code

### **Monitoring Production**

- **Health Checks**: Endpoints `/health` sur tous les services
- **Metrics**: Prometheus + Grafana
- **Logs**: Centralisés via Docker logs
- **Alerting**: À configurer selon l'infrastructure

## 🌿 Stratégie de Branches

### **Modèle GitFlow**

```
main              # Production stable
├── develop       # Intégration continue
├── feature/*     # Nouvelles fonctionnalités
├── release/*     # Préparation releases
└── hotfix/*      # Corrections urgentes
```

### **Règles de Merge**

- **Pull Requests obligatoires** pour develop et main
- **2 reviewers minimum** pour main
- **Tests CI passants** requis
- **Linear history** préférée
- **Squash commits** pour features

## 👥 Onboarding Nouveau Développeur

### **Checklist Onboarding (15 étapes)**

1. ✅ **Accès GitHub** - Inviter au repository
2. ✅ **Cloner le projet** - `git clone https://github.com/GuelorKasereka/Projet-Taasisi.git`
3. ✅ **Setup environnement** - Python 3.9+, Docker, Node.js
4. ✅ **Créer .env** - Copier depuis `.env.example`
5. ✅ **Démarrer Docker** - `docker compose up -d`
6. ✅ **Vérifier services** - Tester tous les endpoints `/health`
7. ✅ **Configurer IDE** - Extensions Python, Docker, Git
8. ✅ **Installer pre-commit** - `pre-commit install`
9. ✅ **Lancer tests** - `python test_docker_complete.py`
10. ✅ **Explorer API docs** - http://localhost:8000/api/docs
11. ✅ **Créer branche test** - `git checkout -b test/onboarding`
12. ✅ **Modifier README** - Ajouter son nom dans contributors
13. ✅ **Commit conventionnel** - `git commit -m "docs: add contributor"`
14. ✅ **Créer PR** - Via GitHub interface
15. ✅ **Merge après review** - Validation par équipe

### **Resources Onboarding**

- 📖 **Architecture**: `/docs/ARCHITECTURE.md`
- 🔧 **Setup**: `/docs/SETUP.md`
- 🧪 **Testing**: `/docs/TESTING.md`
- 🚀 **Deployment**: `/docs/DEPLOYMENT.md`
- 🤝 **Contributing**: `/CONTRIBUTING.md`

## 🤝 Contribution

### **Conventional Commits**

```bash
# Types de commits
feat: nouvelle fonctionnalité
fix: correction de bug
docs: documentation
style: formatage, point-virgules manquants, etc.
refactor: refactoring de code
test: ajout de tests
chore: maintenance, dépendances
```

### **Exemple de PR Description**

```markdown
## 🎯 Description
Ajouter l'authentification Firebase OTP pour les parents

## 🔄 Type de changement
- [ ] Bug fix
- [x] Nouvelle fonctionnalité
- [ ] Breaking change
- [ ] Documentation

## ✅ Tests
- [x] Tests unitaires passent
- [x] Tests d'intégration passent
- [x] Tests manuels effectués

## 📋 Checklist
- [x] Code suit les conventions du projet
- [x] Auto-review effectuée
- [x] Documentation mise à jour
- [x] Pas de secrets exposés
```

## 👨‍💻 Équipe & Support

### **Mainteneur Principal**
**Guelor Kasereka**
- GitHub: [@GuelorKasereka](https://github.com/GuelorKasereka)
- Email: kaserekaonotese@gmail.com

### **Support**
- 🐛 **Issues**: [GitHub Issues](https://github.com/GuelorKasereka/Projet-Taasisi/issues)
- 💬 **Discussions**: [GitHub Discussions](https://github.com/GuelorKasereka/Projet-Taasisi/discussions)
- 📧 **Email**: support@ecole-platform.com

### **Liens Utiles**
- 🌐 **Repository**: https://github.com/GuelorKasereka/Projet-Taasisi
- 📚 **Documentation**: https://github.com/GuelorKasereka/Projet-Taasisi/wiki
- 🚀 **Releases**: https://github.com/GuelorKasereka/Projet-Taasisi/releases

## 📄 Licence

Ce projet est sous licence **MIT**. Voir le fichier [LICENSE](LICENSE) pour plus de détails.

---

<div align="center">
  <strong>🏫 Plateforme École - Révolutionner l'éducation en RDC</strong><br>
  <em>Développé avec ❤️ par l'équipe Taasisi</em>
</div>
