# 🤝 Guide de Contribution - Plateforme École

Merci de votre intérêt pour contribuer à la **Plateforme École** ! Ce guide vous aidera à contribuer efficacement au projet.

## 🚀 Démarrage Rapide

### **Prérequis**
- Python 3.9+
- Docker & Docker Compose
- Git
- Node.js 18+ (pour le frontend)

### **Setup Initial**
```bash
# 1. Fork le projet sur GitHub
# 2. Cloner votre fork
git clone https://github.com/VOTRE-USERNAME/Projet-Taasisi.git
cd Projet-Taasisi

# 3. Ajouter le remote upstream
git remote add upstream https://github.com/GuelorKasereka/Projet-Taasisi.git

# 4. Setup environnement backend
cd backend
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
pip install -r requirements.txt

# 5. Configurer pre-commit
pre-commit install

# 6. Démarrer les services
cd docker
docker compose up -d
```

## 🌿 Workflow de Développement

### **1. Créer une Branche Feature**
```bash
# Synchroniser avec upstream
git checkout develop
git pull upstream develop

# Créer nouvelle branche
git checkout -b feature/AUTH-123-nouvelle-fonctionnalite
```

### **2. Conventions de Nommage des Branches**
```bash
feature/SERVICE-ISSUE-description    # Nouvelle fonctionnalité
bugfix/SERVICE-ISSUE-description     # Correction de bug
hotfix/CRITICAL-description          # Correction urgente
docs/SECTION-description             # Documentation
refactor/SERVICE-description         # Refactoring
```

### **3. Standards de Code**

**Conventional Commits :**
```bash
# Format: type(scope): description
feat(auth): add Firebase OTP authentication
fix(gateway): resolve 404 routing issue
docs(readme): update installation guide
style(school): format code with black
refactor(eval): optimize grade calculation
test(comm): add SMS notification tests
chore(deps): update FastAPI version
ci(github): add security scan workflow
perf(db): optimize database queries
```

**Code Style :**
- **Linting** : `ruff` pour Python
- **Formatage** : `black` pour Python
- **Type hints** : Obligatoires pour nouvelles fonctions
- **Docstrings** : Format Google style
- **Tests** : Coverage minimum 70%

### **4. Tests Obligatoires**
```bash
# Tests unitaires
cd backend/microservices/SERVICE-NAME
pytest tests/ -v

# Tests d'intégration
cd backend
python test_docker_complete.py

# Pre-commit checks
pre-commit run --all-files
```

## 📋 Checklist Pull Request

### **Avant de Soumettre**
- [ ] ✅ Code suit les conventions (ruff + black)
- [ ] 🧪 Tests ajoutés/mis à jour
- [ ] 📊 Coverage maintenu (>70%)
- [ ] 📚 Documentation mise à jour
- [ ] 🔒 Aucun secret exposé
- [ ] 🐳 Tests Docker passent
- [ ] ✅ Pre-commit hooks passent

### **Description PR**
Utilisez le template automatique qui inclut :
- 🎯 Description claire des changements
- 🔄 Type de changement (feature/fix/docs)
- 🧪 Tests effectués
- 🔗 Issues liées (`Closes #123`)

## 🏗️ Architecture du Projet

### **Microservices (Backend)**
```
backend/microservices/
├── gateway/           # 🌐 API Gateway (8000)
├── auth-service/      # 🔐 Authentification (8001)
├── school-service/    # 🏫 Gestion scolaire (8002)
├── evaluation-service/ # 📊 Évaluations (8004)
├── communication-service/ # 💬 Communications (8006)
├── comptabilite-service/  # 💰 Comptabilité (8007)
└── reporting-service/     # 📈 Rapports (8009)
```

### **Responsabilités par Service**
- **Gateway** : Routage, authentification, rate limiting
- **Auth** : JWT + Firebase OTP, gestion utilisateurs
- **School** : Écoles, classes, enseignants, élèves, discipline
- **Evaluation** : Notes, bulletins, évaluations
- **Communication** : SMS, notifications, communications
- **Comptabilité** : Frais scolaires, paiements
- **Reporting** : Rapports, statistiques, analytics

## 🧪 Guide Tests

