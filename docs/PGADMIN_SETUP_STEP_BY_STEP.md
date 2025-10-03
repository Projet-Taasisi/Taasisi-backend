# 🎯 Guide Étape par Étape - Organisation pgAdmin Projet École

## 🏗️ **ÉTAPE 1 : Création de la Structure de Groupes**

### **1.1 Ouvrir pgAdmin et Créer le Groupe Principal**
```
1. 🌐 Ouvrir pgAdmin dans votre navigateur
   URL: http://localhost:5050 (ou votre installation locale)

2. 📁 Dans le panneau de gauche, CLIC DROIT sur "Servers"

3. 📂 Sélectionner "Create" → "Server Group..."

4. 📝 Remplir le formulaire :
   ├── Name: 📚 Projet École
   ├── Comments: Plateforme d'implication parentale - Écoles Bunia/Goma
   └── Cliquer "Save"
```

### **1.2 Créer les Sous-Groupes par Environnement**
```
Sous le groupe "📚 Projet École", créer 3 sous-groupes :

A. 🔧 DÉVELOPPEMENT
   ├── Clic droit sur "📚 Projet École"
   ├── Create → Server Group...
   ├── Name: 🔧 Développement
   ├── Comments: Bases de données de développement local (Docker)
   └── Save

B. 🧪 TEST
   ├── Clic droit sur "📚 Projet École"
   ├── Create → Server Group...
   ├── Name: 🧪 Test
   ├── Comments: Bases de données pour tests d'intégration
   └── Save

C. 🚀 PRODUCTION (pour plus tard)
   ├── Clic droit sur "📚 Projet École"
   ├── Create → Server Group...
   ├── Name: 🚀 Production
   ├── Comments: Bases de données de production
   └── Save
```

## 🔗 **ÉTAPE 2 : Configuration des Connexions par Service**

### **2.1 Service d'Authentification (auth_db)**
```
1. 📍 Clic droit sur "🔧 Développement"
2. 🔗 Sélectionner "Create" → "Server..."
3. 📝 Configuration dans l'onglet "General" :
   ├── Name: 🔐 Auth Service (Dev)
   ├── Server group: 🔧 Développement
   └── Comments: Service d'authentification et gestion des utilisateurs

4. 🔌 Configuration dans l'onglet "Connection" :
   ├── Host name/address: localhost
   ├── Port: 5433 (port du conteneur auth-db)
   ├── Maintenance database: auth_db
   ├── Username: postgres
   ├── Password: postgres
   ├── Save password: ✓ (cocher)
   └── Connect now: ✓ (cocher)

5. ⚙️ Configuration dans l'onglet "Advanced" :
   ├── DB restriction: auth_db
   └── Comments: Base de données d'authentification - users, roles, sessions

6. 💾 Cliquer "Save"
```

### **2.2 Service École Principal (school_db)**
```
1. 📍 Clic droit sur "🔧 Développement"
2. 🔗 Sélectionner "Create" → "Server..."
3. 📝 Configuration dans l'onglet "General" :
   ├── Name: 🏫 School Service (Dev) ⭐ PRINCIPAL
   ├── Server group: 🔧 Développement
   └── Comments: Service principal - écoles, présence quotidienne, discipline

4. 🔌 Configuration dans l'onglet "Connection" :
   ├── Host name/address: localhost
   ├── Port: 5432 (port du conteneur school-db)
   ├── Maintenance database: school_db
   ├── Username: postgres
   ├── Password: postgres
   ├── Save password: ✓ (cocher)
   └── Connect now: ✓ (cocher)

5. ⚙️ Configuration dans l'onglet "Advanced" :
   ├── DB restriction: school_db
   └── Comments: Service principal - présence quotidienne, discipline, élèves

6. 💾 Cliquer "Save"
```

