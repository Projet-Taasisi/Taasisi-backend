# API de Gestion des Présences

Cette API gère les fonctionnalités liées à la gestion des présences, absences et retards des élèves, principalement destinée au directeur de discipline.

## Base URL

`/api/v1/presences`

## Endpoints

### Enregistrement des présences

#### Enregistrer la présence d'un élève

```
POST /api/v1/presences/enregistrement
```

**Description**: Permet à un enseignant d'enregistrer les présences pour un cours.

**Rôles autorisés**: Enseignant, Directeur de discipline

**Corps de la requête**:
```json
{
  "cours_id": 123,
  "date": "2025-05-25",
  "heure_debut": "08:00:00",
  "eleves_presents": [1, 2, 3, 5, 8],
  "eleves_absents": [4, 6, 7],
  "notes": "Cours perturbé par une coupure d'électricité"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "id": 456,
    "cours_id": 123,
    "date": "2025-05-25",
    "heure_debut": "08:00:00",
    "enregistre_par": "Jean Dupont",
    "enregistre_le": "2025-05-25T08:55:00Z",
    "eleves_presents": 5,
    "eleves_absents": 3
  },
  "message": "Présences enregistrées avec succès"
}
```

### Dashboard du directeur de discipline

#### Obtenir les statistiques journalières

```
GET /api/v1/presences/dashboard/statistiques-journalieres
```

**Description**: Récupère les statistiques d'assiduité pour l'ensemble de l'établissement à une date donnée.

**Rôles autorisés**: Directeur de discipline, Préfet

**Paramètres de requête**:
- `date` (optionnel): Date au format YYYY-MM-DD. Par défaut, date du jour.
- `ecole_id` (obligatoire): ID de l'école concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "date": "2025-05-25",
    "total_eleves": 450,
    "presents": 412,
    "absents": 38,
    "taux_presence": 91.56,
    "absences_par_niveau": [
      {"niveau": "7ème", "total": 10, "taux": 8.33},
      {"niveau": "8ème", "total": 8, "taux": 6.67},
      {"niveau": "1ère", "total": 7, "taux": 5.83},
      {"niveau": "2ème", "total": 8, "taux": 6.67},
      {"niveau": "3ème", "total": 5, "taux": 4.17}
    ],
    "evolution": [
      {"date": "2025-05-18", "taux": 92.1},
      {"date": "2025-05-19", "taux": 93.5},
      {"date": "2025-05-20", "taux": 91.0},
      {"date": "2025-05-21", "taux": 94.2},
      {"date": "2025-05-22", "taux": 93.8},
      {"date": "2025-05-23", "taux": 92.5},
      {"date": "2025-05-24", "taux": 90.8},
      {"date": "2025-05-25", "taux": 91.56}
    ]
  }
}
```

#### Obtenir le classement des classes par taux de présence

```
GET /api/v1/presences/dashboard/classement-classes
```

**Description**: Récupère le classement des classes par taux de présence à une date donnée.

**Rôles autorisés**: Directeur de discipline, Préfet, Directeur des études

**Paramètres de requête**:
- `date` (optionnel): Date au format YYYY-MM-DD. Par défaut, date du jour.
- `ecole_id` (obligatoire): ID de l'école concernée.
- `limit` (optionnel): Nombre de classes à retourner. Par défaut, 10.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "date": "2025-05-25",
    "classement": [
      {"classe": "2A", "taux_presence": 98.2, "rang": 1},
      {"classe": "7B", "taux_presence": 97.5, "rang": 2},
      {"classe": "1C", "taux_presence": 96.8, "rang": 3},
      {"classe": "3A", "taux_presence": 95.4, "rang": 4},
      {"classe": "8C", "taux_presence": 94.7, "rang": 5},
      {"classe": "7A", "taux_presence": 93.2, "rang": 6},
      {"classe": "8A", "taux_presence": 92.5, "rang": 7},
      {"classe": "1B", "taux_presence": 91.8, "rang": 8},
      {"classe": "2B", "taux_presence": 90.3, "rang": 9},
      {"classe": "3B", "taux_presence": 89.7, "rang": 10}
    ]
  }
}
```

#### Obtenir les élèves avec absences consécutives

```
GET /api/v1/presences/dashboard/absences-consecutives
```

**Description**: Récupère la liste des élèves ayant des absences consécutives dépassant un seuil défini.

**Rôles autorisés**: Directeur de discipline, Préfet

