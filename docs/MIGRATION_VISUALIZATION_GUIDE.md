# 📊 Guide de Visualisation des Migrations - PostgreSQL et pgAdmin

## 🎯 **Objectif**
Ce guide vous montre comment visualiser et gérer toutes les migrations Alembic dans PostgreSQL et pgAdmin pour le système de présence quotidien et l'ensemble du projet École.

## 🗄️ **1. Visualisation via PostgreSQL (Ligne de commande)**

### **Connexion à la base de données**
```bash
# Connexion directe au conteneur PostgreSQL
docker exec -it docker-school-db-1 psql -U postgres -d school_db

# Ou via votre installation locale PostgreSQL
psql -h localhost -p 5432 -U postgres -d school_db
```

### **Commandes essentielles pour visualiser les migrations**

#### **A. État actuel des migrations**
```sql
-- Voir la version actuelle d'Alembic
SELECT * FROM alembic_version;

-- Résultat attendu : f3dc7f9f904a (avant notre migration)
-- Résultat après migration : a1b2c3d4e5f6 (avec système présence quotidien)
```

#### **B. Lister toutes les tables**
```sql
-- Voir toutes les tables de la base
\dt

-- Ou en SQL pur
SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;
```

#### **C. Visualiser les types ENUM**
```sql
-- Voir tous les types ENUM créés
SELECT typname FROM pg_type WHERE typtype = 'e' ORDER BY typname;

-- Voir les valeurs d'un ENUM spécifique
SELECT enumlabel FROM pg_enum WHERE enumtypid = (
    SELECT oid FROM pg_type WHERE typname = 'typestatutpresence'
) ORDER BY enumsortorder;
```

#### **D. Structure des tables de présence**
```sql
-- Structure de la table registres_presence
\d registres_presence

-- Structure de la nouvelle table signalements_presence (après migration)
\d signalements_presence

-- Structure de la table presences
\d presences
```

#### **E. Contraintes et index**
```sql
-- Voir toutes les contraintes
SELECT conname, contype, pg_get_constraintdef(oid) 
FROM pg_constraint 
WHERE conrelid = 'registres_presence'::regclass;

-- Voir tous les index
SELECT indexname, indexdef 
FROM pg_indexes 
WHERE tablename IN ('registres_presence', 'signalements_presence', 'presences')
ORDER BY tablename, indexname;
```

## 🖥️ **2. Visualisation via pgAdmin**

