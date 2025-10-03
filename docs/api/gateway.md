# Gateway API Documentation

## Vue d'ensemble

Le Gateway est le point d'entrée unique de la plateforme École. Il route les requêtes vers les microservices appropriés et gère l'authentification centralisée.

**Base URL**: `http://localhost:8000`  
**Version**: `v1`

## Architecture de routage

```
Gateway (8000)
├── /auth/* → Auth Service (8001)
├── /school/* → School Service (8002)
├── /evaluation/* → Evaluation Service (8004)
├── /communication/* → Communication Service (8006)
├── /comptabilite/* → Comptabilité Service (8007)
└── /reporting/* → Reporting Service (8009)
```

## Endpoints Gateway

### 🏥 Santé et statut

#### GET `/health`
État de santé du gateway et des services.

**Réponse 200**:
```json
{
  "status": "healthy",
  "timestamp": "2024-01-01T00:00:00Z",
  "version": "1.0.0",
  "services": {
    "auth-service": "healthy",
    "school-service": "healthy", 
    "evaluation-service": "healthy",
    "communication-service": "healthy",
    "comptabilite-service": "healthy",
    "reporting-service": "healthy"
  }
}
```

#### GET `/`
Informations générales du gateway.

### 🔐 Authentification centralisée

#### POST `/auth/login`
Connexion via le gateway (routé vers auth-service).

#### POST `/auth/register`
Inscription via le gateway (routé vers auth-service).

### 📊 Routage des services

#### `/school/*`
Toutes les requêtes vers le service scolaire.

Exemples:
- `GET /school/students` → `GET http://school-service:8002/api/v1/students`
- `POST /school/classes` → `POST http://school-service:8002/api/v1/classes`

#### `/evaluation/*`
Toutes les requêtes vers le service d'évaluation.

#### `/communication/*`
Toutes les requêtes vers le service de communication.

#### `/comptabilite/*`
Toutes les requêtes vers le service de comptabilité.

#### `/reporting/*`
Toutes les requêtes vers le service de reporting.

## Middleware et fonctionnalités

### 🔒 Authentification
- Vérification automatique des tokens JWT
- Injection des informations utilisateur dans les headers
- Gestion des permissions par service

### 🚦 Rate Limiting
- Limitation par IP et par utilisateur
- Règles différentes par endpoint
- Protection contre les attaques DDoS

### 📝 Logging
- Logs centralisés de toutes les requêtes
- Traçabilité des appels inter-services
- Métriques de performance

### ⚡ Load Balancing
- Répartition de charge entre instances
- Health checks automatiques
- Failover en cas de panne

## Configuration CORS

```json
{
  "allowed_origins": [
    "http://localhost:3000",
    "https://ecole.example.com"
  ],
  "allowed_methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
  "allowed_headers": ["Authorization", "Content-Type"],
  "expose_headers": ["X-Request-ID"]
}
```

## Headers automatiques

Le gateway ajoute automatiquement ces headers aux requêtes:

```http
X-Request-ID: uuid-unique-par-requete
X-User-ID: id-utilisateur-connecte
X-User-Role: role-utilisateur
X-Forwarded-For: ip-client-original
```

## Exemples d'utilisation

### Connexion via Gateway
```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "password123"
  }'
```

### Accès aux services via Gateway
```bash
# Via Gateway (recommandé)
curl -X GET http://localhost:8000/school/students \
  -H "Authorization: Bearer $TOKEN"

# Direct au service (développement uniquement)
curl -X GET http://localhost:8002/api/v1/students \
  -H "Authorization: Bearer $TOKEN"
```

## Codes d'erreur Gateway

| Code | Description |
|------|-------------|
| 502 | Service indisponible |
| 503 | Gateway en maintenance |
| 504 | Timeout service backend |
| 429 | Rate limit dépassé |

## Monitoring et métriques

### Endpoints de monitoring

#### GET `/metrics`
Métriques Prometheus du gateway.

#### GET `/status`
Statut détaillé des services backend.

### Métriques disponibles
- Nombre de requêtes par service
- Temps de réponse moyen
- Taux d'erreur par endpoint
- Utilisation des ressources