### **2.3 Services Futurs (Préparation)**
```
Pour chaque futur microservice, répéter le processus :

💰 Comptabilité Service (Dev)
├── Host: localhost
├── Port: 5434 (exemple)
├── Database: comptabilite_db
└── Comments: Gestion financière - frais, paiements, factures

📊 Reporting Service (Dev)
├── Host: localhost
├── Port: 5435 (exemple)
├── Database: reporting_db
└── Comments: Rapports et statistiques consolidés

📱 Communication Service (Dev)
├── Host: localhost
├── Port: 5436 (exemple)
├── Database: communication_db
└── Comments: Notifications, messages, communications parents
```

## 📊 **ÉTAPE 3 : Vérification et Navigation**

### **3.1 Structure Finale dans pgAdmin**
```
📚 Projet École
├── 🔧 Développement
│   ├── 🔐 Auth Service (Dev)
│   │   └── 🗄️ auth_db
│   │       ├── Schemas → public
│   │       │   ├── Tables (users, user_school_links, roles...)
│   │       │   ├── Types (RoleEnum...)
│   │       │   └── Functions
│   │       └── Security
│   │
│   └── 🏫 School Service (Dev) ⭐ PRINCIPAL
│       └── 🗄️ school_db
│           ├── Schemas → public
│           │   ├── Tables (28 tables identifiées)
│           │   │   ├── 🏫 École (ecoles, annees_scolaires)
│           │   │   ├── 👥 Élèves (eleves, classe_eleve)
│           │   │   ├── 📚 Cours (cours_catalogue, cours_classe)
│           │   │   ├── 📅 Présence Quotidienne ⭐ NOUVEAU
│           │   │   │   ├── registres_presence (17 colonnes)
│           │   │   │   ├── presences (11 colonnes)
│           │   │   │   └── signalements_presence (15 colonnes)
│           │   │   ├── 🚨 Discipline (incidents, sanctions)
│           │   │   └── 📊 Évaluations (notes, evaluations)
│           │   ├── Types (13 ENUM types)
│           │   └── Constraints (unique_registre_quotidien...)
│           └── Maintenance → alembic_version (a1b2c3d4e5f6)
│
├── 🧪 Test
│   └── (même structure avec données de test)
│
└── 🚀 Production
    └── (même structure en production)
```

### **3.2 Test de Navigation**
```
1. 🔍 Développer "📚 Projet École"
2. 🔍 Développer "🔧 Développement"
3. 🔍 Cliquer sur "🏫 School Service (Dev)"
4. 🔍 Développer "school_db" → "Schemas" → "public" → "Tables"
5. ✅ Vérifier la présence de "signalements_presence" (nouvelle table)
6. 🔍 Cliquer sur "signalements_presence" → "Properties" → "Columns"
7. ✅ Vérifier les 15 colonnes du système de signalement
```

## 🔍 **ÉTAPE 4 : Requêtes de Validation du Système**

### **4.1 Ouvrir Query Tool sur School Service**
```
1. 🔍 Clic droit sur "🏫 School Service (Dev)"
2. 🔧 Sélectionner "Query Tool"
3. 📝 Coller et exécuter cette requête de validation :
```

### **4.2 Requête de Validation Complète**
```sql
-- 🎯 VALIDATION COMPLÈTE DU SYSTÈME DE PRÉSENCE QUOTIDIEN
-- =====================================================

-- 1. État des migrations
SELECT 
    '📊 MIGRATION' as "Catégorie",
    version_num as "Version",
    'Add daily attendance system with SignalementPresence' as "Description",
    '✅ APPLIQUÉE' as "Statut"
FROM alembic_version;

-- 2. Tables du système de présence
SELECT 
    '🗄️ TABLES' as "Catégorie",
    tablename as "Table",
    CASE tablename
        WHEN 'registres_presence' THEN '📅 Registres quotidiens (MODIFIÉ)'
        WHEN 'presences' THEN '👥 Présences individuelles'
        WHEN 'signalements_presence' THEN '🚨 Signalements collaboratifs (NOUVEAU)'
    END as "Description",
    (SELECT COUNT(*) FROM information_schema.columns 
     WHERE table_name = tablename) as "Colonnes",
    pg_size_pretty(pg_total_relation_size('public.'||tablename)) as "Taille"
FROM pg_tables 
WHERE tablename IN ('registres_presence', 'presences', 'signalements_presence')
ORDER BY tablename;

-- 3. Contraintes uniques
SELECT 
    '🔒 CONTRAINTES' as "Catégorie",
    conname as "Nom",
    'Garantit UN registre par classe/jour' as "Description"
FROM pg_constraint 
WHERE conrelid = 'registres_presence'::regclass
    AND conname = 'unique_registre_quotidien';

-- 4. Index de performance
SELECT 
    '⚡ INDEX' as "Catégorie",
    indexname as "Nom",
    'Optimisation ' || 
    CASE 
        WHEN indexname LIKE '%registre_id%' THEN 'par registre'
        WHEN indexname LIKE '%eleve_id%' THEN 'par élève'
        WHEN indexname LIKE '%tenant_id%' THEN 'multi-tenant'
        WHEN indexname LIKE '%est_traite%' THEN 'par statut'
        ELSE 'générale'
    END as "Description"
FROM pg_indexes 
WHERE tablename = 'signalements_presence'
    AND indexname != 'signalements_presence_pkey'
ORDER BY indexname;
```

