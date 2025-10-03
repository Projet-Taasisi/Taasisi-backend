# 🌿 Guide Complet du Workflow Git - Projet École

Ce guide vous explique **étape par étape** comment utiliser Git et GitHub pour le projet École, depuis la création des branches jusqu'aux déploiements en production.

## 🎯 Vue d'ensemble de la stratégie Git

### Structure des branches
```
main (production) ←─── hotfix/correction-critique
  ↑
develop (intégration) ←─── feature/nouvelle-fonctionnalite
  ↑                        feature/amelioration-ui
  ↑                        feature/securite-auth
```

## 📋 Étape 1 : Configuration initiale

### 1.1 Cloner le projet (si pas encore fait)
```bash
# Cloner le dépôt
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi

# Vérifier les branches existantes
git branch -a
```

### 1.2 Configurer Git avec vos informations
```bash
# Configurer votre nom et email
git config user.name "Votre Nom"
git config user.email "votre.email@example.com"

# Vérifier la configuration
git config --list
```

## 🌿 Étape 2 : Comprendre les branches principales

### 2.1 Branch `main` (Production)
- **Rôle** : Code en production, stable et testé
- **Protection** : Très stricte (2 reviewers obligatoires)
- **Déploiement** : Automatique vers la production
- **Accès** : Seulement via Pull Request

### 2.2 Branch `develop` (Intégration)
- **Rôle** : Intégration des nouvelles fonctionnalités
- **Protection** : Modérée (1 reviewer obligatoire)
- **Déploiement** : Automatique vers le staging
- **Accès** : Via Pull Request depuis les features

### 2.3 Branches `feature/*` (Développement)
- **Rôle** : Développement de nouvelles fonctionnalités
- **Protection** : Minimale (tests automatiques)
- **Durée de vie** : Temporaire (supprimées après merge)

## 🚀 Étape 3 : Workflow de développement quotidien

### 3.1 Commencer une nouvelle fonctionnalité

```bash
# 1. Se positionner sur develop et récupérer les dernières modifications
git checkout develop
git pull origin develop

# 2. Créer une nouvelle branche feature
git checkout -b feature/nom-de-votre-fonctionnalite

# Exemples de noms de branches :
# feature/gestion-notes-eleves
# feature/notifications-parents
# feature/rapport-presence
# feature/securite-multi-tenant
```

### 3.2 Développer votre fonctionnalité

```bash
# 1. Faire vos modifications dans le code
# Exemple : modifier des fichiers dans backend/school-service/

# 2. Vérifier les fichiers modifiés
git status

# 3. Ajouter les fichiers modifiés
git add .
# OU ajouter des fichiers spécifiques
git add backend/school-service/app/api/eleves.py

# 4. Faire un commit avec un message descriptif
git commit -m "feat: ajouter endpoint pour inscription élèves

- Créer endpoint POST /eleves pour inscription
- Ajouter validation des données élève
- Implémenter vérification multi-tenant
- Ajouter tests d'intégration"
```

### 3.3 Convention des messages de commit

```bash
# Format : type(scope): description courte
#
# Types disponibles :
# feat:     nouvelle fonctionnalité
# fix:      correction de bug
# docs:     documentation
# style:    formatage, pas de changement de code
# refactor: refactorisation sans changement fonctionnel
# test:     ajout ou modification de tests
# chore:    maintenance, dépendances

# Exemples :
git commit -m "feat(school-service): ajouter gestion des classes"
git commit -m "fix(auth-service): corriger validation JWT"
git commit -m "docs: mettre à jour guide d'installation"
git commit -m "test(evaluation-service): ajouter tests notes"
```

### 3.4 Pousser votre branche

```bash
# Pousser votre branche vers GitHub
git push origin feature/nom-de-votre-fonctionnalite

# Si c'est la première fois :
git push -u origin feature/nom-de-votre-fonctionnalite
```

## 📝 Étape 4 : Créer une Pull Request (PR)

### 4.1 Sur GitHub (interface web)

1. **Aller sur GitHub** : https://github.com/GuelorKasereka/Projet-Taasisi
2. **Cliquer sur "Compare & pull request"** (apparaît automatiquement)
3. **Remplir le formulaire PR** :

```markdown
## 🎯 Description
Brève description de ce que fait cette PR.

## 📋 Changements apportés
- [ ] Ajout de l'endpoint POST /eleves
- [ ] Validation des données d'inscription
- [ ] Tests d'intégration complets
- [ ] Documentation API mise à jour

## 🧪 Tests effectués
- [ ] Tests unitaires passent
- [ ] Tests d'intégration passent
- [ ] Tests manuels effectués
- [ ] Vérification sécurité multi-tenant

## 📸 Captures d'écran (si applicable)
[Ajouter des captures si changements UI]

## 🔗 Issues liées
Closes #123
```

### 4.2 Sélectionner les options

- **Base branch** : `develop` (pour les features)
- **Compare branch** : `feature/votre-branche`
- **Reviewers** : Sélectionner au moins 1 reviewer
- **Labels** : `feature`, `backend`, etc.

## ⚡ Étape 5 : Processus de review et merge

### 5.1 Attendre les vérifications automatiques

