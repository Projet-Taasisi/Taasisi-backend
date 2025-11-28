# 📚 Leçons Apprises - Exécution Locale vs Docker

**Date**: 25 octobre 2025  
**Contexte**: Tentative d'exécution en mode local (Python) avec infrastructure Docker

---

## 🎯 Objectif Initial

Exécuter les services Python en local tout en gardant PostgreSQL et Redis sur Docker (mode hybride).

## ⚠️ Problèmes Rencontrés

### 1. **asyncpg + Windows + Docker PostgreSQL**

**Problème**: 
```
asyncpg.exceptions.ConnectionDoesNotExistError: 
connection was closed in the middle of operation
```

**Cause**: Bug connu d'`asyncpg` sur Windows lors de connexions à PostgreSQL via Docker.

**Solutions possibles**:
- ✅ Mode Docker complet (RECOMMANDÉ)
- ❌ Passer à psycopg2 (nécessite réécriture du code async)
- ❌ Installer PostgreSQL en local (complexe)

### 2. **Fichiers .env interfèrent avec Docker**

**Problème**:
```
pydantic_core._pydantic_core.ValidationError: 
Extra inputs are not permitted [type=extra_forbidden]
```

**Cause**: Les fichiers `.env` créés pour le mode local sont copiés dans les images Docker et causent des erreurs de validation Pydantic.

**Solution**: 
- Supprimer les `.env` avant de builder
- OU ajouter `.env` dans `.dockerignore`

### 3. **Dépendances manquantes**

**Modules ajoutés durant les tests**:
- `tenacity==8.2.3` (Gateway)
- `httpx==0.25.2` (School)
- `psutil==5.9.5` (School)
- `PyJWT==2.8.0` (School)

**Leçon**: Vérifier tous les imports Python et s'assurer que les packages correspondants sont dans `requirements.txt`.

### 4. **Ports PostgreSQL**

**Problème initial**: Seules 3 bases de données étaient mappées sur des ports externes.

**Solution appliquée**: Ajout des mappings de ports dans `docker-compose.yml`:
- `evaluation-db`: 5436
- `communication-db`: 5437
- `accounting-db`: 5438

---

## ✅ Solution Finale: Mode Docker Complet

**Avantages**:
- ✅ Fonctionne parfaitement sur Windows/Mac/Linux
- ✅ Isolation complète et reproductible
- ✅ Pas de problèmes de compatibilité
- ✅ Configuration simplifiée
- ✅ Idéal pour démo et tests d'intégration

**Inconvénients**:
- ⏳ Build initial plus long
- 💾 Utilisation de ressources (~4-5 GB RAM)
- 🔧 Moins pratique pour debugging approfondi

---

## 💻 Mode Local (Sans Docker)

**Pour réussir un mode 100% local, il faudrait**:

### Installation

1. **PostgreSQL 14+**
   ```powershell
   # Installer PostgreSQL en local
   # Créer les 6 bases de données
   CREATE DATABASE auth_db;
   CREATE DATABASE school_db;
   CREATE DATABASE evaluation_db;
   CREATE DATABASE communication_db;
   CREATE DATABASE accounting_db;
   CREATE DATABASE reporting_db;
   ```

2. **Redis 7+**
   ```powershell
   choco install redis-64
   redis-server --service-start
   ```

3. **Python 3.9-3.12**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

### Configuration

Créer des fichiers `.env` par service avec les bonnes URLs:
```env
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/auth_db
REDIS_URL=redis://localhost:6379/0
```

### Démarrage

Lancer chaque service manuellement dans un terminal séparé:
```powershell
cd microservices/auth-service
uvicorn app.main:app --port 8001 --reload
```

---

## 🎯 Recommandations

### Pour le Développement Quotidien

**Utiliser Docker** avec les avantages suivants:

```powershell
# Démarrage rapide
cd backend/docker
docker compose up -d

# Voir les logs en direct
docker compose logs -f auth-service

# Redémarrer un service après modification
docker compose restart auth-service
```

### Pour le Debugging Avancé

**Si vraiment nécessaire**, utiliser le mode hybride:
- PostgreSQL et Redis en Docker
- UN SEUL service Python en local (celui à debugger)
- Les autres services en Docker

**Exemple**:
```powershell
# Infrastructure + tous les services sauf auth
docker compose up -d

# Arrêter auth-service Docker
docker compose stop auth-service

# Lancer auth en local avec debugger
cd microservices/auth-service
python -m debugpy --listen 5678 -m uvicorn app.main:app --port 8001
```

---

## 📊 Comparaison des Modes

| Critère | Docker Complet | Mode Local | Hybride |
|---------|----------------|------------|---------|
| **Facilité d'installation** | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐ |
| **Stabilité** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐ |
| **Performance** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **Debugging** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **Compatibilité Windows** | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐ |
| **Isolation** | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐ |

---

## 🔧 Commandes Utiles

### Docker

```powershell
# Démarrer tout
docker compose up -d

# Voir les conteneurs
docker compose ps

# Logs d'un service
docker compose logs -f auth-service

# Redémarrer un service
docker compose restart auth-service

# Arrêter tout
docker compose down

# Arrêter et supprimer les données
docker compose down -v

# Rebuild complet
docker compose build --no-cache
docker compose up -d
```

### Local

```powershell
# Activer environnement virtuel
.\.venv\Scripts\Activate.ps1

# Installer dépendances
pip install -r requirements.txt

# Lancer un service
cd microservices/auth-service
uvicorn app.main:app --port 8001 --reload

# Tests
pytest tests/ -v --cov=app
```

---

## 🎓 Conclusion

Pour ce projet spécifique:
- **Mode Docker complet = Choix optimal** ✅
- Compatible Windows sans problèmes
- Facile à démarrer et reproduire
- Idéal pour développement et démo

Le mode local pur nécessiterait trop de configuration et présente des problèmes de compatibilité asyncpg/Windows.

---

**Fin du document**