### **Structure Tests par Service**
```
microservices/SERVICE-NAME/
├── tests/
│   ├── __init__.py
│   ├── conftest.py      # Configuration pytest
│   ├── test_models.py   # Tests modèles
│   ├── test_api.py      # Tests endpoints
│   └── test_SERVICE.py  # Tests spécifiques
└── pytest.ini          # Configuration pytest
```

### **Types de Tests**
1. **Tests Unitaires** : Fonctions, modèles, utilitaires
2. **Tests API** : Endpoints, validation, erreurs
3. **Tests d'Intégration** : Services, base de données
4. **Tests Docker** : Containers, networking

### **Commandes Tests**
```bash
# Test service spécifique
cd microservices/auth-service
pytest tests/ -v --cov=app

# Tests complets
cd backend
python test_docker_complete.py

# Tests avec coverage
pytest --cov=app --cov-report=html
```

## 🔒 Sécurité et Bonnes Pratiques

### **Gestion des Secrets**
- ❌ **JAMAIS** de secrets en dur dans le code
- ✅ Utiliser variables d'environnement
- ✅ Fichier `.env.example` pour la documentation
- ✅ Pre-commit hooks détectent les secrets

### **Authentification**
- **JWT** : Personnel administratif
- **Firebase OTP** : Parents et enseignants
- **Multi-tenant** : Isolation par école

### **Base de Données**
- **Migrations** : Toujours via Alembic
- **Backup** : Stratégie documentée
- **Isolation** : Une DB par microservice

## 🐛 Debugging et Support

### **Logs Services**
```bash
# Logs Docker
docker compose logs -f SERVICE-NAME

# Logs locaux
cd microservices/SERVICE-NAME
tail -f logs/app.log
```

### **Health Checks**
```bash
# Vérifier tous les services
curl http://localhost:8000/api/services

# Service spécifique
curl http://localhost:8001/health
```

### **Debugging Docker**
```bash
# État des containers
docker compose ps

# Entrer dans un container
docker compose exec SERVICE-NAME bash

# Redémarrer un service
docker compose restart SERVICE-NAME
```

## 📞 Support et Communication

### **Canaux de Communication**
- 🐛 **Bugs** : [GitHub Issues](https://github.com/GuelorKasereka/Projet-Taasisi/issues)
- 💡 **Discussions** : [GitHub Discussions](https://github.com/GuelorKasereka/Projet-Taasisi/discussions)
- 📧 **Contact Direct** : Guelormangadima81@gmail.com

### **Processus de Review**
1. **Auto-review** : Relire son propre code
2. **Tests** : Vérifier que tous les tests passent
3. **Documentation** : Mettre à jour si nécessaire
4. **PR** : Créer avec template complet
5. **Review** : Attendre validation équipe
6. **Merge** : Squash commits si nécessaire

## 🎯 Types de Contributions

### **🐛 Corrections de Bugs**
1. Créer issue avec reproduction steps
2. Branche `bugfix/SERVICE-ISSUE-description`
3. Tests reproduisant le bug
4. Correction + tests validant la fix

### **✨ Nouvelles Fonctionnalités**
1. Discussion dans GitHub Discussions
2. Issue détaillée avec spécifications
3. Branche `feature/SERVICE-ISSUE-description`
4. Implémentation + tests + documentation

### **📚 Documentation**
1. Branche `docs/SECTION-description`
2. Mise à jour README, guides, API docs
3. Validation liens et exemples

### **🔧 Améliorations Techniques**
1. Branche `refactor/SERVICE-description`
2. Maintenir compatibilité API
3. Tests de non-régression

## 🏆 Reconnaissance

Les contributeurs sont reconnus dans :
- 📄 **CONTRIBUTORS.md** : Liste des contributeurs
- 🎉 **Releases** : Mention dans changelog
- 🌟 **README** : Section remerciements

## 📚 Ressources Utiles

- 📖 **Architecture** : `/docs/ARCHITECTURE.md`
- 🔧 **Setup** : `/docs/SETUP.md`
- 🧪 **Testing** : `/docs/TESTING.md`
- 🚀 **Deployment** : `/docs/DEPLOYMENT.md`
- 🔒 **Security** : `/SECURITY.md`

---

**Merci de contribuer à l'amélioration de l'éducation en RDC ! 🇨🇩**