# ⚡ Quick Start Windows

Guide ultra-rapide pour démarrer la Plateforme École sur **Windows** en 2 minutes.

## 🚀 Méthode 1 : Démarrage Automatique (Recommandé)

```powershell
# Étape 1 : Cloner le projet
git clone https://github.com/GuelorKasereka/Projet-Taasisi.git
cd Projet-Taasisi\Ecole\backend

# Étape 2 : Copier la configuration
Copy-Item .env.example .env

# Étape 3 : Démarrage automatique
.\scripts\start-docker.ps1
```

**Attendez 30 secondes**, puis accédez à : http://localhost:8000/docs

---

## 🐳 Méthode 2 : Docker Compose Manuel

```powershell
cd Projet-Taasisi\Ecole\backend\docker
docker compose up -d --build
```

**Vérification :**
```powershell
docker compose ps
Invoke-WebRequest http://localhost:8000/health
```

---

## 📚 URLs des Services

| Service | URL |
|---------|-----|
| Gateway | http://localhost:8000/docs |
| Auth | http://localhost:8001/docs |
| School | http://localhost:8002/docs |
| Evaluation | http://localhost:8004/docs |
| Communication | http://localhost:8006/docs |
| Comptabilité | http://localhost:8007/docs |
| Reporting | http://localhost:8009/docs |

---

## 🛑 Arrêter les Services

```powershell
cd backend\docker
docker compose down
```

---

## 💻 Configuration Développement (Optionnel)

```powershell
# Créer environnement virtuel
python -m venv .venv

# Activer (PowerShell)
.\.venv\Scripts\Activate.ps1

# Installer dépendances
pip install -r requirements.txt
```

---

## 🆘 Problèmes ?

### Docker ne démarre pas
```powershell
# Vérifier Docker Desktop
docker --version

# Redémarrer Docker Desktop
```

### Port déjà utilisé
```powershell
# Trouver le processus
netstat -ano | findstr :8000

# Tuer le processus (remplacer PID)
taskkill /PID <PID> /F
```

### Scripts PowerShell bloqués
```powershell
# Autoriser l'exécution
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

## 📖 Documentation Complète

Pour plus de détails, consultez [WINDOWS_SETUP.md](../WINDOWS_SETUP.md)

---

**✅ C'est prêt ! Happy coding! 🎉**
