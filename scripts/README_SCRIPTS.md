# 📜 Scripts Documentation

Ce dossier contient les scripts de setup et déploiement pour **Linux/Mac** (.sh) et **Windows** (.ps1).

## 📁 Structure

```
scripts/
├── setup.sh              # Configuration complète (Linux/Mac)
├── setup.ps1             # Configuration complète (Windows)
├── deploy.sh             # Déploiement (Linux/Mac)
├── deploy.ps1            # Déploiement (Windows)
├── start-docker.ps1      # Démarrage rapide Docker (Windows)
├── seed_data.py          # Initialisation données de test
├── init_test_data.py     # Données de test alternatives
└── README_SCRIPTS.md     # Cette documentation
```

---

## 🐧 Scripts Linux/Mac (.sh)

### `setup.sh` - Configuration Complète

**Usage :**
```bash
# Configuration complète
./scripts/setup.sh

# Docker uniquement
./scripts/setup.sh --docker-only

# Développement uniquement
./scripts/setup.sh --dev-only

# Avec données de test
./scripts/setup.sh --seed-data
```

**Ce que fait le script :**
1. ✅ Vérifie les prérequis (Docker, Python, etc.)
2. 📝 Configure les fichiers `.env`
3. 🐳 Build et démarre les conteneurs Docker
4. 🐍 Crée l'environnement virtuel Python
5. 🔧 Installe les hooks pre-commit
6. 🧪 Exécute les tests
7. 🌱 Initialise les données de test (si `--seed-data`)

### `deploy.sh` - Déploiement

**Usage :**
```bash
./scripts/deploy.sh
```

**Ce que fait le script :**
1. ✅ Vérifie la présence de `.env`
2. 🏗️ Build les images Docker
3. 🚀 Démarre tous les services
4. 🔍 Vérifie le statut

---

## 🪟 Scripts Windows (.ps1)

### `setup.ps1` - Configuration Complète

**Usage :**
```powershell
# Configuration complète
.\scripts\setup.ps1

# Docker uniquement
.\scripts\setup.ps1 -DockerOnly

# Développement uniquement
.\scripts\setup.ps1 -DevOnly

# Avec données de test
.\scripts\setup.ps1 -SeedData

# Aide
.\scripts\setup.ps1 -Help
```

**Fonctionnalités identiques à `setup.sh`** mais avec syntaxe PowerShell.

### `deploy.ps1` - Déploiement

**Usage :**
```powershell
.\scripts\deploy.ps1
```

**Équivalent Windows de `deploy.sh`.**

### `start-docker.ps1` - Démarrage Rapide

**Usage :**
```powershell
.\scripts\start-docker.ps1
```

**Script simplifié pour un démarrage rapide sans configuration complète.**

---

## 🐍 Scripts Python

### `seed_data.py` - Initialisation Données

**Usage :**
```bash
# Linux/Mac
python scripts/seed_data.py --env development

# Windows
python scripts\seed_data.py --env development
```

**Ce que fait le script :**
- Crée des écoles de test
- Génère des utilisateurs (admin, enseignants, élèves)
- Initialise des données de base

### `init_test_data.py` - Données de Test Alternatives

**Usage :**
```bash
python scripts/init_test_data.py
```

---

## 🔄 Équivalences Linux/Mac ↔️ Windows

| Tâche | Linux/Mac | Windows PowerShell |
|-------|-----------|-------------------|
| Setup complet | `./scripts/setup.sh` | `.\scripts\setup.ps1` |
| Setup Docker | `./scripts/setup.sh --docker-only` | `.\scripts\setup.ps1 -DockerOnly` |
| Déploiement | `./scripts/deploy.sh` | `.\scripts\deploy.ps1` |
| Démarrage rapide | `cd backend/docker && docker compose up -d` | `.\scripts\start-docker.ps1` |
| Activer venv | `source .venv/bin/activate` | `.\.venv\Scripts\Activate.ps1` |
| Seed data | `python scripts/seed_data.py` | `python scripts\seed_data.py` |

---

## ⚙️ Variables d'Environnement

Les scripts utilisent les fichiers `.env` suivants :

```
Projet-Taasisi/
├── .env                    # Configuration racine
└── backend/
    └── .env                # Configuration backend
```

**Création automatique :**
```bash
# Linux/Mac
cp .env.example .env
cp backend/.env.example backend/.env

# Windows
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

---

## 🧪 Tests Automatisés

Les scripts de setup exécutent automatiquement :

```bash
# Test complet de tous les services
python backend/test_docker_complete.py

# Test des services individuels
python backend/test_docker_services.py
```

---

## 🛠️ Dépannage

### Erreur : "Permission denied" (Linux/Mac)

**Solution :**
```bash
chmod +x scripts/setup.sh
chmod +x scripts/deploy.sh
```

### Erreur : "Scripts disabled" (Windows)

**Solution :**
```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Erreur : "Docker not found"

**Solution :**
- **Linux/Mac** : Installer Docker via le site officiel
- **Windows** : Installer Docker Desktop

### Erreur : "Python not found"

**Solution :**
- Installer Python 3.9+
- Vérifier que Python est dans le PATH

---

## 📚 Documentation Associée

- [README.md](../README.md) - Documentation principale
- [WINDOWS_SETUP.md](../WINDOWS_SETUP.md) - Guide Windows complet
- [QUICK_START_WINDOWS.md](../demarrage_rapide/QUICK_START_WINDOWS.md) - Quick start Windows
- [CONTRIBUTING.md](../CONTRIBUTING.md) - Guide de contribution

---

## 🆘 Support

Pour toute question :
1. Consultez la documentation
2. Vérifiez les logs : `docker compose logs -f`
3. Ouvrez une issue GitHub
4. Contact : kaserekaonotese@gmail.com

---

**💡 Astuce :** Utilisez toujours les scripts correspondant à votre système d'exploitation pour éviter les problèmes de compatibilité.