Les GitHub Actions vont automatiquement :
- ✅ Exécuter les tests
- ✅ Vérifier le linting du code
- ✅ Scanner la sécurité
- ✅ Construire les images Docker

### 5.2 Répondre aux commentaires de review

```bash
# Si des modifications sont demandées :

# 1. Faire les corrections sur votre branche locale
git checkout feature/nom-de-votre-fonctionnalite

# 2. Faire vos modifications

# 3. Commiter les corrections
git add .
git commit -m "fix: corriger validation selon review"

# 4. Pousser les corrections
git push origin feature/nom-de-votre-fonctionnalite
```

### 5.3 Merge de la PR

Une fois approuvée, la PR sera mergée automatiquement dans `develop`.

## 🔄 Étape 6 : Nettoyage après merge

```bash
# 1. Revenir sur develop
git checkout develop

# 2. Récupérer les dernières modifications
git pull origin develop

# 3. Supprimer votre branche locale (optionnel)
git branch -d feature/nom-de-votre-fonctionnalite

# 4. Supprimer la branche distante (fait automatiquement par GitHub)
```

## 🚨 Étape 7 : Corrections urgentes (Hotfix)

### 7.1 Pour les bugs critiques en production

```bash
# 1. Créer une branche hotfix depuis main
git checkout main
git pull origin main
git checkout -b hotfix/correction-critique

# 2. Faire la correction minimale
# ... modifications ...

# 3. Commiter et pousser
git add .
git commit -m "hotfix: corriger bug critique authentification"
git push origin hotfix/correction-critique

# 4. Créer une PR vers main avec label [HOTFIX]
```

## 📊 Étape 8 : Déploiements automatiques

### 8.1 Déploiement Staging
- **Déclencheur** : Merge dans `develop`
- **Automatique** : Oui
- **URL** : https://staging.ecole.com
- **Notification** : Slack #ecole-deployments

### 8.2 Déploiement Production
- **Déclencheur** : Merge dans `main` ou tag de version
- **Automatique** : Non (approbation manuelle requise)
- **URL** : https://ecole.com
- **Notification** : Slack #ecole-production

## 🛠️ Commandes Git utiles au quotidien

### Vérifications courantes
```bash
# Voir l'état actuel
git status

# Voir l'historique des commits
git log --oneline

# Voir les branches
git branch -a

# Voir les différences avant commit
git diff

# Voir les différences d'un fichier spécifique
git diff backend/school-service/app/api/eleves.py
```

### Synchronisation
```bash
# Récupérer les dernières modifications sans merger
git fetch origin

# Récupérer et merger les modifications
git pull origin develop

# Pousser vos commits
git push origin feature/ma-branche
```

### Résolution de conflits
```bash
# Si il y a des conflits lors du pull
git pull origin develop

# Résoudre manuellement les conflits dans les fichiers
# Puis :
git add .
git commit -m "resolve: résoudre conflits avec develop"
```

## 📋 Checklist avant chaque commit

- [ ] ✅ Code testé localement
- [ ] ✅ Tests automatiques passent (`pytest`)
- [ ] ✅ Linting correct (`ruff check`)
- [ ] ✅ Pas de secrets dans le code
- [ ] ✅ Message de commit descriptif
- [ ] ✅ Documentation mise à jour si nécessaire

## 🎯 Exemple complet : Ajouter une fonctionnalité

```bash
# 1. Préparer l'environnement
git checkout develop
git pull origin develop

# 2. Créer la branche feature
git checkout -b feature/gestion-absences-eleves

# 3. Développer (plusieurs commits possibles)
# ... modifications dans le code ...
git add backend/school-service/app/api/presences.py
git commit -m "feat(school): ajouter endpoint justification absences"

# ... plus de modifications ...
git add tests/integration/test_presences.py
git commit -m "test(school): ajouter tests justification absences"

# 4. Pousser la branche
git push -u origin feature/gestion-absences-eleves

# 5. Créer la PR sur GitHub
# 6. Attendre review et approbation
# 7. Merge automatique dans develop
# 8. Nettoyage
git checkout develop
git pull origin develop
git branch -d feature/gestion-absences-eleves
```

## 🚀 Résumé des étapes essentielles

1. **Toujours partir de `develop`** pour les nouvelles fonctionnalités
2. **Créer une branche `feature/nom-descriptif`**
3. **Développer avec des commits réguliers et descriptifs**
4. **Pousser et créer une Pull Request**
5. **Attendre les vérifications automatiques et la review**
6. **Corriger si nécessaire**
7. **Merger dans `develop`** → déploiement staging automatique
8. **Nettoyer les branches locales**

Ce workflow garantit :
- ✅ **Code de qualité** (tests automatiques)
- ✅ **Sécurité** (scans automatiques)
- ✅ **Collaboration** (reviews obligatoires)
- ✅ **Déploiements fiables** (validation complète)

---

**💡 Conseil** : Commencez par des petites fonctionnalités pour vous familiariser avec le processus avant de vous attaquer aux gros développements !

**🆘 Besoin d'aide ?** N'hésitez pas à demander de l'aide sur Slack #ecole-dev ou à consulter la documentation GitHub.
