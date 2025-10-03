# Auth Service API Documentation

## Vue d'ensemble

Le service d'authentification gère l'identification, l'autorisation et la gestion des utilisateurs de la plateforme École.

**Base URL**: `http://localhost:8001`  
**Version**: `v1`  
**Préfixe API**: `/api/v1`

## Authentification

### Types d'authentification supportés

1. **JWT Token** - Pour les directeurs et administrateurs
2. **Firebase OTP** - Pour les parents et enseignants

### Headers requis
```http
Authorization: Bearer <token>
Content-Type: application/json
```

## Endpoints

### 🔐 Authentification

#### POST `/api/v1/auth/register`
Inscription d'un nouveau utilisateur.

**Body**:
```json
{
  "email": "user@example.com",
  "password": "password123",
  "role": "parent|teacher|director|admin",
  "first_name": "John",
  "last_name": "Doe",
  "phone": "+33123456789"
}
```

**Réponse 201**:
```json
{
  "id": 1,
  "email": "user@example.com",
  "role": "parent",
  "first_name": "John",
  "last_name": "Doe",
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

#### POST `/api/v1/auth/login`
Connexion utilisateur avec email/mot de passe.

**Body**:
```json
{
  "email": "user@example.com",
  "password": "password123"
}
```

**Réponse 200**:
```json
{
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
  "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": 1,
    "email": "user@example.com",
    "role": "parent",
    "first_name": "John",
    "last_name": "Doe"
  }
}
```

#### POST `/api/v1/auth/firebase-login`
Connexion via Firebase OTP.

**Body**:
```json
{
  "firebase_token": "firebase_id_token_here",
  "phone": "+33123456789"
}
```

#### POST `/api/v1/auth/refresh`
Renouvellement du token d'accès.

**Body**:
```json
{
  "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."
}
```

#### POST `/api/v1/auth/logout`
Déconnexion et révocation du token.

**Headers**: `Authorization: Bearer <token>`

### 👤 Gestion des utilisateurs

#### GET `/api/v1/users/me`
Profil de l'utilisateur connecté.

**Headers**: `Authorization: Bearer <token>`

**Réponse 200**:
```json
{
  "id": 1,
  "email": "user@example.com",
  "role": "parent",
  "first_name": "John",
  "last_name": "Doe",
  "phone": "+33123456789",
  "is_active": true,
  "created_at": "2024-01-01T00:00:00Z",
  "updated_at": "2024-01-01T00:00:00Z"
}
```

#### PUT `/api/v1/users/me`
Mise à jour du profil utilisateur.

**Headers**: `Authorization: Bearer <token>`

**Body**:
```json
{
  "first_name": "John",
  "last_name": "Smith",
  "phone": "+33123456789"
}
```

#### GET `/api/v1/users`
Liste des utilisateurs (admin uniquement).

**Headers**: `Authorization: Bearer <admin_token>`

**Query Parameters**:
- `role`: Filtrer par rôle
- `page`: Numéro de page (défaut: 1)
- `limit`: Nombre d'éléments par page (défaut: 20)

#### GET `/api/v1/users/{user_id}`
Détails d'un utilisateur spécifique.

**Headers**: `Authorization: Bearer <token>`

### 🔑 Gestion des mots de passe

#### POST `/api/v1/auth/forgot-password`
Demande de réinitialisation de mot de passe.

**Body**:
```json
{
  "email": "user@example.com"
}
```

#### POST `/api/v1/auth/reset-password`
Réinitialisation du mot de passe.

**Body**:
```json
{
  "token": "reset_token_here",
  "new_password": "newpassword123"
}
```

#### POST `/api/v1/auth/change-password`
Changement de mot de passe (utilisateur connecté).

**Headers**: `Authorization: Bearer <token>`

**Body**:
```json
{
  "current_password": "oldpassword",
  "new_password": "newpassword123"
}
```

### 📧 Vérification email

#### POST `/api/v1/auth/send-verification`
Envoi d'email de vérification.

**Headers**: `Authorization: Bearer <token>`

#### POST `/api/v1/auth/verify-email`
Vérification de l'email.

**Body**:
```json
{
  "token": "verification_token_here"
}
```

### 🏥 Santé du service

#### GET `/health`
État de santé du service.

**Réponse 200**:
```json
{
  "status": "healthy",
  "timestamp": "2024-01-01T00:00:00Z",
  "version": "1.0.0",
  "dependencies": {
    "database": "healthy",
    "redis": "healthy",
    "rabbitmq": "healthy"
  }
}
```

#### GET `/`
Informations générales du service.

**Réponse 200**:
```json
{
  "service": "Auth Service",
  "version": "1.0.0",
  "description": "Service d'authentification pour la plateforme École"
}
```

## Codes d'erreur

| Code | Description |
|------|-------------|
| 400 | Requête malformée |
| 401 | Non authentifié |
| 403 | Non autorisé |
| 404 | Ressource non trouvée |
| 409 | Conflit (email déjà utilisé) |
| 422 | Données de validation invalides |
| 429 | Trop de requêtes |
| 500 | Erreur serveur interne |

## Exemples d'utilisation

### Inscription et connexion complète

```bash
# 1. Inscription
curl -X POST http://localhost:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "parent@example.com",
    "password": "Parent123!",
    "role": "parent",
    "first_name": "Marie",
    "last_name": "Dupont",
    "phone": "+33123456789"
  }'

# 2. Connexion
curl -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "parent@example.com",
    "password": "Parent123!"
  }'

# 3. Accès au profil
curl -X GET http://localhost:8001/api/v1/users/me \
  -H "Authorization: Bearer YOUR_TOKEN_HERE"
```

### Gestion des erreurs

```json
{
  "detail": "Invalid credentials",
  "error_code": "AUTH_001",
  "timestamp": "2024-01-01T00:00:00Z"
}
```

## Rate Limiting

- **Connexion**: 5 tentatives par minute par IP
- **Inscription**: 3 inscriptions par heure par IP
- **Réinitialisation mot de passe**: 3 tentatives par heure par email

## Sécurité

- Mots de passe hachés avec bcrypt
- Tokens JWT avec expiration
- Protection CSRF
- Rate limiting par IP
- Validation stricte des entrées
- Logs de sécurité
