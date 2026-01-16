# Rapport de Résolution : Erreur d'Authentification 401

**Date** : 16 Janvier 2026  
**Auteur** : Équipe Backend  
**Statut** : ✅ RÉSOLU

---

## 📋 Résumé Exécutif

L'équipe frontend rencontrait des erreurs **401 Unauthorized** persistantes lors des tentatives de connexion avec l'utilisateur `admin`. Après une analyse approfondie, **trois causes racines** ont été identifiées et corrigées.

---

## 🔴 Symptômes Observés

- Erreur `401 Unauthorized` sur l'endpoint `/api/auth/connexion/mot-de-passe`
- Réponse JSON : `{"detail": "Identifiants invalides"}`
- Le problème persistait malgré l'utilisation des bons identifiants (`admin` / `Admin@123`)
- Le problème affectait uniquement les nouvelles installations Docker

---

## 🔍 Diagnostic

### Endpoint de Diagnostic Créé
Un endpoint temporaire `GET /api/auth/debug-auth` a été créé pour analyser l'état de la base de données.

**Résultat initial :**
```json
{
  "status": "error",
  "error": "relation \"utilisateurs\" does not exist"
}
```

Ce diagnostic a révélé que **les tables de la base de données n'existaient pas**.

---

## 🎯 Causes Racines Identifiées

### 1. Tables Non Créées au Démarrage
**Fichier** : `microservices/auth-service/app/db/session.py`

**Problème** : La fonction `init_db()` vérifiait uniquement la connexion à la base de données mais **ne créait pas les tables**.

**Solution** : Ajout de `Base.metadata.create_all()` pour créer automatiquement les tables au démarrage.

```python
# AVANT (problématique)
async def init_db():
    get_engine(settings.DEFAULT_TENANT_ID)
    # Vérification de connexion seulement...

# APRÈS (corrigé)
async def init_db():
    from ..models.user import Base
    engine = get_engine(settings.DEFAULT_TENANT_ID)
    
    # Création automatique des tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

---

### 2. Configuration PostgreSQL `search_path` Problématique
**Fichier** : `microservices/auth-service/app/db/session.py`

**Problème** : La commande `SET search_path TO public` forçait PostgreSQL à chercher les tables dans un schéma qui n'existait pas toujours.

**Solution** : Désactivation de cette commande pour utiliser le schéma par défaut de PostgreSQL.

```python
# AVANT (problématique)
if not settings.DATABASE_URL.startswith("sqlite"):
    await session.execute(text(f"SET search_path TO {tenant_id}"))

# APRÈS (corrigé - commenté)
# DÉSACTIVÉ: Cette ligne causait des erreurs 401
# if not settings.DATABASE_URL.startswith("sqlite"):
#     await session.execute(text(f"SET search_path TO {tenant_id}"))
```

---

### 3. Fichiers `.env` Manquants
**Fichier** : `docker/docker-compose.yml`

**Problème** : La directive `env_file` référençait des fichiers `.env` qui n'existaient pas pour certains microservices.

**Solution** : Création des fichiers `.env` pour tous les microservices et modification du `.gitignore` pour les inclure dans les commits.

**Fichiers créés :**
- `microservices/gateway/.env`
- `microservices/school-service/.env`
- `microservices/evaluation-service/.env`
- `microservices/communication-service/.env`
- `microservices/communication-service/.env.secret`
- `microservices/comptabilite-service/.env`
- `microservices/reporting-service/.env`

---

## ✅ Vérification de la Résolution

Après les corrections, l'endpoint de diagnostic retourne :

```json
{
  "status": "ok",
  "database": "auth_db",
  "schema": "public",
  "total_users": 1,
  "admin_found": true,
  "admin_details": {
    "nom_utilisateur": "admin",
    "email": "admin@ecole.cd",
    "est_actif": true,
    "statut": "actif",
    "roles": ["super_administrateur"]
  }
}
```

---

## 🚀 Instructions pour les Équipes

### Procédure de Mise à Jour (Obligatoire pour tous)

```powershell
# 1. Récupérer les dernières modifications
git pull origin develop

# 2. Arrêter tous les conteneurs
docker-compose -f docker/docker-compose.yml down

# 3. Supprimer le volume de la base auth (pour forcer la re-création)
docker volume rm docker_auth-db-data

# 4. Redémarrer tous les services
docker-compose -f docker/docker-compose.yml up --build -d

# 5. Attendre 20 secondes puis vérifier
```

### Vérification
Ouvrir dans le navigateur : `http://localhost:8001/api/auth/debug-auth`

Résultat attendu : `"admin_found": true`

### Identifiants de Connexion
- **Utilisateur** : `admin`
- **Mot de passe** : `Admin@123`
- **Header requis** : `X-Tenant-ID: public`

---

## 📁 Fichiers Modifiés

| Fichier | Modification |
|---------|--------------|
| `session.py` | Ajout de `create_all()`, désactivation de `search_path` |
| `docker-compose.yml` | Ajout de `env_file` pour tous les services |
| `.gitignore` | Suppression de `.env.*` pour permettre le commit des fichiers |
| `auth.py` | Ajout de l'endpoint `/debug-auth` (temporaire) |
| `enhanced_security.py` | Ajout de `/api/auth/debug-auth` aux endpoints publics |

---

## ⚠️ Notes Importantes

1. **L'endpoint `/debug-auth` est temporaire** - À supprimer avant la mise en production.

2. **Le fichier `.env.secret`** du service communication ne doit PAS contenir de vrais secrets dans le repo Git.

3. **Après chaque `git pull`**, si les services ne démarrent pas, supprimer les volumes Docker et redémarrer.

---

## 📞 Contact

Pour toute question sur cette résolution, contacter l'équipe Backend.