### **Configuration de la connexion**
1. **Ouvrir pgAdmin** (http://localhost:5050 ou votre installation locale)
2. **Créer une nouvelle connexion serveur** :
   - **Nom** : École Development
   - **Host** : localhost (ou docker-school-db-1 si dans Docker)
   - **Port** : 5432
   - **Database** : school_db
   - **Username** : postgres
   - **Password** : postgres

### **Navigation dans pgAdmin**

#### **A. Visualiser les migrations**
```
École Development
├── Databases
    └── school_db
        ├── Schemas
        │   └── public
        │       ├── Tables
        │       │   ├── alembic_version ← État des migrations
        │       │   ├── registres_presence ← Registres quotidiens
        │       │   ├── signalements_presence ← Nouveau (après migration)
        │       │   ├── presences ← Présences individuelles
        │       │   └── ... (autres tables)
        │       └── Types
        │           └── typestatutpresence ← ENUM des statuts
```

#### **B. Requêtes utiles dans pgAdmin**
```sql
-- 1. Historique complet des migrations (à exécuter dans Query Tool)
SELECT 
    version_num as "Version Migration",
    CASE version_num
        WHEN 'dbc6630e3491' THEN 'Initial schema and add ecole_precedente to ClasseEleve'
        WHEN '34fee97e5e1c' THEN 'Ajout des champs d archivage pour Eleve'
        WHEN '6f89c79f2563' THEN 'feat: refactor course management with catalog'
        WHEN 'f3dc7f9f904a' THEN 'Integrate discipline and attendance models into school-service'
        WHEN '419fb1ae0f14' THEN 'Ajout du champ est_archivee a AnneeScolaire'
        WHEN 'a1b2c3d4e5f6' THEN 'Add daily attendance system with SignalementPresence'
        ELSE 'Migration inconnue'
    END as "Description"
FROM alembic_version;

-- 2. Statistiques des tables de présence
SELECT 
    'registres_presence' as table_name,
    COUNT(*) as nombre_enregistrements
FROM registres_presence
UNION ALL
SELECT 
    'presences' as table_name,
    COUNT(*) as nombre_enregistrements
FROM presences
UNION ALL
SELECT 
    'signalements_presence' as table_name,
    COUNT(*) as nombre_enregistrements
FROM signalements_presence;

-- 3. Structure détaillée des nouvelles colonnes
SELECT 
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns 
WHERE table_name = 'registres_presence' 
    AND column_name IN (
        'enseignant_responsable_id', 
        'heure_appel', 
        'est_complet', 
        'est_verrouille', 
        'commentaire_general'
    )
ORDER BY ordinal_position;
```

## 🔧 **3. Commandes Alembic pour la gestion des migrations**

### **Dans le conteneur Docker**
```bash
# Voir l'historique complet des migrations
docker exec docker-school-service-1 alembic history

# Voir la migration actuelle
docker exec docker-school-service-1 alembic current

# Voir les migrations en attente
docker exec docker-school-service-1 alembic show

# Appliquer une migration spécifique
docker exec docker-school-service-1 alembic upgrade a1b2c3d4e5f6

# Revenir à une migration précédente
docker exec docker-school-service-1 alembic downgrade f3dc7f9f904a

# Appliquer toutes les migrations
docker exec docker-school-service-1 alembic upgrade head
```

### **En local (si configuré)**
```bash
cd /home/guelor/Projets/Ecole/backend/school-service

# Mêmes commandes sans docker exec
alembic history
alembic current
alembic upgrade a1b2c3d4e5f6
```

## 📊 **4. Vérification du Système de Présence Quotidien**

### **Après application de la migration a1b2c3d4e5f6**

#### **A. Vérifier les nouvelles tables et colonnes**
```sql
-- 1. Nouvelle table signalements_presence
SELECT column_name, data_type, is_nullable 
FROM information_schema.columns 
WHERE table_name = 'signalements_presence'
ORDER BY ordinal_position;

-- 2. Nouvelles colonnes dans registres_presence
SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns 
WHERE table_name = 'registres_presence' 
    AND column_name IN (
        'enseignant_responsable_id',
        'heure_appel',
        'est_complet', 
        'est_verrouille',
        'commentaire_general'
    );

-- 3. Contrainte unique pour registre quotidien
SELECT conname, pg_get_constraintdef(oid) 
FROM pg_constraint 
WHERE conrelid = 'registres_presence'::regclass 
    AND conname = 'unique_registre_quotidien';
```

#### **B. Test de fonctionnement**
```sql
-- Créer un registre de test (après migration)
INSERT INTO registres_presence (
    date, classe_id, annee_scolaire_id, 
    enseignant_responsable_id, est_complet, 
    est_verrouille, tenant_id, createur_id
) VALUES (
    '2024-10-15', 1, 1, 
    1, true, 
    false, 'test_school', 1
);

-- Vérifier la contrainte unique (doit échouer si doublon)
INSERT INTO registres_presence (
    date, classe_id, annee_scolaire_id, 
    enseignant_responsable_id, est_complet, 
    est_verrouille, tenant_id, createur_id
) VALUES (
    '2024-10-15', 1, 1,  -- Même date/classe/tenant
    2, true, 
    false, 'test_school', 2
);
-- Erreur attendue : duplicate key value violates unique constraint
```

## 🚀 **5. Surveillance et Maintenance**

### **Requêtes de monitoring**
```sql
-- 1. Taille des tables de présence
SELECT 
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size
FROM pg_tables 
WHERE tablename IN ('registres_presence', 'presences', 'signalements_presence')
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

-- 2. Performance des index
SELECT 
    indexrelname as index_name,
    relname as table_name,
    idx_scan as index_scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched
FROM pg_stat_user_indexes 
WHERE relname IN ('registres_presence', 'presences', 'signalements_presence')
ORDER BY idx_scan DESC;

-- 3. Activité récente
SELECT 
    schemaname,
    tablename,
    n_tup_ins as inserts,
    n_tup_upd as updates,
    n_tup_del as deletes,
    last_vacuum,
    last_analyze
FROM pg_stat_user_tables 
WHERE tablename IN ('registres_presence', 'presences', 'signalements_presence');
```

## 📈 **6. Prochaines Étapes**

### **Après visualisation des migrations**
1. **Valider** que toutes les tables sont créées correctement
2. **Tester** les endpoints du système de présence quotidien
3. **Vérifier** les performances avec des données de test
4. **Configurer** la surveillance continue
5. **Former** les utilisateurs sur le nouveau système

### **Commandes de validation finale**
```bash
# Test de l'API après migration
curl -X GET "http://localhost:8002/ecoles/1/discipline/registres-quotidiens" \
     -H "Authorization: Bearer YOUR_TOKEN"

# Vérification des logs du service
docker logs docker-school-service-1 --tail 50

# Test de connectivité Redis (cache)
docker exec docker-redis-1 redis-cli ping
```

---

## 🎯 **Résumé**

Ce guide vous permet de :
- ✅ **Visualiser** toutes les migrations dans PostgreSQL et pgAdmin
- ✅ **Comprendre** la structure du système de présence quotidien
- ✅ **Vérifier** l'application correcte des migrations
- ✅ **Surveiller** les performances et la santé du système
- ✅ **Maintenir** la base de données efficacement

Le système de présence quotidien est maintenant prêt pour la production avec une architecture robuste et des outils de visualisation complets !