**Paramètres de requête**:
- `ecole_id` (obligatoire): ID de l'école concernée.
- `seuil` (optionnel): Nombre minimum de jours d'absence consécutifs. Par défaut, 3.
- `niveau` (optionnel): Filtrer par niveau scolaire (7, 8, 1, 2, 3).

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "eleves": [
      {
        "eleve_id": 123,
        "nom": "Dubois",
        "prenom": "Marie",
        "classe": "8B",
        "absences_consecutives": 5,
        "date_debut": "2025-05-18",
        "date_fin": "2025-05-25",
        "notification_envoyee": true,
        "justifiee": false
      },
      {
        "eleve_id": 456,
        "nom": "Martin",
        "prenom": "Pierre",
        "classe": "1C",
        "absences_consecutives": 4,
        "date_debut": "2025-05-19",
        "date_fin": "2025-05-25",
        "notification_envoyee": false,
        "justifiee": false
      }
    ],
    "total": 2,
    "seuil_applique": 3
  }
}
```

### Notifications d'absence

#### Envoyer une notification pour un élève absent

```
POST /api/v1/presences/notifications/absence/{eleve_id}
```

**Description**: Envoie une notification aux parents concernant l'absence de leur enfant.

**Rôles autorisés**: Directeur de discipline

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.

**Corps de la requête**:
```json
{
  "message_supplementaire": "Le directeur de discipline vous signale cette absence.",
  "urgent": true,
  "envoyeur": "Directeur de Discipline"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "message": "Notification envoyée aux parents",
  "data": {
    "notification_id": 789,
    "eleve_id": 123,
    "date_envoi": "2025-05-25T10:15:30Z",
    "statut": "envoyée"
  }
}
```

#### Envoyer des notifications pour tous les élèves absents

```
POST /api/v1/presences/rappel-absences-tous
```

**Description**: Envoie des notifications aux parents de tous les élèves ayant des absences consécutives.

**Rôles autorisés**: Directeur de discipline

**Corps de la requête**:
```json
{
  "seuil_jours": 3,
  "message_supplementaire": "Le directeur de discipline vous informe des absences de votre enfant.",
  "urgent": true,
  "envoyeur": "Directeur de Discipline"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "message": "Notifications envoyées",
  "data": {
    "count": 7,
    "eleves_notifies": [123, 456, 789, 101, 102, 103, 104],
    "date_envoi": "2025-05-25T10:20:45Z"
  }
}
```

### Analyse comparative

#### Comparer les taux de présence entre classes

```
GET /api/v1/presences/dashboard/comparaison-classes
```

**Description**: Compare les taux de présence entre plusieurs classes sur une période donnée.

**Rôles autorisés**: Directeur de discipline, Préfet, Directeur des études

**Paramètres de requête**:
- `ecole_id` (obligatoire): ID de l'école concernée.
- `classes` (obligatoire): IDs des classes à comparer, séparés par des virgules.
- `date_debut` (obligatoire): Date de début au format YYYY-MM-DD.
- `date_fin` (obligatoire): Date de fin au format YYYY-MM-DD.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "periode": {
      "debut": "2025-05-01",
      "fin": "2025-05-25"
    },
    "comparaison": [
      {
        "classe": "7A",
        "taux_moyen": 92.5,
        "evolution": [
          {"date": "2025-05-01", "taux": 93.0},
          {"date": "2025-05-02", "taux": 94.2},
          // ... autres dates
          {"date": "2025-05-25", "taux": 93.2}
        ],
        "tendance": "stable"
      },
      {
        "classe": "8B",
        "taux_moyen": 88.7,
        "evolution": [
          {"date": "2025-05-01", "taux": 92.0},
          {"date": "2025-05-02", "taux": 90.5},
          // ... autres dates
          {"date": "2025-05-25", "taux": 85.2}
        ],
        "tendance": "baisse"
      }
    ]
  }
}
```

### Historique des absences

#### Consulter l'historique d'absences d'un élève

```
GET /api/v1/presences/eleve/{eleve_id}/historique
```

**Description**: Récupère l'historique complet des absences d'un élève.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire, Parent (de l'élève concerné)

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.

**Paramètres de requête**:
- `date_debut` (optionnel): Date de début au format YYYY-MM-DD.
- `date_fin` (optionnel): Date de fin au format YYYY-MM-DD.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "eleve": {
      "id": 123,
      "nom": "Dubois",
      "prenom": "Marie",
      "classe": "8B"
    },
    "statistiques": {
      "total_absences": 12,
      "total_justifiees": 5,
      "total_non_justifiees": 7,
      "total_retards": 8
    },
    "absences": [
      {
        "date": "2025-05-18",
        "cours": "Mathématiques",
        "justifiee": false,
        "justification": null,
        "notifiee": true
      },
      {
        "date": "2025-05-19",
        "cours": "Français",
        "justifiee": false,
        "justification": null,
        "notifiee": true
      }
      // ... autres absences
    ]
  }
}
```

## Modèles de données

### Présence
```json
{
  "id": 123,
  "cours_id": 456,
  "date": "2025-05-25",
  "heure_debut": "08:00:00",
  "heure_fin": "09:00:00",
  "enregistre_par": "user_id",
  "enregistre_le": "2025-05-25T08:55:00Z"
}
```

### Absence
```json
{
  "id": 789,
  "eleve_id": 123,
  "date": "2025-05-25",
  "cours_id": 456,
  "justifiee": false,
  "justification_id": null,
  "notifiee": true,
  "notification_date": "2025-05-25T10:15:30Z"
}
```

### Justification
```json
{
  "id": 101,
  "absence_id": 789,
  "date_soumission": "2025-05-26T09:30:00Z",
  "motif": "Maladie",
  "details": "Fièvre et maux de tête",
  "document_url": "https://example.com/justifications/doc123.pdf",
  "soumis_par": "parent_id",
  "statut": "en_attente",
  "validee_par": null,
  "date_validation": null
}
```

## Codes d'erreur

- `PRESENCE_ALREADY_RECORDED`: La présence a déjà été enregistrée pour ce cours
- `INVALID_COURSE`: Le cours spécifié n'existe pas
- `STUDENT_NOT_IN_CLASS`: L'élève n'appartient pas à cette classe
- `NOTIFICATION_FAILED`: Échec de l'envoi de la notification
- `INVALID_DATE_RANGE`: Plage de dates invalide
- `UNAUTHORIZED_ACCESS`: Accès non autorisé aux données de l'élève
