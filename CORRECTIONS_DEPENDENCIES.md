# 📦 Corrections des Dépendances Python

**Date**: 25 octobre 2025  
**Contexte**: Résolution des dépendances manquantes pour l'exécution Docker

---

## 🎯 Problème Initial

Lors du démarrage des services Docker, plusieurs erreurs `ModuleNotFoundError` sont apparues car des dépendances Python n'étaient pas listées dans les fichiers `requirements.txt`.

## ✅ Dépendances Ajoutées

### 1. **Gateway** (`microservices/gateway/requirements.txt`)
```
tenacity==8.2.3
```
- **Raison**: Utilisé pour la gestion des retries dans les appels inter-services

### 2. **School Service** (`microservices/school-service/requirements.txt`)
```
httpx==0.25.2
psutil==5.9.5
PyJWT==2.8.0
```
- **httpx**: Client HTTP asynchrone
- **psutil**: Monitoring système
- **PyJWT**: Gestion des tokens JWT

### 3. **Evaluation Service** (`microservices/evaluation-service/requirements.txt`)
```
PyJWT==2.8.0
httpx==0.25.2
requests==2.31.0
structlog==23.2.0
psutil==5.9.5
apscheduler==3.10.4
```
- **PyJWT**: Validation des tokens
- **httpx**: Appels API async
- **requests**: Appels API sync
- **structlog**: Logging structuré
- **psutil**: Métriques système
- **apscheduler**: Tâches planifiées

### 4. **Communication Service** (`microservices/communication-service/requirements.txt`)
```
PyJWT==2.8.0
httpx==0.25.2
requests==2.31.0
structlog==23.2.0
```
- Mêmes raisons que Evaluation Service

### 5. **Comptabilité Service** (`microservices/comptabilite-service/requirements.txt`)
```
PyJWT==2.8.0
httpx==0.25.2
requests==2.31.0
structlog==23.2.0
psutil==5.9.5
apscheduler==3.10.4
```
- **apscheduler**: Pour la génération automatique des factures et rappels

### 6. **Reporting Service** (`microservices/reporting-service/requirements.txt`)
```
PyJWT==2.8.0
httpx==0.25.2
requests==2.31.0
structlog==23.2.0
psutil==5.9.5
apscheduler==3.10.4
```
- **apscheduler**: Pour la génération périodique des rapports

---

## 🐳 Infrastructure Ajoutée

### RabbitMQ (`docker-compose.yml`)
```yaml
rabbitmq:
  image: rabbitmq:3-management-alpine
  ports:
    - "5672:5672"    # AMQP port
    - "15672:15672"  # Management UI
  environment:
    - RABBITMQ_DEFAULT_USER=guest
    - RABBITMQ_DEFAULT_PASS=guest
  networks:
    - ecole-network
```
- **Raison**: Services school, communication, etc. attendent une connexion RabbitMQ pour la communication asynchrone

### Ports PostgreSQL Mappés
Ajout des mappings de ports pour toutes les bases de données:
- `evaluation-db`: **5436:5432**
- `communication-db`: **5437:5432**
- `accounting-db`: **5438:5432**

---

## 🔧 Corrections Dockerfile

### Reporting Service (`docker/services/reporting-service.Dockerfile`)
```dockerfile
# Création du dossier logs
RUN mkdir -p /app/logs
```
- **Raison**: Le code utilise `logging.FileHandler("logs/audit.log")` qui nécessite que le dossier existe

---

## 📊 État Final des Services

| Service | Port | Statut | Dépendances Critiques |
|---------|------|--------|----------------------|
| **Gateway** | 8000 | ✅ OK | tenacity |
| **Auth** | 8001 | ✅ OK | (déjà complètes) |
| **School** | 8002 | ✅ OK | httpx, psutil, PyJWT |
| **Evaluation** | 8004 | 🔄 | PyJWT, httpx, requests, structlog, psutil, apscheduler |
| **Communication** | 8006 | ✅ OK | PyJWT, httpx, requests, structlog |
| **Comptabilité** | 8007 | ✅ OK | PyJWT, httpx, requests, structlog, psutil, apscheduler |
| **Reporting** | 8009 | 🔄 | PyJWT, httpx, requests, structlog, psutil, apscheduler |

---

## 🛠️ Commandes de Reconstruction

### Nettoyage complet et rebuild
```powershell
# Arrêter tous les conteneurs
docker compose down

# Nettoyer complètement Docker (images, cache, volumes)
docker system prune -af --volumes

# Reconstruire sans cache
docker compose build --pull --no-cache

# Démarrer
docker compose up -d
```

### Rebuild d'un service spécifique
```powershell
# Reconstruire un seul service
docker compose build --no-cache evaluation-service

# Redémarrer le service
docker compose up -d evaluation-service
```

---

## 📝 Leçons Apprises

### 1. **Vérifier TOUS les imports Python**
Parcourir tous les fichiers `.py` et s'assurer que chaque `import` a son package correspondant dans `requirements.txt`:
```python
import jwt          → PyJWT
import httpx        → httpx
import requests     → requests
import structlog    → structlog
import psutil       → psutil
from apscheduler... → apscheduler
```

### 2. **Docker cache peut masquer les problèmes**
- `docker compose build` seul peut utiliser le cache
- Utiliser `--no-cache` pour garantir un rebuild complet
- `docker system prune -af` pour nettoyer tout

### 3. **Tester par service**
Ne pas attendre que TOUS les services soient construits pour tester. Construire et tester un par un:
```powershell
docker compose build service1
docker compose up -d service1
docker compose logs service1
```

### 4. **Requirements.txt doivent être exhaustifs**
Même si un package est une dépendance transitive, il est mieux de l'ajouter explicitement si le code l'utilise directement.

---

## 🎯 Prochaines Étapes

1. ✅ **Gateway, Auth, School, Communication, Comptabilité** - Opérationnels
2. 🔄 **Evaluation, Reporting** - Reconstruction en cours avec toutes les dépendances
3. 📚 Documenter l'API une fois tous les services opérationnels
4. 🧪 Tests d'intégration entre services

---

## 📚 Ressources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Docker Compose](https://docs.docker.com/compose/)
- [Python Requirements.txt](https://pip.pypa.io/en/stable/reference/requirements-file-format/)
- [APScheduler](https://apscheduler.readthedocs.io/)
- [Structlog](https://www.structlog.org/)

---

**Fin du document**
