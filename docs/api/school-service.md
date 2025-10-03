# School Service API Documentation

## Vue d'ensemble

Le service scolaire gère les écoles, classes, élèves, enseignants et la discipline.

**Base URL**: `http://localhost:8002`  
**Version**: `v1`  
**Préfixe API**: `/api/v1`

## Authentification

**Headers requis**:
```http
Authorization: Bearer <token>
Content-Type: application/json
```

## Endpoints

### 🏫 Gestion des écoles

#### GET `/api/v1/schools`
Liste des écoles.

**Query Parameters**:
- `page`: Numéro de page (défaut: 1)
- `limit`: Nombre d'éléments par page (défaut: 20)
- `type`: Type d'école (primary, secondary, high_school)

**Réponse 200**:
```json
{
  "schools": [
    {
      "id": 1,
      "name": "École Primaire Les Roses",
      "address": "123 Rue des Fleurs, 75001 Paris",
      "phone": "+33140123456",
      "email": "contact@ecole-roses.fr",
      "type": "primary",
      "created_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "pages": 1
}
```

#### POST `/api/v1/schools`
Création d'une nouvelle école.

**Body**:
```json
{
  "name": "École Primaire Les Roses",
  "address": "123 Rue des Fleurs, 75001 Paris",
  "phone": "+33140123456",
  "email": "contact@ecole-roses.fr",
  "type": "primary"
}
```

#### GET `/api/v1/schools/{school_id}`
Détails d'une école.

#### PUT `/api/v1/schools/{school_id}`
Mise à jour d'une école.

#### DELETE `/api/v1/schools/{school_id}`
Suppression d'une école.

### 📚 Gestion des classes

#### GET `/api/v1/classes`
Liste des classes.

**Query Parameters**:
- `school_id`: Filtrer par école
- `level`: Filtrer par niveau
- `teacher_id`: Filtrer par enseignant

**Réponse 200**:
```json
{
  "classes": [
    {
      "id": 1,
      "name": "CP-A",
      "level": "CP",
      "school_id": 1,
      "capacity": 25,
      "current_students": 22,
      "teacher": {
        "id": 1,
        "name": "Marie Dubois"
      }
    }
  ]
}
```

#### POST `/api/v1/classes`
Création d'une nouvelle classe.

**Body**:
```json
{
  "name": "CP-A",
  "level": "CP",
  "school_id": 1,
  "capacity": 25,
  "teacher_id": 1
}
```

### 👨‍🎓 Gestion des élèves

#### GET `/api/v1/students`
Liste des élèves.

**Query Parameters**:
- `class_id`: Filtrer par classe
- `school_id`: Filtrer par école
- `search`: Recherche par nom

**Réponse 200**:
```json
{
  "students": [
    {
      "id": 1,
      "first_name": "Pierre",
      "last_name": "Martin",
      "date_of_birth": "2015-03-15",
      "class": {
        "id": 1,
        "name": "CP-A"
      },
      "parent": {
        "id": 1,
        "name": "Marie Martin",
        "email": "marie.martin@email.com"
      }
    }
  ]
}
```

#### POST `/api/v1/students`
Inscription d'un nouvel élève.

**Body**:
```json
{
  "first_name": "Pierre",
  "last_name": "Martin",
  "date_of_birth": "2015-03-15",
  "class_id": 1,
  "parent_id": 1,
  "address": "456 Avenue de la Paix",
  "phone": "+33123456789",
  "medical_info": "Aucune allergie connue"
}
```

#### GET `/api/v1/students/{student_id}`
Détails d'un élève.

#### PUT `/api/v1/students/{student_id}`
Mise à jour des informations d'un élève.

#### DELETE `/api/v1/students/{student_id}`
Suppression d'un élève.

### 👨‍🏫 Gestion des enseignants

#### GET `/api/v1/teachers`
Liste des enseignants.

**Réponse 200**:
```json
{
  "teachers": [
    {
      "id": 1,
      "user_id": 5,
      "first_name": "Marie",
      "last_name": "Dubois",
      "email": "marie.dubois@ecole.fr",
      "subjects": ["Français", "Mathématiques"],
      "classes": [
        {
          "id": 1,
          "name": "CP-A"
        }
      ]
    }
  ]
}
```