## 🎯 **ÉTAPE 5 : Configuration des Favoris et Dashboard**

### **5.1 Sauvegarder les Requêtes Favorites**
```
Dans Query Tool de School Service :

1. 📝 Coller la requête de validation ci-dessus
2. 💾 Cliquer sur "File" → "Save As"
3. 📁 Nom: "Dashboard_Presence_Quotidienne.sql"
4. 📂 Dossier: Créer "Queries/School_Service/"
5. 💾 Sauvegarder

Répéter pour d'autres requêtes utiles :
├── "Stats_Quotidiennes.sql"
├── "Signalements_En_Attente.sql"
├── "Performance_Tables.sql"
└── "Migration_Status.sql"
```

### **5.2 Créer des Onglets Permanents**
```
1. 🔧 Ouvrir Query Tool sur "🏫 School Service (Dev)"
2. 📌 Clic droit sur l'onglet → "Pin Tab"
3. 🏷️ Renommer l'onglet : "📊 Dashboard École"

4. 🔧 Ouvrir Query Tool sur "🔐 Auth Service (Dev)"
5. 📌 Clic droit sur l'onglet → "Pin Tab"
6. 🏷️ Renommer l'onglet : "🔐 Dashboard Auth"
```

## 🎨 **ÉTAPE 6 : Personnalisation Visuelle**

### **6.1 Configuration des Couleurs par Environnement**
```
Pour chaque serveur :

1. 🔧 Clic droit sur le serveur (ex: "🏫 School Service (Dev)")
2. ⚙️ Sélectionner "Properties"
3. 🎨 Onglet "General" → "Background color"
4. 🎨 Choisir la couleur :
   ├── 🔧 Développement: Vert (#28a745)
   ├── 🧪 Test: Orange (#ffc107)
   └── 🚀 Production: Rouge (#dc3545)
5. 💾 Sauvegarder
```

### **6.2 Ajout d'Icônes et Descriptions**
```
Pour chaque base de données :

1. 🔍 Développer le serveur → Databases
2. 🔧 Clic droit sur la base (ex: "school_db")
3. ⚙️ Properties → General
4. 📝 Comments: Description détaillée
   ├── school_db: "Base principale - présence quotidienne, discipline, élèves"
   ├── auth_db: "Authentification - utilisateurs, rôles, sessions"
   └── comptabilite_db: "Finances - frais, paiements, factures"
```

## 📊 **ÉTAPE 7 : Vérification du Système de Présence Quotidien**

### **7.1 Navigation vers les Tables de Présence**
```
1. 🔍 Développer "🏫 School Service (Dev)"
2. 🔍 Développer "school_db"
3. 🔍 Développer "Schemas" → "public"
4. 🔍 Développer "Tables"
5. 🔍 Localiser les tables de présence :
   ├── 📅 registres_presence (MODIFIÉ avec nouvelles colonnes)
   ├── 👥 presences (présences individuelles)
   └── 🚨 signalements_presence (NOUVEAU - signalements collaboratifs)
```

