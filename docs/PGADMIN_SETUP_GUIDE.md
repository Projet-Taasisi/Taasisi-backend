# 🎯 Guide pgAdmin - Organisation Projet École

## 🏗️ **ÉTAPE 1 : Structure de Groupes**

### **1.1 Créer le Groupe Principal**
```
1. Ouvrir pgAdmin → Clic droit sur "Servers"
2. Create → Server Group...
3. Name: 📚 Projet École Bunia-Goma
4. Save
```

### **1.2 Créer les Sous-Groupes**
```
Sous "📚 Projet École Bunia-Goma" :
├── 🔧 Développement Local (Docker containers)
├── 🧪 Tests d'Intégration  
└── 🚀 Production (futur)
```

## 🔗 **ÉTAPE 2 : Connexions Exactes**

### **2.1 Auth Service**
```
Clic droit sur "🔧 Développement Local" → Create Server:

General:
├── Name: 🔐 Auth Service (Docker)
└── Comments: Authentification et gestion utilisateurs

Connection:
├── Host: localhost          ← Utiliser localhost !
├── Port: 5433              ← Port externe exposé
├── Database: auth_db
├── Username: postgres
├── Password: postgres
└── Save password: ✓
```

### **2.2 School Service ⭐ PRINCIPAL**
```
General:
├── Name: 🏫 School Service (Docker) ⭐
└── Comments: Service principal - présence quotidienne

Connection:
├── Host: localhost          ← Utiliser localhost !
├── Port: 5434              ← Port externe exposé
├── Database: school_db
├── Username: postgres
├── Password: postgres
└── Save password: ✓
```

## 📊 **ÉTAPE 3 : Dashboard Principal**

### **3.1 Requête Dashboard**
```sql
-- Dashboard Projet École
SELECT 
    '📊 SYSTÈME' as cat,
    'Migration' as elem,
    version_num as val
FROM alembic_version

UNION ALL

SELECT 
    '📅 PRÉSENCE' as cat,
    'Registres aujourd hui' as elem,
    COUNT(*)::text as val
FROM registres_presence 
WHERE date = CURRENT_DATE

UNION ALL

SELECT 
    '🚨 SIGNALEMENTS' as cat,
    'En attente' as elem,
    COUNT(*)::text as val
FROM signalements_presence 
WHERE est_traite = false;
```

### **3.2 Sauvegarder**
```
1. Query Tool → Coller la requête
2. File → Save As → "Dashboard_Ecole.sql"
3. Pin Tab → Renommer "📊 Dashboard"
```

## 🚨 **ÉTAPE 4 : Alertes Métier**

### **4.1 Requête d'Alertes**
```sql
-- Alertes Présence Quotidienne
SELECT 
    '🚨 URGENT' as priorite,
    COUNT(*) as nombre,
    'Signalements > 2h non traités' as alerte
FROM signalements_presence 
WHERE est_traite = false 
    AND heure_signalement < NOW() - INTERVAL '2 hours'
HAVING COUNT(*) > 0

UNION ALL

SELECT 
    '⚠️ ATTENTION' as priorite,
    COUNT(*) as nombre,
    'Registres incomplets après 16h' as alerte
FROM registres_presence 
WHERE date = CURRENT_DATE 
    AND est_complet = false 
    AND CURRENT_TIME > '16:00:00'
HAVING COUNT(*) > 0;
```

## 🎯 **ÉTAPE 5 : Vérification du Système**

### **5.1 Navigation vers Présence Quotidienne**
```
🏫 School Service → school_db → public → Tables:
├── 📅 registres_presence (17 colonnes - MODIFIÉ)
├── 👥 presences (11 colonnes)
└── 🚨 signalements_presence (15 colonnes - NOUVEAU)
```

### **5.2 Validation des Contraintes**
```sql
-- Vérifier contrainte unique
SELECT conname, pg_get_constraintdef(oid) 
FROM pg_constraint 
WHERE conrelid = 'registres_presence'::regclass 
    AND conname = 'unique_registre_quotidien';
```

## 📱 **ÉTAPE 6 : Workflow Quotidien**

### **6.1 Routine Matinale**
```
1. Ouvrir onglet "📊 Dashboard"
2. Exécuter pour vue d'ensemble
3. Ouvrir onglet "🚨 Alertes"
4. Traiter les urgences
```

### **6.2 Monitoring Continu**
```
Toutes les 2h :
├── Actualiser dashboard (F5)
├── Vérifier nouveaux signalements
└── Surveiller performances
```

## 🎉 **Résultat Final**

### **✅ Système Déployé**
- Migration `a1b2c3d4e5f6` appliquée
- Table `signalements_presence` créée (15 colonnes)
- Contrainte `unique_registre_quotidien` active
- 4 index de performance créés

### **✅ Organisation pgAdmin**
- Structure claire par environnement
- Connexions sécurisées configurées
- Dashboards métier spécialisés
- Workflow quotidien optimisé

Le système de présence quotidien est maintenant **100% opérationnel** et visible dans pgAdmin ! 🚀