#### POST `/api/v1/teachers`
Ajout d'un nouvel enseignant.

**Body**:
```json
{
  "user_id": 5,
  "subjects": ["Français", "Mathématiques"],
  "qualification": "Master en Sciences de l'Éducation",
  "hire_date": "2024-01-01"
}
```

### 📋 Présences

#### GET `/api/v1/attendance`
Relevé des présences.

**Query Parameters**:
- `class_id`: ID de la classe
- `date`: Date (YYYY-MM-DD)
- `student_id`: ID de l'élève

**Réponse 200**:
```json
{
  "attendance": [
    {
      "id": 1,
      "student_id": 1,
      "student_name": "Pierre Martin",
      "date": "2024-01-15",
      "status": "present|absent|late",
      "reason": "Maladie",
      "recorded_by": "Marie Dubois"
    }
  ]
}
```

#### POST `/api/v1/attendance`
Enregistrement des présences.

**Body**:
```json
{
  "class_id": 1,
  "date": "2024-01-15",
  "records": [
    {
      "student_id": 1,
      "status": "present"
    },
    {
      "student_id": 2,
      "status": "absent",
      "reason": "Maladie"
    }
  ]
}
```

### ⚖️ Discipline

#### GET `/api/v1/discipline/incidents`
Liste des incidents disciplinaires.

**Query Parameters**:
- `student_id`: Filtrer par élève
- `class_id`: Filtrer par classe
- `severity`: Filtrer par gravité (low, medium, high)

**Réponse 200**:
```json
{
  "incidents": [
    {
      "id": 1,
      "student_id": 1,
      "student_name": "Pierre Martin",
      "type": "Comportement perturbateur",
      "description": "Bavardage excessif pendant le cours",
      "severity": "low",
      "date": "2024-01-15T10:30:00Z",
      "reported_by": "Marie Dubois",
      "action_taken": "Avertissement oral"
    }
  ]
}
```

#### POST `/api/v1/discipline/incidents`
Signalement d'un incident disciplinaire.

**Body**:
```json
{
  "student_id": 1,
  "type": "Comportement perturbateur",
  "description": "Bavardage excessif pendant le cours",
  "severity": "low",
  "action_taken": "Avertissement oral"
}
```

#### GET `/api/v1/discipline/sanctions`
Liste des sanctions.

#### POST `/api/v1/discipline/sanctions`
Attribution d'une sanction.

**Body**:
```json
{
  "student_id": 1,
  "incident_id": 1,
  "type": "Retenue",
  "duration": "1 heure",
  "date": "2024-01-16T16:00:00Z",
  "description": "Retenue pour bavardage répété"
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
    "auth_service": "healthy"
  }
}
```

## Exemples d'utilisation

### Inscription complète d'un élève

```bash
# 1. Créer l'école
curl -X POST http://localhost:8002/api/v1/schools \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "École Primaire Les Roses",
    "address": "123 Rue des Fleurs",
    "phone": "+33140123456",
    "email": "contact@ecole-roses.fr",
    "type": "primary"
  }'

# 2. Créer la classe
curl -X POST http://localhost:8002/api/v1/classes \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "CP-A",
    "level": "CP",
    "school_id": 1,
    "capacity": 25
  }'

# 3. Inscrire l'élève
curl -X POST http://localhost:8002/api/v1/students \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "first_name": "Pierre",
    "last_name": "Martin",
    "date_of_birth": "2015-03-15",
    "class_id": 1,
    "parent_id": 1
  }'
```

## Permissions

| Endpoint | Admin | Director | Teacher | Parent |
|----------|-------|----------|---------|--------|
| Schools | CRUD | CRUD | R | R |
| Classes | CRUD | CRUD | R | R |
| Students | CRUD | CRUD | RU | R (own children) |
| Teachers | CRUD | CRUD | R | R |
| Attendance | CRUD | CRUD | CRUD | R (own children) |
| Discipline | CRUD | CRUD | CRUD | R (own children) |

**Légende**: C=Create, R=Read, U=Update, D=Delete