### **7.2 Vérification de la Structure**
```
Pour chaque table de présence :

A. 📅 registres_presence
   ├── Clic droit → "View/Edit Data" → "All Rows"
   ├── Vérifier les nouvelles colonnes :
   │   ├── enseignant_responsable_id
   │   ├── heure_appel
   │   ├── est_complet
   │   ├── est_verrouille
   │   └── commentaire_general
   └── Properties → Constraints → unique_registre_quotidien ✅

B. 🚨 signalements_presence (NOUVELLE TABLE)
   ├── Clic droit → "Properties" → "Columns"
   ├── Vérifier les 15 colonnes :
   │   ├── registre_id (lien vers registre)
   │   ├── eleve_id (élève concerné)
   │   ├── enseignant_signalant_id (qui signale)
   │   ├── ancien_statut / nouveau_statut
   │   ├── motif (explication)
   │   ├── est_traite (workflow)
   │   └── decision (validation direction)
   └── Properties → Indexes → 4 index de performance ✅
```

## 🎯 **ÉTAPE 8 : Création du Dashboard de Monitoring**

### **8.1 Requête Dashboard Principal**
```sql
-- 🎯 DASHBOARD PROJET ÉCOLE - VUE D'ENSEMBLE
-- =========================================

-- Informations générales
SELECT 
    '📊 SYSTÈME' as "Catégorie",
    'Migration actuelle' as "Élément",
    version_num as "Valeur",
    'Système de présence quotidien déployé' as "Description"
FROM alembic_version

UNION ALL

-- Statistiques des tables principales
SELECT 
    '📋 DONNÉES' as "Catégorie",
    'Écoles enregistrées' as "Élément",
    COUNT(*)::text as "Valeur",
    'Nombre total d écoles dans le système' as "Description"
FROM ecoles

UNION ALL

SELECT 
    '📋 DONNÉES' as "Catégorie",
    'Élèves actifs' as "Élément",
    COUNT(*)::text as "Valeur",
    'Élèves actuellement inscrits' as "Description"
FROM eleves 
WHERE est_actif = true

UNION ALL

-- Statistiques présence quotidienne
SELECT 
    '📅 PRÉSENCE' as "Catégorie",
    'Registres aujourd hui' as "Élément",
    COUNT(*)::text as "Valeur",
    'Registres de présence créés aujourd hui' as "Description"
FROM registres_presence 
WHERE date = CURRENT_DATE

UNION ALL

SELECT 
    '🚨 SIGNALEMENTS' as "Catégorie",
    'En attente de traitement' as "Élément",
    COUNT(*)::text as "Valeur",
    'Signalements non traités par la direction' as "Description"
FROM signalements_presence 
WHERE est_traite = false

ORDER BY "Catégorie", "Élément";
```

### **8.2 Sauvegarde du Dashboard**
```
1. 📝 Coller la requête dashboard dans Query Tool
2. 💾 File → Save As → "Dashboard_Projet_Ecole.sql"
3. 📁 Créer dossier "Dashboards/"
4. 📌 Épingler l'onglet pour accès rapide
```

## 🔧 **ÉTAPE 9 : Configuration des Alertes**

### **9.1 Requêtes d'Alerte**
```sql
-- 🚨 ALERTES SYSTÈME DE PRÉSENCE QUOTIDIEN
-- =======================================

-- Signalements urgents (non traités > 2h)
SELECT 
    '🚨 URGENT' as "Priorité",
    COUNT(*) as "Nombre",
    'Signalements non traités depuis plus de 2h' as "Description"
FROM signalements_presence 
WHERE est_traite = false 
    AND heure_signalement < NOW() - INTERVAL '2 hours'
HAVING COUNT(*) > 0

UNION ALL

-- Registres incomplets en fin de journée
SELECT 
    '⚠️ ATTENTION' as "Priorité",
    COUNT(*) as "Nombre",
    'Registres non complétés après 16h' as "Description"
FROM registres_presence 
WHERE date = CURRENT_DATE 
    AND est_complet = false 
    AND CURRENT_TIME > '16:00:00'
HAVING COUNT(*) > 0

UNION ALL

-- Classes sans registre aujourd'hui
SELECT 
    '📋 INFO' as "Priorité",
    COUNT(DISTINCT c.id) - COUNT(DISTINCT r.classe_id) as "Nombre",
    'Classes sans registre de présence aujourd hui' as "Description"
FROM classes c
LEFT JOIN registres_presence r ON c.id = r.classe_id AND r.date = CURRENT_DATE
WHERE c.est_active = true
HAVING COUNT(DISTINCT c.id) - COUNT(DISTINCT r.classe_id) > 0;
```

