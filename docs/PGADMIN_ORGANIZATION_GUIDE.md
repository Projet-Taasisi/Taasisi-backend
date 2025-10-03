# 🏗️ Guide d'Organisation pgAdmin - Projet École

## 🎯 **Objectif**
Organiser toutes les bases de données du projet École dans pgAdmin avec une structure claire, professionnelle et maintenable.

## 📋 **Architecture des Bases de Données du Projet**

### **Bases de Données Identifiées**
```
Projet École (Microservices)
├── 🔐 auth_db (Service d'authentification)
├── 🏫 school_db (Service école principal)
├── 💰 comptabilite_db (Service financier)
├── 📊 reporting_db (Service de rapports)
├── 📱 communication_db (Service communication)
├── 📅 schedule_db (Service horaires)
├── 🔍 evaluation_db (Service évaluations)
└── 🌐 gateway_db (Service passerelle)
```

## 🏗️ **ÉTAPE 1 : Création de la Structure de Groupes**

### **1.1 Créer le Groupe Principal**
1. **Ouvrir pgAdmin** (http://localhost:5050)
2. **Clic droit** sur "Servers" dans le panneau de gauche
3. **Sélectionner** "Create" → "Server Group..."
4. **Nom du groupe** : `📚 Projet École`
5. **Cliquer** "Save"

### **1.2 Créer les Sous-Groupes par Environnement**
Sous le groupe `📚 Projet École`, créer :

#### **A. Groupe Développement**
- **Nom** : `🔧 Développement`
- **Description** : "Bases de données de développement local"

#### **B. Groupe Test**
- **Nom** : `🧪 Test`
- **Description** : "Bases de données pour les tests d'intégration"

#### **C. Groupe Production** (pour plus tard)
- **Nom** : `🚀 Production`
- **Description** : "Bases de données de production"

## 🔗 **ÉTAPE 2 : Configuration des Connexions par Service**

### **2.1 Service d'Authentification**
**Dans le groupe `🔧 Développement` :**

1. **Clic droit** → "Create" → "Server..."
2. **Configuration** :
   ```
   Onglet General:
   ├── Name: 🔐 Auth Service (Dev)
   └── Server group: 🔧 Développement
   
   Onglet Connection:
   ├── Host name/address: localhost
   ├── Port: 5432
   ├── Maintenance database: auth_db
   ├── Username: postgres
   ├── Password: postgres
   └── Save password: ✓
   
   Onglet Advanced:
   ├── DB restriction: auth_db
   └── Comments: Base de données d'authentification et gestion des utilisateurs
   ```

### **2.2 Service École Principal**
1. **Clic droit** dans `🔧 Développement` → "Create" → "Server..."
2. **Configuration** :
   ```
   Onglet General:
   ├── Name: 🏫 School Service (Dev)
   └── Server group: 🔧 Développement
   
   Onglet Connection:
   ├── Host name/address: localhost
   ├── Port: 5432
   ├── Maintenance database: school_db
   ├── Username: postgres
   ├── Password: postgres
   └── Save password: ✓
   
   Onglet Advanced:
   ├── DB restriction: school_db
   └── Comments: Service principal - écoles, classes, élèves, présence, discipline
   ```

### **2.3 Service Comptabilité**
1. **Clic droit** dans `🔧 Développement` → "Create" → "Server..."
2. **Configuration** :
   ```
   Onglet General:
   ├── Name: 💰 Comptabilité Service (Dev)
   └── Server group: 🔧 Développement
   
   Onglet Connection:
   ├── Host name/address: localhost
   ├── Port: 5432
   ├── Maintenance database: comptabilite_db
   ├── Username: postgres
   ├── Password: postgres
   └── Save password: ✓
   
   Onglet Advanced:
   ├── DB restriction: comptabilite_db
   └── Comments: Gestion financière - frais, paiements, factures
   ```

## 🎨 **ÉTAPE 3 : Conventions de Nommage**

### **3.1 Format des Noms de Serveurs**
```
🔧 Développement:
├── 🔐 Auth Service (Dev)
├── 🏫 School Service (Dev)
├── 💰 Comptabilité Service (Dev)
├── 📊 Reporting Service (Dev)
├── 📱 Communication Service (Dev)
├── 📅 Schedule Service (Dev)
├── 🔍 Evaluation Service (Dev)
└── 🌐 Gateway Service (Dev)

🧪 Test:
├── 🔐 Auth Service (Test)
├── 🏫 School Service (Test)
└── ... (mêmes services avec suffix Test)

🚀 Production:
├── 🔐 Auth Service (Prod)
├── 🏫 School Service (Prod)
└── ... (mêmes services avec suffix Prod)
```

### **3.2 Codes Couleur par Type de Service**
- 🔐 **Authentification** : Bleu foncé
- 🏫 **École/Académique** : Vert
- 💰 **Financier** : Orange
- 📊 **Rapports** : Violet
- 📱 **Communication** : Bleu clair
- 📅 **Planification** : Jaune
- 🔍 **Évaluation** : Rouge
- 🌐 **Infrastructure** : Gris

## 📊 **ÉTAPE 4 : Organisation des Bases de Données**

### **4.1 Vérification des Bases Existantes**
```bash
# Lister toutes les bases de données PostgreSQL
docker exec docker-school-db-1 psql -U postgres -c "\l"
docker exec docker-auth-db-1 psql -U postgres -c "\l"
```

### **4.2 Structure Recommandée dans pgAdmin**
```
📚 Projet École
├── 🔧 Développement
│   ├── 🔐 Auth Service (Dev)
│   │   └── auth_db
│   │       ├── Schemas → public
│   │       │   ├── Tables (users, roles, sessions...)
│   │       │   ├── Types (ENUM pour rôles)
│   │       │   └── Functions (auth helpers)
│   │       └── Security → Login/Group Roles
│   │
│   ├── 🏫 School Service (Dev) ⭐ PRINCIPAL
│   │   └── school_db
│   │       ├── Schemas → public
│   │       │   ├── Tables
│   │       │   │   ├── 🏫 Gestion École (ecoles, annees_scolaires)
│   │       │   │   ├── 👥 Gestion Élèves (eleves, classe_eleve)
│   │       │   │   ├── 📚 Gestion Cours (cours_catalogue, cours_classe)
│   │       │   │   ├── 📅 Présence Quotidienne
│   │       │   │   │   ├── registres_presence (MODIFIÉ)
│   │       │   │   │   ├── presences
│   │       │   │   │   └── signalements_presence (NOUVEAU)
│   │       │   │   ├── 🚨 Discipline (incidents, sanctions)
│   │       │   │   └── 📊 Évaluations (notes, evaluations)
│   │       │   ├── Types (ENUM pour statuts, rôles)
│   │       │   └── Constraints (unique_registre_quotidien...)
│   │       └── Maintenance → alembic_version
│   │
│   └── 💰 Comptabilité Service (Dev)
│       └── comptabilite_db
│           └── ... (structure similaire)
│
├── 🧪 Test
│   └── (mêmes services avec données de test)
│
└── 🚀 Production
    └── (mêmes services en production)
```

## 🔧 **ÉTAPE 5 : Configuration Avancée**

### **5.1 Paramètres de Connexion Optimisés**

#### **Pour chaque service, utiliser :**
```
Onglet Connection:
├── Host: localhost (ou IP du serveur)
├── Port: 5432 (ou port spécifique)
├── Maintenance database: [nom_service]_db
├── Username: postgres
├── Password: postgres
├── Save password: ✓
└── Connection timeout: 10

Onglet Parameters:
├── Connect now: ✓
└── Role: (laisser vide)

Onglet Advanced:
├── DB restriction: [nom_service]_db
├── Host address: (auto)
└── Service: (laisser vide)

Onglet SSL:
└── SSL mode: Prefer (pour dev), Require (pour prod)
```

### **5.2 Configuration des Couleurs par Environnement**
```
🔧 Développement: Vert (#28a745)
🧪 Test: Orange (#ffc107)
🚀 Production: Rouge (#dc3545)
```

## 📋 **ÉTAPE 6 : Création des Favoris et Raccourcis**

### **6.1 Requêtes Favorites à Sauvegarder**

#### **A. Pour School Service**
```sql
-- 📊 État des migrations
SELECT version_num, 'Migration actuelle' as description FROM alembic_version;

-- 📅 Statistiques présence quotidienne
SELECT 
    COUNT(*) as "Registres Aujourd'hui",
    COUNT(CASE WHEN est_complet THEN 1 END) as "Registres Complets",
    COUNT(CASE WHEN est_verrouille THEN 1 END) as "Registres Verrouillés"
FROM registres_presence 
WHERE date = CURRENT_DATE;

-- 🚨 Signalements en attente
SELECT 
    COUNT(*) as "Signalements en Attente",
    COUNT(CASE WHEN est_traite THEN 1 END) as "Signalements Traités"
FROM signalements_presence;

-- 👥 Statistiques élèves
SELECT 
    COUNT(*) as "Total Élèves",
    COUNT(CASE WHEN est_actif THEN 1 END) as "Élèves Actifs"
FROM eleves;
```

#### **B. Pour Auth Service**
```sql
-- 🔐 Utilisateurs actifs
SELECT COUNT(*) as "Utilisateurs Totaux" FROM users;

-- 🏫 Liens école-utilisateur
SELECT COUNT(*) as "Liens Actifs" FROM user_school_links WHERE est_actif = true;
```

### **6.2 Création des Favoris dans pgAdmin**
1. **Ouvrir Query Tool** pour un service
2. **Écrire la requête** favorite
3. **Cliquer** sur l'icône "Save" (💾)
4. **Nommer** : "📊 Stats Présence Quotidienne"
5. **Sauvegarder** dans le dossier approprié

## 🎯 **ÉTAPE 7 : Workflow de Navigation Quotidien**

### **7.1 Routine de Vérification Matinale**
```
1. 📚 Projet École → 🔧 Développement → 🏫 School Service (Dev)
   ├── Vérifier alembic_version (migrations à jour ?)
   ├── Consulter registres_presence (registres du jour ?)
   └── Vérifier signalements_presence (signalements en attente ?)

2. 📚 Projet École → 🔧 Développement → 🔐 Auth Service (Dev)
   ├── Vérifier users (nouveaux utilisateurs ?)
   └── Consulter user_school_links (liens actifs ?)

3. 📚 Projet École → 🔧 Développement → 💰 Comptabilité Service (Dev)
   └── Vérifier paiements (transactions récentes ?)
```

### **7.2 Dashboard Personnalisé**
Créer des **onglets Query Tool** permanents avec :
- **Tab 1** : "📊 Dashboard École" (school_db)
- **Tab 2** : "🔐 Dashboard Auth" (auth_db)
- **Tab 3** : "💰 Dashboard Finance" (comptabilite_db)
- **Tab 4** : "🔧 Maintenance" (toutes DBs)

## 🚀 **ÉTAPE 8 : Configuration des Alertes et Monitoring**

### **8.1 Requêtes de Surveillance**
```sql
-- 🚨 Alertes Système de Présence
SELECT 
    'ALERTE' as type,
    'Signalements non traités depuis > 2h' as message,
    COUNT(*) as count
FROM signalements_presence 
WHERE est_traite = false 
    AND heure_signalement < NOW() - INTERVAL '2 hours'
HAVING COUNT(*) > 0;

-- 📊 Performance des Tables
SELECT 
    schemaname,
    tablename,
    n_tup_ins as "Insertions",
    n_tup_upd as "Mises à jour",
    n_tup_del as "Suppressions",
    last_vacuum,
    last_analyze
FROM pg_stat_user_tables 
WHERE tablename IN ('registres_presence', 'presences', 'signalements_presence')
ORDER BY n_tup_ins DESC;
```

### **8.2 Configuration des Notifications**
1. **Tools** → "Query Tool"
2. **Créer** une requête de monitoring
3. **File** → "Save As" → "Monitoring_Presence_Quotidienne.sql"
4. **Programmer** l'exécution via cron ou tâche planifiée

## 📱 **ÉTAPE 9 : Interface Mobile-Friendly**

### **9.1 Configuration pour Tablette/Mobile**
```
Paramètres pgAdmin:
├── File → Preferences → Browser
│   ├── Display → Show system objects: false
│   ├── Nodes → Expand child nodes: true
│   └── Query Tool → Auto-commit: true
└── View → Layout
    ├── Sidebar: Collapsible
    └── Query Tool: Maximized
```

### **9.2 Raccourcis Clavier Essentiels**
```
F5 : Actualiser l'arbre
Ctrl+Shift+Q : Nouveau Query Tool
Ctrl+Enter : Exécuter la requête
Ctrl+S : Sauvegarder la requête
Ctrl+O : Ouvrir une requête sauvée
```

## 🎯 **ÉTAPE 10 : Bonnes Pratiques de Maintenance**

### **10.1 Routine Hebdomadaire**
```
Lundi:
├── Vérifier la taille des bases de données
├── Analyser les statistiques de performance
└── Nettoyer les logs anciens

Mercredi:
├── Vérifier les contraintes et index
├── Analyser les requêtes lentes
└── Optimiser si nécessaire

Vendredi:
├── Backup des configurations pgAdmin
├── Vérifier les alertes de sécurité
└── Documenter les changements
```

### **10.2 Sauvegarde de la Configuration pgAdmin**
```bash
# Exporter la configuration des serveurs
# (Fichier de configuration pgAdmin)
cp ~/.pgadmin/sessions ~/.pgadmin/sessions.backup
cp ~/.pgadmin/pgadmin4.db ~/.pgadmin/pgadmin4.db.backup
```

## 🔍 **ÉTAPE 11 : Requêtes Spécialisées par Service**

### **11.1 School Service - Présence Quotidienne**
```sql
-- Vue d'ensemble quotidienne
CREATE OR REPLACE VIEW vue_presence_quotidienne AS
SELECT 
    r.date,
    r.classe_id,
    r.enseignant_responsable_id,
    r.est_complet,
    COUNT(p.id) as total_presences,
    COUNT(CASE WHEN p.statut = 'PRESENT' THEN 1 END) as presents,
    COUNT(CASE WHEN p.statut = 'ABSENT' THEN 1 END) as absents,
    COUNT(CASE WHEN p.statut = 'RETARD' THEN 1 END) as retards,
    COUNT(s.id) as signalements_en_attente
FROM registres_presence r
LEFT JOIN presences p ON r.id = p.registre_id
LEFT JOIN signalements_presence s ON r.id = s.registre_id AND s.est_traite = false
GROUP BY r.id, r.date, r.classe_id, r.enseignant_responsable_id, r.est_complet;
```

### **11.2 Auth Service - Sécurité**
```sql
-- Surveillance des connexions
SELECT 
    user_uuid,
    last_login,
    login_count,
    is_active
FROM users 
WHERE last_login > NOW() - INTERVAL '24 hours'
ORDER BY last_login DESC;
```

## 📚 **ÉTAPE 12 : Documentation et Formation**

### **12.1 Création d'un Guide Utilisateur**
```
Documentation à créer:
├── 📖 Guide Enseignant (consultation registres)
├── 👨‍💼 Guide Direction (traitement signalements)
├── 🔧 Guide Admin Technique (maintenance)
└── 📊 Guide Rapports (statistiques)
```

### **12.2 Formation par Rôle**
```
🏫 Directeur des Études:
├── Navigation dans school_db
├── Consultation des statistiques de présence
├── Génération de rapports personnalisés
└── Surveillance des signalements

🔧 Administrateur Technique:
├── Monitoring de toutes les bases
├── Gestion des migrations Alembic
├── Optimisation des performances
└── Sauvegarde et restauration
```

## 🎯 **ÉTAPE 13 : Validation et Tests**

### **13.1 Checklist de Validation**
```
✅ Tous les groupes de serveurs créés
✅ Toutes les connexions fonctionnelles
✅ Restrictions de base de données appliquées
✅ Commentaires descriptifs ajoutés
✅ Requêtes favorites sauvegardées
✅ Vues personnalisées créées
✅ Configuration de sécurité vérifiée
✅ Documentation utilisateur rédigée
```

### **13.2 Test de Connectivité**
```sql
-- Test sur chaque service
SELECT 
    'school_db' as service,
    COUNT(*) as tables_count,
    pg_size_pretty(pg_database_size('school_db')) as db_size
FROM pg_tables 
WHERE schemaname = 'public'

UNION ALL

SELECT 
    'auth_db' as service,
    COUNT(*) as tables_count,
    pg_size_pretty(pg_database_size('auth_db')) as db_size
FROM pg_tables 
WHERE schemaname = 'public';
```

## 🎉 **Résultat Final**

### **Structure pgAdmin Organisée**
```
📚 Projet École
├── 🔧 Développement
│   ├── 🔐 Auth Service (Dev) ← Authentification
│   ├── 🏫 School Service (Dev) ← Principal + Présence Quotidienne
│   ├── 💰 Comptabilité Service (Dev) ← Finances
│   ├── 📊 Reporting Service (Dev) ← Rapports
│   ├── 📱 Communication Service (Dev) ← Messages
│   ├── 📅 Schedule Service (Dev) ← Horaires
│   ├── 🔍 Evaluation Service (Dev) ← Évaluations
│   └── 🌐 Gateway Service (Dev) ← API Gateway
├── 🧪 Test (même structure)
└── 🚀 Production (même structure)
```

### **Avantages de cette Organisation**
- ✅ **Clarté visuelle** : Icônes et couleurs par service
- ✅ **Séparation environnements** : Dev/Test/Prod
- ✅ **Navigation rapide** : Groupes logiques
- ✅ **Maintenance facilitée** : Structure cohérente
- ✅ **Sécurité** : Restrictions par base
- ✅ **Collaboration** : Configuration partageable

---

## 🚀 **Prochaines Étapes**

1. **Appliquer** cette structure dans votre pgAdmin
2. **Tester** la navigation et les requêtes
3. **Former** l'équipe sur l'organisation
4. **Documenter** les procédures spécifiques
5. **Automatiser** les tâches de maintenance

Cette organisation vous permettra de gérer efficacement toutes les bases de données du projet École avec une approche professionnelle et scalable ! 🎯
