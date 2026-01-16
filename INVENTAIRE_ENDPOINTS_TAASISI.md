# 📔 Inventaire des Endpoints Taasisi (Microservices)

Ce document récapitule l'ensemble des endpoints API disponibles par service, facilitant l'intégration frontend et le pilotage du backend.

---

## 🔐 Auth Service (Port 8001)
*Gestion des identités, rôles et authentification.*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Auth** | POST | `/api/auth/connexion/mot-de-passe` | Connexion classique (email/tel + password) |
| **Auth** | POST | `/api/auth/jeton/actualiser` | Actualiser le token JWT (Refresh) |
| **Auth** | POST | `/api/auth/inscrire` | Inscription d'un nouvel utilisateur |
| **Auth** | POST | `/api/auth/deconnexion` | Déconnexion (révocation du token) |
| **Profil** | GET | `/api/users/me` | Informations de l'utilisateur connecté |
| **Admin** | GET | `/api/users/` | Liste tous les utilisateurs (Admin uniquement) |
| **Admin** | PUT | `/api/users/{id}/roles` | Modifier les rôles d'un utilisateur |

---

## 🏫 School Service (Port 8002)
*Cœur de la gestion scolaire (Écoles, Élèves, Classes, Présences, Horaires).*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Écoles** | GET | `/api/ecoles/` | Liste des écoles gérées |
| **Élèves** | GET | `/api/eleves/` | Liste des élèves (avec filtres classe/école) |
| **Classes** | GET | `/api/ecoles/{id}/classes` | Liste des classes d'une école |
| **Parent** | GET | `/api/parent/enfants` | Liste des enfants liés au parent |
| **Parent** | GET | `/api/parent/enfants/{id}/summary` | Résumé (absences, alertes) |
| **Parent** | GET | `/api/parent/enfants/{id}/notes` | Notes de l'enfant (appel Evaluations) |
| **Attendance** | GET | `/api/attendance/class/{id}/date/{date}` | [Alias] Liste présences d'une classe |
| **Attendance** | POST | `/api/attendance/mark` | [Alias] Marquer une présence |
| **Horaires** | GET | `/api/emplois-temps/classe/{id}` | Emploi du temps d'une classe |
| **Reporting** | GET | `/api/fiches-eleves/{id}` | Dossier complet 360° de l'élève |
| **Dashboard** | GET | `/api/{ecole_id}/rapports/dashboard` | KPIs de pilotage pour directeurs |

---

## 📝 Evaluation Service (Port 8004)
*Gestion des notes, examens, bulletins et périodes scolaires.*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Notes** | POST | `/api/evaluations/notes` | Saisie de notes (individuelle ou batch) |
| **Notes** | GET | `/api/grades/student/{id}` | Relevé de notes pour un élève |
| **Bulletins** | POST | `/api/bulletins/generer` | Lancer la génération des bulletins |
| **Bulletins** | GET | `/api/bulletins/student/{id}` | Consulter les bulletins d'un élève |
| **Périodes** | GET | `/api/periodes/active/{ecole_id}` | Période scolaire en cours |

---

## 💰 Comptabilité Service (Port 8005)
*Gestion financière, facturation et paiements.*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Frais** | GET | `/api/configurations-frais/` | Structure des frais par classe/niveau |
| **Factures** | GET | `/api/factures/eleve/{id}` | Liste des factures d'un élève |
| **Paiements** | POST | `/api/paiements/` | Enregistrer un paiement |
| **Vérification** | GET | `/api/verification/eleve/{id}/est-en-regle` | Statut financier de l'élève |

---

## ✉️ Communication Service (Port 8006)
*Notifications, messagerie directe et événements.*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Notifs** | POST | `/api/notifications/` | Envoyer une notification (Push/In-app) |
| **Messages** | POST | `/api/messages/` | Envoyer un message direct |
| **Agenda** | GET | `/api/evenements/calendrier/{y}/{m}` | Événements scolaires du mois |

---

## 📊 Reporting Service (Port 8007)
*Agrégation de données avancée.*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Stats** | GET | `/api/monitoring/metrics/business` | Métriques de performance globale |
| **Rapports** | GET | `/api/monitoring/metrics/reports` | Statistiques sur les rapports générés |

---

## 🌐 Gateway (Port 8000)
*Point d'entrée unique et proxying.*

| Catégorie | Méthode | Endpoint | Description |
|-----------|---------|----------|-------------|
| **Proxy** | ALL | `/{service_path}` | Redirection transparente vers les services |
| **Admin** | GET | `/api/admin/routes` | Liste dynamique de toutes les routes actives |
| **System** | GET | `/api/admin/services/health` | Vérification santé de toute l'infra |

---

**Note** : Tous les endpoints `/api` (sauf login/inscrire) requièrent un en-tête `Authorization: Bearer <JWT_TOKEN>` et un `X-Tenant-ID`.