### **9.2 Configuration des Notifications**
```
1. 💾 Sauvegarder comme "Alertes_Presence_Quotidienne.sql"
2. ⏰ Programmer l'exécution :
   ├── Matin (8h): Vérifier les registres manquants
   ├── Midi (12h): Vérifier les signalements
   └── Soir (17h): Vérifier les registres incomplets
```

## 🎯 **ÉTAPE 10 : Workflow Quotidien Recommandé**

### **10.1 Routine Matinale (8h00)**
```
1. 🔍 Ouvrir pgAdmin
2. 📊 Aller à "Dashboard_Projet_Ecole.sql"
3. ▶️ Exécuter pour vue d'ensemble
4. 🚨 Exécuter "Alertes_Presence_Quotidienne.sql"
5. 📋 Noter les actions nécessaires
```

### **10.2 Monitoring Continu**
```
Toutes les 2 heures :
├── 🔄 Actualiser les statistiques
├── 🚨 Vérifier les nouveaux signalements
├── 📊 Surveiller les performances
└── 🔧 Résoudre les problèmes identifiés
```

### **10.3 Routine de Fin de Journée (17h00)**
```
1. 📊 Exécuter le dashboard final
2. 📋 Vérifier que tous les registres sont complets
3. 🚨 Traiter les derniers signalements
4. 💾 Sauvegarder un rapport quotidien
5. 🔄 Préparer pour le lendemain
```

## 📱 **ÉTAPE 11 : Optimisation pour Usage Mobile/Tablette**

### **11.1 Configuration Responsive**
```
Paramètres pgAdmin :
├── File → Preferences
├── Browser → Display
│   ├── Show system objects: false
│   ├── Show template databases: false
│   └── Expand child nodes: true
├── Query Tool
│   ├── Auto-commit: true
│   ├── Auto-rollback: true
│   └── Font size: 14px (pour mobile)
└── Dashboards
    ├── Auto-refresh: 30 secondes
    └── Compact view: true
```

### **11.2 Raccourcis Essentiels**
```
Navigation rapide :
├── F5: Actualiser l'arbre
├── Ctrl+Shift+Q: Nouveau Query Tool
├── Ctrl+Enter: Exécuter la requête
├── Ctrl+S: Sauvegarder
├── Ctrl+O: Ouvrir une requête
└── Ctrl+T: Nouvel onglet
```

## 🎉 **RÉSULTAT FINAL**

Avec cette organisation, vous aurez :

### **✅ Structure Professionnelle**
- **Groupes logiques** par environnement
- **Nommage cohérent** avec icônes
- **Navigation intuitive** par service
- **Séparation claire** Dev/Test/Prod

### **✅ Monitoring Efficace**
- **Dashboard centralisé** pour vue d'ensemble
- **Alertes automatiques** pour problèmes urgents
- **Requêtes favorites** pour tâches récurrentes
- **Workflow quotidien** optimisé

### **✅ Système de Présence Quotidien Intégré**
- **Visualisation complète** des 3 tables
- **Monitoring des signalements** en temps réel
- **Validation des contraintes** métier
- **Performance optimisée** avec index

Cette organisation vous permettra de gérer efficacement toutes les bases de données du projet École avec une approche professionnelle et scalable ! 🚀

---

## 🚀 **Prochaines Actions Recommandées**

1. **Appliquer** cette structure dans votre pgAdmin
2. **Tester** la navigation et les requêtes
3. **Former** l'équipe sur l'organisation
4. **Automatiser** les tâches de monitoring
5. **Documenter** les procédures spécifiques à votre école
